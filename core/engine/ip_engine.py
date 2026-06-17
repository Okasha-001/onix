"""
ONIX — IP Engine (Full OSINT)
Covers: GeoIP, ASN, Open Ports, Shodan InternetDB, AbuseIPDB, VirusTotal, Reverse DNS
"""
import asyncio
import logging
import socket
from typing import List, Dict, Any

import httpx

logger = logging.getLogger(__name__)


class IPEngine:
    """Complete IP OSINT Engine."""

    def __init__(self, api_keys: dict = None):
        self.api_keys = api_keys or {}

    def analyze(self, ip: str, callback=None) -> List[Dict]:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        results = []
        try:
            results = loop.run_until_complete(self._analyze_async(ip, callback))
        finally:
            loop.close()
        return results

    async def _analyze_async(self, ip: str, callback) -> List[Dict]:
        results = []

        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            tasks = [
                self._geoip_ipinfo(client, ip),
                self._reverse_dns(ip),
                self._abuseipdb(client, ip),
                self._virustotal(client, ip),
                self._shodan_internetdb(client, ip),
                self._bgp_he(client, ip),
            ]

            gathered = await asyncio.gather(*tasks, return_exceptions=True)

            for i, res in enumerate(gathered):
                if isinstance(res, list):
                    for r in res:
                        results.append(r)
                        if callback:
                            callback(r, len(results), len(tasks))
                elif isinstance(res, dict) and res:
                    results.append(res)
                    if callback:
                        callback(res, i + 1, len(tasks))

        return results

    async def _geoip_ipinfo(self, client, ip: str) -> Dict:
        """ipinfo.io — free, 50k req/month, no key needed for basic."""
        try:
            resp = await client.get(f"https://ipinfo.io/{ip}/json")
            if resp.status_code == 200:
                d = resp.json()
                return {
                    "source": "ipinfo.io GeoIP",
                    "url": f"https://ipinfo.io/{ip}",
                    "status": "found",
                    "title": f"Location: {d.get('city', '?')}, {d.get('country', '?')}",
                    "description": f"City: {d.get('city', '?')} | Region: {d.get('region', '?')} | Country: {d.get('country', '?')} | Org: {d.get('org', '?')} | Timezone: {d.get('timezone', '?')}",
                    "response_time": "OK",
                    "data": d,
                }
            return {}
        except Exception as e:
            return {"source": "ipinfo.io", "status": "error", "title": "GeoIP Error", "description": str(e)}

    async def _reverse_dns(self, ip: str) -> Dict:
        """Reverse DNS lookup."""
        try:
            loop = asyncio.get_event_loop()
            hostname = await loop.run_in_executor(None, lambda: socket.gethostbyaddr(ip)[0])
            return {
                "source": "Reverse DNS",
                "url": ip,
                "status": "found",
                "title": f"Hostname: {hostname}",
                "description": f"Reverse DNS: {ip} -> {hostname}",
                "response_time": "OK",
                "data": {"hostname": hostname, "ip": ip}
            }
        except socket.herror:
            return {
                "source": "Reverse DNS",
                "url": ip,
                "status": "not_found",
                "title": "No reverse DNS",
                "description": f"No PTR record for {ip}",
                "response_time": "OK",
            }
        except Exception as e:
            return {}

    async def _abuseipdb(self, client, ip: str) -> Dict:
        """AbuseIPDB reputation check."""
        api_key = self.api_keys.get("abuseipdb", "")
        if not api_key:
            return {
                "source": "AbuseIPDB",
                "status": "skipped",
                "title": "AbuseIPDB — API key required",
                "description": "Add abuseipdb key in Settings -> API Keys. Free at abuseipdb.com",
            }

        try:
            resp = await client.get(
                "https://api.abuseipdb.com/api/v2/check",
                headers={"Key": api_key, "Accept": "application/json"},
                params={"ipAddress": ip, "maxAgeInDays": "90", "verbose": "true"}
            )
            if resp.status_code == 200:
                d = resp.json().get("data", {})
                score = d.get("abuseConfidenceScore", 0)
                status = "malicious" if score > 75 else "suspicious" if score > 25 else "clean"
                return {
                    "source": "AbuseIPDB",
                    "url": f"https://www.abuseipdb.com/check/{ip}",
                    "status": "found",
                    "title": f"Reputation: {status.upper()} (Score: {score}%)",
                    "description": f"Reports: {d.get('totalReports', 0)} | ISP: {d.get('isp', '?')} | Tor: {d.get('isTor', False)} | Usage: {d.get('usageType', '?')}",
                    "response_time": "OK",
                    "data": d,
                }
            return {}
        except Exception as e:
            return {"source": "AbuseIPDB", "status": "error", "title": "Error", "description": str(e)}

    async def _virustotal(self, client, ip: str) -> Dict:
        """VirusTotal IP report."""
        api_key = self.api_keys.get("virustotal", "")
        if not api_key:
            return {
                "source": "VirusTotal",
                "status": "skipped",
                "title": "VirusTotal — API key required",
                "description": "Add virustotal key in Settings -> API Keys. Free at virustotal.com",
            }

        try:
            resp = await client.get(
                f"https://www.virustotal.com/api/v3/ip_addresses/{ip}",
                headers={"x-apikey": api_key}
            )
            if resp.status_code == 200:
                attrs = resp.json().get("data", {}).get("attributes", {})
                stats = attrs.get("last_analysis_stats", {})
                mal = stats.get("malicious", 0)
                total = sum(stats.values()) or 1

                return {
                    "source": "VirusTotal",
                    "url": f"https://www.virustotal.com/gui/ip-address/{ip}",
                    "status": "found",
                    "title": f"VT Score: {mal}/{total} engines flagged",
                    "description": f"Malicious: {mal} | Suspicious: {stats.get('suspicious', 0)} | ASN: {attrs.get('asn', '?')} | AS Owner: {attrs.get('as_owner', '?')}",
                    "response_time": "OK",
                    "data": attrs,
                }
            return {}
        except Exception as e:
            return {"source": "VirusTotal", "status": "error", "title": "Error", "description": str(e)}

    async def _shodan_internetdb(self, client, ip: str) -> Dict:
        """Shodan InternetDB — free, no API key."""
        try:
            resp = await client.get(f"https://internetdb.shodan.io/{ip}")
            if resp.status_code == 200:
                d = resp.json()
                ports = d.get("ports", [])
                vulns = d.get("vulns", [])
                hostnames = d.get("hostnames", [])

                return {
                    "source": "Shodan InternetDB",
                    "url": f"https://www.shodan.io/host/{ip}",
                    "status": "found",
                    "title": f"Open Ports: {', '.join(str(p) for p in ports[:10])}",
                    "description": f"Ports: {len(ports)} | Vulns: {len(vulns)} | Hostnames: {', '.join(hostnames[:3]) if hostnames else 'None'}",
                    "response_time": "OK",
                    "data": d,
                }
            return {}
        except Exception:
            return {}

    async def _bgp_he(self, client, ip: str) -> Dict:
        """BGP.he.net — ASN and BGP routing info. Free, no key needed."""
        try:
            resp = await client.get(f"https://bgp.he.net/ip/{ip}", 
                                    headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "lxml")

                info_parts = []
                for row in soup.select("table tr")[:10]:
                    cells = row.find_all("td")
                    if len(cells) >= 2:
                        key = cells[0].get_text(strip=True)
                        val = cells[1].get_text(strip=True)
                        if key and val:
                            info_parts.append(f"{key}: {val}")

                if info_parts:
                    return {
                        "source": "BGP.he.net",
                        "url": f"https://bgp.he.net/ip/{ip}",
                        "status": "found",
                        "title": "BGP / ASN Info",
                        "description": " | ".join(info_parts[:5]),
                        "response_time": "OK",
                    }
            return {}
        except Exception:
            return {}
