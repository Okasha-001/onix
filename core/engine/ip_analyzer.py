"""
ONIX — IP Intelligence Analyzer
Comprehensive IP address analysis using multiple free sources:
  Shodan InternetDB, ip-api.com, AbuseIPDB, VirusTotal, Reverse DNS, BGP/ASN
"""
import socket
import time
import re
import json
import httpx
from core.config.settings import USER_AGENTS, REQUEST_TIMEOUT
import random


class IPAnalyzer:
    """Full IP address intelligence gathering."""

    def analyze(self, ip: str, api_keys: dict = None, callback=None) -> list[dict]:
        ip = ip.strip()
        api_keys = api_keys or {}
        results = []
        steps = [
            ("IP Validation", self._validate_ip),
            ("IP Geolocation", self._geolocate),
            ("Shodan InternetDB", self._shodan_internetdb),
            ("Reverse DNS", self._reverse_dns),
            ("AbuseIPDB", lambda ip_: self._abuseipdb(ip_, api_keys.get("abuseipdb"))),
            ("VirusTotal", lambda ip_: self._virustotal_ip(ip_, api_keys.get("virustotal"))),
            ("BGP/ASN Lookup", self._bgp_asn),
        ]
        total_steps = len(steps) + 2  # + port analysis + threat classification
        for i, (name, func) in enumerate(steps):
            if callback:
                callback(None, i + 1, total_steps)
            try:
                result = func(ip)
                if result:
                    if isinstance(result, list):
                        results.extend(result)
                    else:
                        results.append(result)
            except Exception as e:
                results.append({
                    "source": name, "url": "", "status": "error",
                    "title": f"Error: {name}", "error": str(e), "response_time": "error",
                })

        # Aggregation steps — these summarise the data already collected above.
        for j, (name, func) in enumerate((
            ("Port Analysis", self._port_analysis),
            ("Threat Classification", self._threat_classify),
        ), start=len(steps)):
            if callback:
                callback(None, j + 1, total_steps)
            try:
                result = func(results)
                if result:
                    results.append(result)
            except Exception as e:
                results.append({
                    "source": name, "url": "", "status": "error",
                    "title": f"Error: {name}", "error": str(e), "response_time": "error",
                })
        return results

    @staticmethod
    def _find_extra(results: list[dict], source: str) -> dict:
        for r in results:
            if r.get("source") == source and r.get("status") == "found":
                return r.get("extra", {}) or {}
        return {}

    def _validate_ip(self, ip: str) -> dict:
        """Validate IP format and determine version."""
        try:
            socket.inet_pton(socket.AF_INET, ip)
            ip_version = "IPv4"
        except socket.error:
            try:
                socket.inet_pton(socket.AF_INET6, ip)
                ip_version = "IPv6"
            except socket.error:
                return {
                    "source": "IP Validation", "url": "", "status": "error",
                    "title": f"Invalid IP: {ip}", "response_time": "0.01s",
                }
        # Check private ranges
        private = False
        if ip_version == "IPv4":
            parts = ip.split(".")
            if parts[0] == "10" or (parts[0] == "172" and 16 <= int(parts[1]) <= 31) or \
               (parts[0] == "192" and parts[1] == "168") or parts[0] == "127":
                private = True
        return {
            "source": "IP Validation", "url": "", "status": "found",
            "title": f"IP: {ip} ({ip_version})",
            "description": f"Version: {ip_version} | Private: {'Yes' if private else 'No'}",
            "response_time": "0.01s",
            "extra": {"ip_version": ip_version, "is_private": private},
        }

    def _geolocate(self, ip: str) -> dict:
        """Get geolocation data from ip-api.com (free, no key needed)."""
        try:
            url = f"http://ip-api.com/json/{ip}?fields=status,message,country,countryCode,region,regionName,city,zip,lat,lon,timezone,isp,org,as,asname,mobile,proxy,hosting,query"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success":
                    desc_parts = [
                        f"📍 {data.get('city', '')}, {data.get('regionName', '')}, {data.get('country', '')}",
                        f"🏢 ISP: {data.get('isp', 'N/A')}",
                        f"🔗 Org: {data.get('org', 'N/A')}",
                        f"🌐 AS: {data.get('as', 'N/A')}",
                        f"⏰ Timezone: {data.get('timezone', '')}",
                    ]
                    flags = []
                    if data.get("proxy"):
                        flags.append("🔒 Proxy/VPN")
                    if data.get("hosting"):
                        flags.append("☁️ Hosting")
                    if data.get("mobile"):
                        flags.append("📱 Mobile")
                    if flags:
                        desc_parts.append(" | ".join(flags))
                    return {
                        "source": "IP Geolocation", "url": f"https://ip-api.com/#{ip}",
                        "status": "found", "title": f"Location: {data.get('city', '')}, {data.get('country', '')}",
                        "description": " | ".join(desc_parts),
                        "response_time": f"{elapsed}s",
                        "extra": {
                            "lat": data.get("lat"), "lng": data.get("lon"),
                            "country": data.get("country"), "city": data.get("city"),
                            "isp": data.get("isp"), "org": data.get("org"),
                            "is_proxy": data.get("proxy"), "is_hosting": data.get("hosting"),
                        },
                    }
        except Exception as e:
            return {"source": "IP Geolocation", "url": "", "status": "error",
                    "title": "Geolocation failed", "error": str(e), "response_time": "error"}
        return None

    def _shodan_internetdb(self, ip: str) -> dict:
        """Query Shodan InternetDB (free, no API key required)."""
        try:
            url = f"https://internetdb.shodan.io/{ip}"
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                ports = data.get("ports", [])
                vulns = data.get("vulns", [])
                hostnames = data.get("hostnames", [])
                cpes = data.get("cpes", [])
                tags = data.get("tags", [])
                desc_parts = []
                if ports:
                    desc_parts.append(f"🔓 Ports ({len(ports)}): {', '.join(str(p) for p in ports[:15])}")
                if vulns:
                    desc_parts.append(f"⚠️ Vulns ({len(vulns)}): {', '.join(vulns[:8])}")
                if hostnames:
                    desc_parts.append(f"🌐 Hosts: {', '.join(hostnames[:5])}")
                if tags:
                    desc_parts.append(f"🏷️ Tags: {', '.join(tags)}")
                return {
                    "source": "Shodan InternetDB", "url": f"https://www.shodan.io/host/{ip}",
                    "status": "found", "title": f"Shodan: {len(ports)} ports, {len(vulns)} vulnerabilities",
                    "description": " | ".join(desc_parts) if desc_parts else "No data found",
                    "response_time": f"{elapsed}s",
                    "extra": {"ports": ports, "vulns": vulns, "hostnames": hostnames, "cpes": cpes, "tags": tags},
                }
            elif resp.status_code == 404:
                return {
                    "source": "Shodan InternetDB", "url": f"https://www.shodan.io/host/{ip}",
                    "status": "not_found", "title": "IP not found in Shodan InternetDB",
                    "response_time": f"{elapsed}s",
                }
        except Exception as e:
            return {"source": "Shodan InternetDB", "url": "", "status": "error",
                    "title": "Shodan lookup failed", "error": str(e), "response_time": "error"}
        return None

    def _reverse_dns(self, ip: str) -> dict:
        """Perform reverse DNS lookup."""
        try:
            start = time.time()
            hostnames = socket.gethostbyaddr(ip)
            elapsed = round(time.time() - start, 2)
            hostname = hostnames[0]
            aliases = hostnames[1]
            return {
                "source": "Reverse DNS", "url": "", "status": "found",
                "title": f"PTR: {hostname}",
                "description": f"Hostname: {hostname}" + (f" | Aliases: {', '.join(aliases)}" if aliases else ""),
                "response_time": f"{elapsed}s",
            }
        except socket.herror:
            return {"source": "Reverse DNS", "url": "", "status": "not_found",
                    "title": "No PTR record found", "response_time": "0.1s"}
        except Exception as e:
            return {"source": "Reverse DNS", "url": "", "status": "error",
                    "title": "Reverse DNS failed", "error": str(e), "response_time": "error"}

    def _abuseipdb(self, ip: str, api_key: str = None) -> dict:
        """Check IP reputation on AbuseIPDB."""
        if not api_key:
            return {"source": "AbuseIPDB", "url": f"https://www.abuseipdb.com/check/{ip}",
                    "status": "unknown", "title": f"AbuseIPDB: Check {ip}",
                    "description": "Add AbuseIPDB API key in Settings for detailed abuse data",
                    "response_time": "N/A", "verification": "manual_review"}
        try:
            url = "https://api.abuseipdb.com/api/v2/check"
            headers = {"Key": api_key, "Accept": "application/json"}
            params = {"ipAddress": ip, "maxAgeInDays": 90, "verbose": True}
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=headers, params=params)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                score = data.get("abuseConfidenceScore", 0)
                reports = data.get("totalReports", 0)
                usage = data.get("usageType", "N/A")
                isp = data.get("isp", "N/A")
                domain = data.get("domain", "N/A")
                return {
                    "source": "AbuseIPDB", "url": f"https://www.abuseipdb.com/check/{ip}",
                    "status": "found",
                    "title": f"Abuse Score: {score}% ({reports} reports)",
                    "description": f"ISP: {isp} | Domain: {domain} | Usage: {usage} | Whitelisted: {data.get('isWhitelisted', False)}",
                    "response_time": f"{elapsed}s",
                    "extra": {"abuse_score": score, "total_reports": reports},
                }
        except Exception as e:
            return {"source": "AbuseIPDB", "url": "", "status": "error",
                    "title": "AbuseIPDB check failed", "error": str(e), "response_time": "error"}
        return None

    def _virustotal_ip(self, ip: str, api_key: str = None) -> dict:
        """Check IP on VirusTotal."""
        if not api_key:
            return {"source": "VirusTotal", "url": f"https://www.virustotal.com/gui/ip-address/{ip}",
                    "status": "unknown", "title": f"VirusTotal: Analyze {ip}",
                    "description": "Add VirusTotal API key in Settings for detailed threat data",
                    "response_time": "N/A", "verification": "manual_review"}
        try:
            url = f"https://www.virustotal.com/api/v3/ip_addresses/{ip}"
            headers = {"x-apikey": api_key, "accept": "application/json"}
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=headers)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json().get("data", {}).get("attributes", {})
                stats = data.get("last_analysis_stats", {})
                malicious = stats.get("malicious", 0)
                suspicious = stats.get("suspicious", 0)
                harmless = stats.get("harmless", 0)
                total = malicious + suspicious + harmless + stats.get("undetected", 0)
                return {
                    "source": "VirusTotal", "url": f"https://www.virustotal.com/gui/ip-address/{ip}",
                    "status": "found",
                    "title": f"VT: {malicious} malicious, {suspicious} suspicious / {total} engines",
                    "description": f"Country: {data.get('country', 'N/A')} | AS: {data.get('as_owner', 'N/A')} | Network: {data.get('network', 'N/A')}",
                    "response_time": f"{elapsed}s",
                    "extra": {"malicious": malicious, "suspicious": suspicious},
                }
        except Exception as e:
            return {"source": "VirusTotal", "url": "", "status": "error",
                    "title": "VirusTotal check failed", "error": str(e), "response_time": "error"}
        return None

    def _bgp_asn(self, ip: str) -> dict:
        """Get BGP/ASN information."""
        try:
            url = f"https://api.bgpview.io/ip/{ip}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                prefixes = data.get("prefixes", [])
                if prefixes:
                    pfx = prefixes[0]
                    asn_info = pfx.get("asn", {})
                    return {
                        "source": "BGP/ASN Lookup", "url": f"https://bgpview.io/ip/{ip}",
                        "status": "found",
                        "title": f"AS{asn_info.get('asn', 'N/A')} — {asn_info.get('name', 'N/A')}",
                        "description": f"Prefix: {pfx.get('prefix', '')} | Org: {asn_info.get('description', '')} | Country: {asn_info.get('country_code', '')}",
                        "response_time": f"{elapsed}s",
                    }
        except Exception:
            pass
        return None

    # Common port → service map for human-readable port analysis.
    _PORT_SERVICES = {
        21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 80: "HTTP",
        110: "POP3", 143: "IMAP", 443: "HTTPS", 445: "SMB", 3306: "MySQL",
        3389: "RDP", 5432: "PostgreSQL", 6379: "Redis", 8080: "HTTP-alt",
        8443: "HTTPS-alt", 9200: "Elasticsearch", 27017: "MongoDB", 5900: "VNC",
    }
    # Ports that are noteworthy when exposed to the internet.
    _RISKY_PORTS = {23, 445, 3389, 3306, 5432, 6379, 9200, 27017, 5900}

    def _port_analysis(self, results: list[dict]) -> dict:
        """Summarise open ports/services discovered by Shodan InternetDB."""
        extra = self._find_extra(results, "Shodan InternetDB")
        ports = extra.get("ports", [])
        if not ports:
            return None
        labelled = [f"{p} ({self._PORT_SERVICES[p]})" if p in self._PORT_SERVICES else str(p) for p in ports]
        risky = [p for p in ports if p in self._RISKY_PORTS]
        desc = f"Open services: {', '.join(labelled[:20])}"
        if risky:
            risky_lbl = ", ".join(f"{p} ({self._PORT_SERVICES.get(p, '?')})" for p in risky)
            desc += f" | ⚠️ Exposed sensitive: {risky_lbl}"
        return {
            "source": "Port Analysis", "url": "", "status": "found",
            "title": f"{len(ports)} open port(s){' — ' + str(len(risky)) + ' sensitive' if risky else ''}",
            "description": desc, "response_time": "0.01s",
            "extra": {"open_ports": ports, "risky_ports": risky},
        }

    def _threat_classify(self, results: list[dict]) -> dict:
        """Classify IP threat level by aggregating the collected intelligence."""
        geo = self._find_extra(results, "IP Geolocation")
        shodan = self._find_extra(results, "Shodan InternetDB")

        score = 0
        factors = []
        if geo.get("is_proxy"):
            score += 25
            factors.append("Proxy/VPN endpoint")
        if geo.get("is_hosting"):
            score += 10
            factors.append("Hosting/datacenter IP")
        vulns = shodan.get("vulns", []) or []
        if vulns:
            score += min(40, len(vulns) * 8)
            factors.append(f"{len(vulns)} known CVE(s)")
        tags = shodan.get("tags", []) or []
        for tag in tags:
            if tag.lower() in {"malware", "botnet", "compromised", "c2", "scanner", "tor"}:
                score += 20
                factors.append(f"Shodan tag: {tag}")
        risky = [p for p in shodan.get("ports", []) if p in self._RISKY_PORTS]
        if risky:
            score += min(20, len(risky) * 5)
            factors.append(f"{len(risky)} exposed sensitive port(s)")

        # AbuseIPDB / VirusTotal textual signals from their result descriptions.
        for r in results:
            src = r.get("source", "")
            if src == "AbuseIPDB" and r.get("status") == "found":
                m = re.search(r"(\d{1,3})%", r.get("description", "") + r.get("title", ""))
                if m:
                    abuse = int(m.group(1))
                    score += min(30, abuse // 3)
                    if abuse:
                        factors.append(f"AbuseIPDB confidence {abuse}%")
            if src == "VirusTotal" and r.get("status") == "found":
                m = re.search(r"(\d+)\s*/\s*\d+\s*malicious|(\d+)\s+malicious", r.get("description", ""))
                if m:
                    mal = int(next(g for g in m.groups() if g))
                    if mal:
                        score += min(30, mal * 5)
                        factors.append(f"VirusTotal {mal} malicious detection(s)")

        score = min(100, score)
        level = "Low" if score < 30 else ("Medium" if score < 60 else ("High" if score < 85 else "Critical"))
        return {
            "source": "Threat Classification", "url": "", "status": "found",
            "title": f"Threat level: {level} ({score}/100)",
            "description": "Signals: " + ("; ".join(factors) if factors else "no elevated risk indicators found"),
            "response_time": "0.01s",
            "extra": {"threat_score": score, "threat_level": level, "factors": factors},
        }
