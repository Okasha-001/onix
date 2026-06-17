"""Domain Harvester — theHarvester-style recon using only FREE, keyless sources.

Instead of bundling the heavy theHarvester package (and its key-gated sources),
this queries the same proven free sources directly:
  * crt.sh                  -> subdomains from TLS certificate transparency
  * HackerTarget hostsearch -> subdomains + resolved IPs
  * AlienVault OTX           -> passive-DNS subdomains
  * the domain homepage      -> e-mail addresses scraped from the landing page

100% keyless, bounded by per-source timeouts, and safe to run from a worker.
"""
from __future__ import annotations

import re

from core.integrations.base import Integration

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_MAX = 60


class DomainHarvesterTool(Integration):
    name = "Domain Harvester (free sources)"
    pip_name = "httpx"          # already a core dependency
    module_name = "httpx"
    categories = {"domain"}

    def run(self, query: str) -> list[dict]:
        import httpx

        domain = query.strip().lower()
        if domain.startswith("http"):
            domain = domain.split("//", 1)[1]
        domain = domain.split("/")[0]
        if "." not in domain:
            return []

        subdomains: set[str] = set()
        hosts: dict[str, str] = {}
        emails: set[str] = set()
        ua = {"User-Agent": "ONIX-OSINT/2.0"}

        with httpx.Client(timeout=12, headers=ua, follow_redirects=True) as client:
            # 1) crt.sh — certificate transparency subdomains
            try:
                r = client.get(f"https://crt.sh/?q=%25.{domain}&output=json")
                if r.status_code == 200:
                    for row in r.json():
                        for name in str(row.get("name_value", "")).splitlines():
                            name = name.strip().lstrip("*.").lower()
                            if name.endswith(domain):
                                subdomains.add(name)
            except Exception:
                pass

            # 2) HackerTarget hostsearch — subdomain,ip pairs
            try:
                r = client.get(f"https://api.hackertarget.com/hostsearch/?q={domain}")
                if r.status_code == 200 and "," in r.text and "error" not in r.text.lower():
                    for line in r.text.splitlines():
                        parts = line.split(",")
                        if len(parts) == 2 and parts[0].endswith(domain):
                            subdomains.add(parts[0].lower())
                            hosts[parts[0].lower()] = parts[1]
            except Exception:
                pass

            # 3) AlienVault OTX — passive DNS
            try:
                r = client.get(f"https://otx.alienvault.com/api/v1/indicators/domain/{domain}/passive_dns")
                if r.status_code == 200:
                    for rec in r.json().get("passive_dns", []):
                        h = str(rec.get("hostname", "")).lower()
                        if h.endswith(domain):
                            subdomains.add(h)
                            if rec.get("address"):
                                hosts[h] = rec["address"]
            except Exception:
                pass

            # 4) Homepage e-mail scrape
            for scheme in ("https", "http"):
                try:
                    r = client.get(f"{scheme}://{domain}")
                    if r.status_code < 400:
                        for m in _EMAIL_RE.findall(r.text):
                            if m.lower().endswith(domain) or domain in m.lower():
                                emails.add(m.lower())
                        break
                except Exception:
                    continue

        results = []
        for email in sorted(emails)[:_MAX]:
            results.append(self._result(
                f"Email: {email}", url=f"mailto:{email}",
                description=f"Harvested from {domain}", verification="harvested_email",
                confidence=70, category="email", extra={"email": email}))
        for sub in sorted(subdomains)[:_MAX]:
            ip = hosts.get(sub, "")
            results.append(self._result(
                f"Subdomain: {sub}", url=f"http://{sub}",
                description=(f"Resolves to {ip}" if ip else "Discovered via free OSINT sources"),
                verification="harvested_subdomain", confidence=75, category="domain",
                extra={"subdomain": sub, "ip": ip}))

        if not results:
            results.append(self._result(
                f"No public subdomains/emails harvested for {domain}",
                status="not_found", confidence=0))
        else:
            results.insert(0, self._result(
                f"Harvested {len(emails)} email(s) and {len(subdomains)} subdomain(s) for {domain}",
                description="Sources: crt.sh, HackerTarget, AlienVault OTX, homepage",
                verification="harvest_summary", confidence=80))
        return results
