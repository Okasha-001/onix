"""
ONIX — Domain Analyzer v3 (Full OSINT)
Covers: DNS all records, WHOIS, SSL, Subdomains (crt.sh), Tech stack, Wayback
"""
import socket
import asyncio
import logging
import ssl
import re
from typing import List, Dict, Any

logger = logging.getLogger(__name__)


class DomainAnalyzer:

    def analyze(self, domain: str) -> List[Dict]:
        domain = domain.replace("https://", "").replace("http://", "").strip("/").split("/")[0]

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(self._analyze_async(domain))
        finally:
            loop.close()

    async def _analyze_async(self, domain: str) -> List[Dict]:
        import httpx
        results = []

        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            tasks = [
                self._dns_full(domain),
                self._whois_check(domain),
                self._ssl_check(domain),
                self._crt_sh_subdomains(client, domain),
                self._wayback_check(client, domain),
                self._tech_detect(client, domain),
                self._dns_txt_spf(domain),
                self._mx_records(domain),
            ]

            gathered = await asyncio.gather(*tasks, return_exceptions=True)
            for res in gathered:
                if isinstance(res, list):
                    results.extend(res)
                elif isinstance(res, dict) and res:
                    results.append(res)

        return results

    async def _dns_full(self, domain: str) -> List[Dict]:
        """Full DNS resolution: A, AAAA, NS records."""
        results = []
        try:
            import dns.resolver
        except ImportError:
            return []

        for record_type in ("A", "AAAA", "NS"):
            try:
                loop = asyncio.get_event_loop()
                answers = await loop.run_in_executor(
                    None, 
                    lambda rt=record_type: dns.resolver.resolve(domain, rt, lifetime=5)
                )
                values = [str(r) for r in answers]
                results.append({
                    "source": f"DNS {record_type}",
                    "url": domain,
                    "status": "found",
                    "title": f"DNS {record_type}: {domain}",
                    "description": ", ".join(values),
                    "response_time": "OK",
                    "data": {"type": record_type, "values": values}
                })
            except Exception as e:
                pass

        return results

    async def _dns_txt_spf(self, domain: str) -> List[Dict]:
        """TXT records — reveals SPF, DMARC, verification tokens."""
        results = []
        try:
            import dns.resolver
        except ImportError:
            return []

        try:
            loop = asyncio.get_event_loop()
            answers = await loop.run_in_executor(
                None, lambda: dns.resolver.resolve(domain, "TXT", lifetime=5)
            )
            for rdata in answers:
                txt = str(rdata).strip('"')
                rtype = "SPF" if txt.startswith("v=spf") else \
                        "DMARC" if "dmarc" in txt.lower() else \
                        "DKIM" if "v=DKIM" in txt else "TXT"
                results.append({
                    "source": f"DNS TXT ({rtype})",
                    "url": domain,
                    "status": "found",
                    "title": f"{rtype} Record",
                    "description": txt[:300],
                    "response_time": "OK",
                })
        except Exception:
            pass

        return results

    async def _mx_records(self, domain: str) -> List[Dict]:
        """MX records — reveals mail provider (Google/Microsoft/etc)."""
        try:
            import dns.resolver
        except ImportError:
            return []
        try:
            loop = asyncio.get_event_loop()
            answers = await loop.run_in_executor(
                None, lambda: dns.resolver.resolve(domain, "MX", lifetime=5)
            )
            mx_list = sorted([(r.preference, str(r.exchange)) for r in answers])
            provider = "Unknown"

            for _, mx in mx_list:
                mx_lower = mx.lower()
                if "google" in mx_lower or "gmail" in mx_lower:
                    provider = "Google Workspace"
                elif "outlook" in mx_lower or "microsoft" in mx_lower:
                    provider = "Microsoft 365"
                elif "protonmail" in mx_lower:
                    provider = "ProtonMail"
                elif "mailchimp" in mx_lower:
                    provider = "Mailchimp"
                break

            return [{
                "source": "DNS MX",
                "url": domain,
                "status": "found",
                "title": f"Mail Server: {provider}",
                "description": " | ".join(f"{p}: {m}" for p, m in mx_list[:5]),
                "response_time": "OK",
                "data": {"mx_records": mx_list, "provider": provider}
            }]
        except Exception:
            return []

    async def _whois_check(self, domain: str) -> Dict:
        """WHOIS lookup with full details."""
        try:
            import whois
            loop = asyncio.get_event_loop()
            w = await loop.run_in_executor(None, lambda: whois.whois(domain))

            parts = []
            if w.registrar:
                parts.append(f"Registrar: {w.registrar}")
            if w.creation_date:
                cd = w.creation_date[0] if isinstance(w.creation_date, list) else w.creation_date
                if hasattr(cd, 'strftime'):
                    parts.append(f"Created: {cd.strftime('%Y-%m-%d')}")
            if w.expiration_date:
                ed = w.expiration_date[0] if isinstance(w.expiration_date, list) else w.expiration_date
                if hasattr(ed, 'strftime'):
                    parts.append(f"Expires: {ed.strftime('%Y-%m-%d')}")
            if w.registrant_country:
                parts.append(f"Country: {w.registrant_country}")
            if w.emails:
                emails = w.emails if isinstance(w.emails, list) else [w.emails]
                parts.append(f"Contact: {', '.join(emails[:2])}")

            return {
                "source": "WHOIS",
                "url": domain,
                "status": "found",
                "title": f"WHOIS: {domain}",
                "description": " | ".join(parts) if parts else "No WHOIS data",
                "response_time": "OK",
                "data": {
                    "registrar": str(w.registrar or ""),
                    "registrant_country": str(w.registrant_country or ""),
                    "emails": w.emails if isinstance(w.emails, list) else ([w.emails] if w.emails else []),
                }
            }
        except Exception as e:
            return {
                "source": "WHOIS",
                "url": domain,
                "status": "error",
                "title": "WHOIS Error",
                "description": str(e),
                "response_time": "error"
            }

    async def _ssl_check(self, domain: str) -> Dict:
        """SSL certificate analysis — issuer, expiry, SANs."""
        try:
            loop = asyncio.get_event_loop()

            def _get_cert():
                ctx = ssl.create_default_context()
                with ctx.wrap_socket(socket.socket(), server_hostname=domain) as s:
                    s.settimeout(8)
                    s.connect((domain, 443))
                    return s.getpeercert()

            cert = await loop.run_in_executor(None, _get_cert)
            issuer = dict(x[0] for x in cert.get("issuer", []))
            subject = dict(x[0] for x in cert.get("subject", []))
            not_after = cert.get("notAfter", "")

            sans = []
            for ext_type, ext_val in cert.get("subjectAltName", []):
                if ext_type == "DNS":
                    sans.append(ext_val)

            return {
                "source": "SSL Certificate",
                "url": f"https://{domain}",
                "status": "found",
                "title": f"SSL: {domain}",
                "description": f"Issuer: {issuer.get('organizationName', '?')} | Expires: {not_after} | SANs: {len(sans)}",
                "response_time": "OK",
                "data": {
                    "issuer_org": issuer.get("organizationName", ""),
                    "issuer_cn": issuer.get("commonName", ""),
                    "subject_cn": subject.get("commonName", ""),
                    "not_after": not_after,
                    "san_domains": sans[:20],
                }
            }
        except Exception as e:
            return {
                "source": "SSL Certificate",
                "url": domain,
                "status": "error",
                "title": "SSL Error",
                "description": str(e),
                "response_time": "error"
            }

    async def _crt_sh_subdomains(self, client, domain: str) -> List[Dict]:
        """Certificate Transparency logs via crt.sh — finds all subdomains. Completely free."""
        try:
            url = f"https://crt.sh/?q=%.{domain}&output=json"
            resp = await client.get(url, timeout=15)

            if resp.status_code != 200:
                return []

            data = resp.json()
            subdomains = set()

            for cert in data:
                name_value = cert.get("name_value", "")
                for name in name_value.split("\n"):
                    name = name.strip().lstrip("*.")
                    if name.endswith(f".{domain}") or name == domain:
                        subdomains.add(name)

            if not subdomains:
                return []

            results = []
            for sub in sorted(subdomains)[:50]:
                results.append({
                    "source": "crt.sh (Certificate Transparency)",
                    "url": f"https://{sub}",
                    "status": "found",
                    "title": f"Subdomain: {sub}",
                    "description": f"Found in SSL certificate logs",
                    "response_time": "OK",
                    "data": {"subdomain": sub}
                })

            results.insert(0, {
                "source": "crt.sh Summary",
                "url": f"https://crt.sh/?q=%.{domain}",
                "status": "found",
                "title": f"Found {len(subdomains)} subdomains via crt.sh",
                "description": ", ".join(sorted(subdomains)[:10]) + ("..." if len(subdomains) > 10 else ""),
                "response_time": "OK",
            })

            return results
        except Exception as e:
            logger.error(f"[crt.sh] {e}")
            return []

    async def _wayback_check(self, client, domain: str) -> Dict:
        """Wayback Machine availability and snapshot count."""
        try:
            url = f"https://archive.org/wayback/available?url={domain}"
            resp = await client.get(url, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                snapshot = data.get("archived_snapshots", {}).get("closest", {})
                if snapshot:
                    return {
                        "source": "Wayback Machine",
                        "url": snapshot.get("url", ""),
                        "status": "found",
                        "title": "Historical Archive Available",
                        "description": f"Closest snapshot: {snapshot.get('timestamp', '')} | Status: {snapshot.get('status', '')}",
                        "response_time": "OK",
                    }
            return {}
        except Exception:
            return {}

    async def _tech_detect(self, client, domain: str) -> Dict:
        """Basic technology detection from HTTP headers."""
        try:
            resp = await client.get(f"https://{domain}", timeout=10)
            headers = dict(resp.headers)

            tech = []
            server = headers.get("server", "")
            if server:
                tech.append(f"Server: {server}")

            powered_by = headers.get("x-powered-by", "")
            if powered_by:
                tech.append(f"Powered-by: {powered_by}")

            html = resp.text[:5000]
            if "wp-content" in html or "wp-includes" in html:
                tech.append("CMS: WordPress")
            elif "Drupal" in html:
                tech.append("CMS: Drupal")
            elif "Joomla" in html:
                tech.append("CMS: Joomla")
            elif "shopify" in html.lower():
                tech.append("Platform: Shopify")
            elif "react" in html.lower() and "next" in html.lower():
                tech.append("Framework: Next.js")

            if tech:
                return {
                    "source": "Tech Detection",
                    "url": f"https://{domain}",
                    "status": "found",
                    "title": f"Technology Stack",
                    "description": " | ".join(tech),
                    "response_time": "OK",
                    "data": {"technologies": tech, "status_code": resp.status_code}
                }
            return {}
        except Exception:
            return {}
