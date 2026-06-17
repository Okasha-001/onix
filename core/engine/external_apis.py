"""
External API Integration Layer — graceful degradation (free tier first).
"""
import hashlib
import logging
import time
from typing import Dict, Optional

import httpx

logger = logging.getLogger(__name__)


def _http_client(timeout: float = 10) -> httpx.Client:
    try:
        from core.security.network_guard import raw_httpx_client
        client_cls = raw_httpx_client()
    except Exception:
        client_cls = httpx.Client
    return client_cls(timeout=timeout, follow_redirects=True)


class ExternalAPIClient:
    """Unified external APIs; works without keys via free alternatives."""

    def __init__(self, api_keys: dict = None):
        self.api_keys = api_keys or {}
        self._rate_limits: dict[str, float] = {}
        self._timeout = 10

    def _check_rate_limit(self, service: str, min_interval: float = 1.0) -> bool:
        last_call = self._rate_limits.get(service, 0)
        elapsed = time.time() - last_call
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self._rate_limits[service] = time.time()
        return True

    def _get_key(self, service: str) -> Optional[str]:
        aliases = {
            "hibp": ["hibp", "haveibeenpwned"],
            "haveibeenpwned": ["haveibeenpwned", "hibp"],
        }
        for name in aliases.get(service, [service]):
            value = self.api_keys.get(name)
            if value:
                return value
        return None

    def shodan_host_lookup(self, ip: str) -> dict:
        key = self._get_key("shodan")
        if key:
            self._check_rate_limit("shodan")
            try:
                with _http_client(self._timeout) as client:
                    resp = client.get(
                        f"https://api.shodan.io/shodan/host/{ip}",
                        params={"key": key},
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "status": "success",
                        "source": "Shodan API",
                        "ip": ip,
                        "os": data.get("os"),
                        "org": data.get("org"),
                        "isp": data.get("isp"),
                        "country": data.get("country_name"),
                        "city": data.get("city"),
                        "ports": data.get("ports", []),
                        "vulns": data.get("vulns", []),
                        "hostnames": data.get("hostnames", []),
                        "last_update": data.get("last_update"),
                    }
            except Exception as exc:
                logger.warning("Shodan API failed for %s: %s", ip, exc)

        try:
            with _http_client(self._timeout) as client:
                resp = client.get(f"https://internetdb.shodan.io/{ip}")
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "success",
                    "source": "Shodan InternetDB (Free)",
                    "ip": ip,
                    "ports": data.get("ports", []),
                    "vulns": data.get("vulns", []),
                    "hostnames": data.get("hostnames", []),
                    "cpes": data.get("cpes", []),
                    "tags": data.get("tags", []),
                }
            if resp.status_code == 404:
                return {
                    "status": "not_found",
                    "source": "Shodan InternetDB (Free)",
                    "ip": ip,
                    "message": "IP not found in Shodan InternetDB",
                }
        except Exception as exc:
            logger.error("Shodan InternetDB failed for %s: %s", ip, exc)

        return {
            "status": "limited",
            "source": "Basic IP Info",
            "ip": ip,
            "message": "Add Shodan API key in Settings for richer IP intelligence",
        }

    def shodan_search(self, query: str) -> dict:
        key = self._get_key("shodan")
        if not key:
            return {
                "status": "limited",
                "source": "Shodan",
                "message": "Shodan search requires an API key; host lookup uses InternetDB for free",
                "query": query,
            }

        self._check_rate_limit("shodan")
        try:
            with _http_client(self._timeout) as client:
                resp = client.get(
                    "https://api.shodan.io/shodan/host/search",
                    params={"key": key, "query": query},
                )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "success",
                    "source": "Shodan API",
                    "total": data.get("total", 0),
                    "matches": [
                        {
                            "ip": m.get("ip_str"),
                            "port": m.get("port"),
                            "org": m.get("org"),
                            "product": m.get("product"),
                            "country": m.get("location", {}).get("country_name"),
                        }
                        for m in data.get("matches", [])[:20]
                    ],
                }
            return {"status": "error", "code": resp.status_code}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def virustotal_url_scan(self, url: str) -> dict:
        key = self._get_key("virustotal")
        if key:
            self._check_rate_limit("virustotal", 15)
            try:
                url_id = hashlib.sha256(url.encode()).hexdigest()
                with _http_client(self._timeout) as client:
                    resp = client.get(
                        f"https://www.virustotal.com/api/v3/urls/{url_id}",
                        headers={"x-apikey": key},
                    )
                if resp.status_code == 200:
                    data = resp.json().get("data", {}).get("attributes", {})
                    stats = data.get("last_analysis_stats", {})
                    return {
                        "status": "success",
                        "source": "VirusTotal API",
                        "url": url,
                        "malicious": stats.get("malicious", 0),
                        "suspicious": stats.get("suspicious", 0),
                        "harmless": stats.get("harmless", 0),
                        "undetected": stats.get("undetected", 0),
                        "total_engines": sum(stats.values()),
                        "reputation": data.get("reputation", 0),
                        "categories": data.get("categories", {}),
                    }
            except Exception as exc:
                logger.warning("VirusTotal failed for %s: %s", url, exc)

        try:
            with _http_client(self._timeout) as client:
                resp = client.post(
                    "https://urlhaus-api.abuse.ch/v1/url/",
                    data={"url": url},
                )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "success",
                    "source": "URLhaus (Free)",
                    "url": url,
                    "threat": data.get("threat", "unknown"),
                    "tags": data.get("tags", []),
                    "query_status": data.get("query_status"),
                }
        except Exception as exc:
            logger.error("URLhaus failed for %s: %s", url, exc)

        return {
            "status": "limited",
            "source": "Basic URL Analysis",
            "url": url,
            "message": "Add VirusTotal API key in Settings for multi-engine URL scanning",
        }

    def virustotal_domain_report(self, domain: str) -> dict:
        key = self._get_key("virustotal")
        if not key:
            return {
                "status": "limited",
                "source": "VirusTotal",
                "domain": domain,
                "message": "Configure VirusTotal API key for domain reputation",
            }

        self._check_rate_limit("virustotal", 15)
        try:
            with _http_client(self._timeout) as client:
                resp = client.get(
                    f"https://www.virustotal.com/api/v3/domains/{domain}",
                    headers={"x-apikey": key},
                )
            if resp.status_code == 200:
                data = resp.json().get("data", {}).get("attributes", {})
                stats = data.get("last_analysis_stats", {})
                return {
                    "status": "success",
                    "source": "VirusTotal API",
                    "domain": domain,
                    "malicious": stats.get("malicious", 0),
                    "reputation": data.get("reputation", 0),
                    "registrar": data.get("registrar"),
                    "creation_date": data.get("creation_date"),
                    "whois": data.get("whois", "")[:500],
                }
            return {"status": "not_found", "domain": domain}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def hibp_check_email(self, email: str) -> dict:
        key = self._get_key("hibp")
        if key:
            self._check_rate_limit("hibp", 1.5)
            try:
                with _http_client(self._timeout) as client:
                    resp = client.get(
                        f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}",
                        headers={
                            "hibp-api-key": key,
                            "user-agent": "ONIX-OSINT",
                        },
                        params={"truncateResponse": "false"},
                    )
                if resp.status_code == 200:
                    breaches = resp.json()
                    return {
                        "status": "breached",
                        "source": "HaveIBeenPwned API",
                        "email": email,
                        "breach_count": len(breaches),
                        "breaches": [
                            {
                                "name": b.get("Name"),
                                "domain": b.get("Domain"),
                                "date": b.get("BreachDate"),
                                "data_classes": b.get("DataClasses", []),
                                "pwn_count": b.get("PwnCount", 0),
                            }
                            for b in breaches[:20]
                        ],
                    }
                if resp.status_code == 404:
                    return {
                        "status": "clean",
                        "source": "HaveIBeenPwned API",
                        "email": email,
                        "breach_count": 0,
                    }
            except Exception as exc:
                logger.warning("HIBP API failed for %s: %s", email, exc)

        try:
            with _http_client(self._timeout) as client:
                resp = client.get(f"https://api.xposedornot.com/v1/check-email/{email}")
            if resp.status_code == 200:
                data = resp.json()
                breaches = data.get("breaches") or data.get("Breaches") or []
                if isinstance(breaches, list) and breaches and isinstance(breaches[0], list):
                    breaches = breaches[0]
                names = [
                    b if isinstance(b, str) else b.get("name", b.get("Name", ""))
                    for b in breaches[:10]
                ]
                return {
                    "status": "breached" if names else "clean",
                    "source": "XposedOrNot (Free)",
                    "email": email,
                    "breach_count": len(names),
                    "breaches": names,
                }
            if resp.status_code == 404:
                return {
                    "status": "clean",
                    "source": "XposedOrNot (Free)",
                    "email": email,
                    "breach_count": 0,
                }
        except Exception as exc:
            logger.error("XposedOrNot failed for %s: %s", email, exc)

        return {
            "status": "limited",
            "source": "Basic Email Validation",
            "email": email,
            "message": "Add HIBP API key in Settings for authoritative breach data",
        }

    def abuseipdb_check(self, ip: str) -> dict:
        key = self._get_key("abuseipdb")
        if key:
            try:
                with _http_client(self._timeout) as client:
                    resp = client.get(
                        "https://api.abuseipdb.com/api/v2/check",
                        headers={"Key": key, "Accept": "application/json"},
                        params={"ipAddress": ip, "maxAgeInDays": 90, "verbose": True},
                    )
                if resp.status_code == 200:
                    data = resp.json().get("data", {})
                    return {
                        "status": "success",
                        "source": "AbuseIPDB API",
                        "ip": ip,
                        "abuse_confidence": data.get("abuseConfidenceScore", 0),
                        "is_whitelisted": data.get("isWhitelisted", False),
                        "country": data.get("countryCode"),
                        "isp": data.get("isp"),
                        "domain": data.get("domain"),
                        "total_reports": data.get("totalReports", 0),
                        "is_tor": data.get("isTor", False),
                    }
            except Exception as exc:
                logger.warning("AbuseIPDB failed for %s: %s", ip, exc)

        return self.shodan_host_lookup(ip)

    def geolocate_ip(self, ip: str) -> dict:
        self._check_rate_limit("ipapi", 0.7)
        try:
            with _http_client(self._timeout) as client:
                resp = client.get(f"http://ip-api.com/json/{ip}")
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success":
                    return {
                        "status": "success",
                        "source": "ip-api.com (Free)",
                        "ip": ip,
                        "country": data.get("country"),
                        "country_code": data.get("countryCode"),
                        "region": data.get("regionName"),
                        "city": data.get("city"),
                        "lat": data.get("lat"),
                        "lon": data.get("lon"),
                        "isp": data.get("isp"),
                        "org": data.get("org"),
                        "as": data.get("as"),
                        "timezone": data.get("timezone"),
                    }
            return {"status": "error", "ip": ip}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_service_status(self) -> list[dict]:
        return [
            {
                "name": "Shodan",
                "key_name": "shodan",
                "has_key": bool(self._get_key("shodan")),
                "description": "Internet-connected device search",
                "free_tier": True,
                "free_alternative": "Shodan InternetDB (no key needed)",
            },
            {
                "name": "VirusTotal",
                "key_name": "virustotal",
                "has_key": bool(self._get_key("virustotal")),
                "description": "URL and file malware scanning",
                "free_tier": True,
                "free_alternative": "URLhaus (no key needed)",
            },
            {
                "name": "HaveIBeenPwned",
                "key_name": "hibp",
                "has_key": bool(self._get_key("hibp")),
                "description": "Data breach checking",
                "free_tier": False,
                "free_alternative": "XposedOrNot (no key needed)",
            },
            {
                "name": "AbuseIPDB",
                "key_name": "abuseipdb",
                "has_key": bool(self._get_key("abuseipdb")),
                "description": "IP reputation checking",
                "free_tier": True,
                "free_alternative": "Shodan InternetDB (no key needed)",
            },
            {
                "name": "IP Geolocation",
                "key_name": "ipapi",
                "has_key": True,
                "description": "IP address geolocation",
                "free_tier": True,
                "free_alternative": "ip-api.com (no key needed)",
            },
        ]
