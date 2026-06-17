"""
ONIX — CYBINT Agent
Cyber Infrastructure Intelligence — collects DNS, WHOIS, SSL, and security data.
"""
import time
import socket
import re
from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class CybintAgent(BaseAgent):
    """
    Collects cyber infrastructure intelligence:
    - DNS records analysis
    - WHOIS data extraction
    - SSL certificate analysis
    - Port/service fingerprinting
    - IP geolocation
    """

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            name="CybintAgent",
            description="Cyber Infrastructure Intelligence — DNS, WHOIS, SSL, security records",
            mode=mode,
        )

    def get_capabilities(self) -> list[str]:
        return [
            "DNS record lookup",
            "WHOIS data extraction",
            "SSL certificate analysis",
            "IP resolution and geolocation",
            "Email domain validation",
            "Subdomain inference",
        ]

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        findings = []
        leads = []
        data = {}
        errors = []

        try:
            # Determine query type and run appropriate checks
            if self._is_domain(query):
                data["dns"] = self._analyze_dns(query)
                data["whois"] = self._analyze_whois(query)
                data["ssl"] = self._analyze_ssl(query)
                findings.append({
                    "type": "domain_analysis",
                    "source": self.name,
                    "target": query,
                    "summary": f"Domain analysis complete for {query}",
                    "data": data,
                })
            elif self._is_email(query):
                domain = query.split("@")[1]
                data["email_domain"] = self._analyze_dns(domain)
                data["mx_records"] = self._check_mx(domain)
                findings.append({
                    "type": "email_infrastructure",
                    "source": self.name,
                    "target": query,
                    "summary": f"Email infrastructure analysis for {domain}",
                    "data": data,
                })
                leads.append({
                    "type": "domain",
                    "query": domain,
                    "reason": f"Email domain from {query}",
                    "priority": "medium",
                    "suggested_by": self.name,
                })
            else:
                # Username — try common domain patterns
                data["ip_resolution"] = self._resolve_common_domains(query)
                findings.append({
                    "type": "username_infrastructure",
                    "source": self.name,
                    "target": query,
                    "summary": f"Infrastructure scan for username: {query}",
                    "data": data,
                })

            # Check search results for domains to analyze
            search_results = context.get("search_results", [])
            domain_leads = self._extract_domains_from_results(search_results)
            leads.extend(domain_leads)

        except Exception as e:
            errors.append(f"CybintAgent error: {str(e)}")

        self._end_execution(success=len(errors) == 0)
        return self._create_result(
            success=len(errors) == 0,
            data=data, findings=findings,
            leads=leads, errors=errors,
        )

    def _is_domain(self, query: str) -> bool:
        return bool(re.match(r'^[a-zA-Z0-9][a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', query))

    def _is_email(self, query: str) -> bool:
        return bool(re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', query))

    def _analyze_dns(self, domain: str) -> dict:
        """Resolve DNS records for a domain."""
        result = {"domain": domain, "records": {}}
        try:
            import dns.resolver
            for rtype in ["A", "AAAA", "MX", "NS", "TXT", "CNAME"]:
                try:
                    answers = dns.resolver.resolve(domain, rtype)
                    result["records"][rtype] = [str(r) for r in answers]
                except Exception:
                    pass
        except ImportError:
            # Fallback: simple socket resolution
            try:
                ips = socket.getaddrinfo(domain, None)
                result["records"]["A"] = list(set(ip[4][0] for ip in ips if ip[0] == socket.AF_INET))
                result["records"]["AAAA"] = list(set(ip[4][0] for ip in ips if ip[0] == socket.AF_INET6))
            except Exception:
                result["records"]["error"] = "Resolution failed"
        return result

    def _analyze_whois(self, domain: str) -> dict:
        """Extract WHOIS data for a domain."""
        try:
            import whois
            w = whois.whois(domain)
            return {
                "registrar": str(w.registrar) if w.registrar else None,
                "creation_date": str(w.creation_date) if w.creation_date else None,
                "expiration_date": str(w.expiration_date) if w.expiration_date else None,
                "name_servers": w.name_servers if w.name_servers else [],
                "org": str(w.org) if w.org else None,
                "country": str(w.country) if w.country else None,
            }
        except Exception:
            return {"status": "WHOIS lookup unavailable"}

    def _analyze_ssl(self, domain: str) -> dict:
        """Analyze SSL certificate for a domain."""
        import ssl
        try:
            ctx = ssl.create_default_context()
            with ctx.wrap_socket(socket.socket(), server_hostname=domain) as s:
                s.settimeout(5)
                s.connect((domain, 443))
                cert = s.getpeercert()
                return {
                    "subject": dict(x[0] for x in cert.get("subject", [])),
                    "issuer": dict(x[0] for x in cert.get("issuer", [])),
                    "serial": cert.get("serialNumber"),
                    "not_before": cert.get("notBefore"),
                    "not_after": cert.get("notAfter"),
                    "san": [x[1] for x in cert.get("subjectAltName", [])],
                }
        except Exception:
            return {"status": "SSL analysis unavailable"}

    def _check_mx(self, domain: str) -> dict:
        """Check MX records to identify email provider."""
        try:
            import dns.resolver
            answers = dns.resolver.resolve(domain, "MX")
            mx_records = [(str(r.exchange), r.preference) for r in answers]
            # Identify known providers
            provider = "Unknown"
            mx_str = " ".join(str(r[0]).lower() for r in mx_records)
            if "google" in mx_str or "gmail" in mx_str:
                provider = "Google Workspace"
            elif "outlook" in mx_str or "microsoft" in mx_str:
                provider = "Microsoft 365"
            elif "protonmail" in mx_str:
                provider = "ProtonMail"
            elif "zoho" in mx_str:
                provider = "Zoho Mail"
            return {"mx_records": mx_records, "provider": provider}
        except Exception:
            return {"status": "MX lookup unavailable"}

    def _resolve_common_domains(self, username: str) -> dict:
        """Try resolving common domain patterns for a username."""
        results = {}
        patterns = [f"{username}.com", f"{username}.dev", f"{username}.io", f"{username}.me"]
        for domain in patterns:
            try:
                ip = socket.gethostbyname(domain)
                results[domain] = ip
            except socket.gaierror:
                pass
        return results

    def _extract_domains_from_results(self, results: list[dict]) -> list[dict]:
        """Extract unique domains from search results for further investigation."""
        domains = set()
        leads = []
        for r in results:
            url = r.get("url", "")
            if url:
                from urllib.parse import urlparse
                try:
                    parsed = urlparse(url)
                    if parsed.netloc:
                        domains.add(parsed.netloc)
                except Exception:
                    pass

            # Check for linked websites
            extra = r.get("extra", {})
            website = extra.get("blog") or extra.get("website")
            if website and website.startswith("http"):
                from urllib.parse import urlparse
                try:
                    parsed = urlparse(website)
                    if parsed.netloc and parsed.netloc not in domains:
                        domains.add(parsed.netloc)
                        leads.append({
                            "type": "domain",
                            "query": parsed.netloc,
                            "reason": f"Personal website linked from {r.get('source', '')}",
                            "priority": "high",
                            "suggested_by": self.name,
                        })
                except Exception:
                    pass
        return leads[:10]
