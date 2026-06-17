"""
core/collectors/free_osint_sources.py
مجموعة collectors لمصادر OSINT مجانية حقيقية
"""
import httpx
import logging
from urllib.parse import quote

logger = logging.getLogger(__name__)
TIMEOUT = 10


class CertificateTransparencyCollector:
    """
    crt.sh — Certificate Transparency logs
    مجاني تماماً — لا يحتاج API key
    مصدر ممتاز لاكتشاف subdomains
    """

    def collect(self, domain: str) -> list[dict]:
        try:
            url = f"https://crt.sh/?q=%.{domain}&output=json"
            resp = httpx.get(url, timeout=TIMEOUT)
            if resp.status_code != 200:
                return []
            data = resp.json()
            results = []
            seen = set()
            for entry in data[:50]:
                name = entry.get("name_value", "").replace("*.", "")
                for subdomain in name.split("\n"):
                    subdomain = subdomain.strip()
                    if subdomain and subdomain not in seen:
                        seen.add(subdomain)
                        results.append({
                            "source": "Certificate Transparency (crt.sh)",
                            "url": f"https://{subdomain}",
                            "title": subdomain,
                            "description": f"Subdomain found in CT logs. Issuer: {entry.get('issuer_name', '')}",
                            "status": "found",
                            "category": "subdomain",
                            "confidence": 0.9,
                        })
            return results
        except Exception as e:
            logger.error(f"CT collector error: {e}")
            return []


class DNSCollector:
    """
    جمع DNS records — مجاني تماماً
    """

    def collect(self, domain: str) -> list[dict]:
        try:
            import dns.resolver
            results = []
            record_types = ["A", "AAAA", "MX", "NS", "TXT", "CNAME"]
            for rtype in record_types:
                try:
                    answers = dns.resolver.resolve(domain, rtype, lifetime=5)
                    for rdata in answers:
                        results.append({
                            "source": f"DNS {rtype} Record",
                            "title": f"{rtype}: {rdata}",
                            "description": f"DNS {rtype} record for {domain}",
                            "status": "found",
                            "category": "dns",
                            "data": str(rdata),
                            "record_type": rtype,
                            "confidence": 0.95,
                        })
                except Exception:
                    pass
            return results
        except Exception as e:
            logger.error(f"DNS collector error: {e}")
            return []


class CommonCrawlCollector:
    """
    Common Crawl — أضخم dataset مفتوح على الإنترنت
    مجاني تماماً — مليارات صفحات مفهرسة
    """

    def search(self, query: str, limit: int = 10) -> list[dict]:
        try:
            # استخدام Common Crawl Index
            url = f"https://index.commoncrawl.org/CC-MAIN-2024-10-index"
            params = {
                "url": f"*{query}*",
                "output": "json",
                "limit": limit,
            }
            resp = httpx.get(url, params=params, timeout=15)
            results = []
            for line in resp.text.strip().split("\n")[:limit]:
                if not line:
                    continue
                import json
                try:
                    entry = json.loads(line)
                    results.append({
                        "source": "Common Crawl",
                        "url": entry.get("url", ""),
                        "title": entry.get("filename", ""),
                        "description": f"Found in Common Crawl index. Status: {entry.get('status', '')}",
                        "status": "found",
                        "category": "web_archive",
                        "confidence": 0.7,
                    })
                except Exception:
                    pass
            return results
        except Exception as e:
            logger.error(f"Common Crawl error: {e}")
            return []


class PassiveDNSCollector:
    """
    Passive DNS من CIRCL.lu — مجاني تماماً
    يعطي تاريخ DNS records للـ domains
    """

    BASE_URL = "https://www.circl.lu/pdns/query/"

    def collect(self, query: str) -> list[dict]:
        """query: IP address أو domain name."""
        try:
            resp = httpx.get(
                f"{self.BASE_URL}{quote(query)}",
                auth=("user", "pass"),  # اعمل account مجاني على circl.lu
                timeout=10,
            )
            if resp.status_code != 200:
                return []
            import json
            results = []
            for line in resp.text.strip().split("\n"):
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    results.append({
                        "source": "CIRCL Passive DNS",
                        "title": f"{entry.get('rrtype', '')}: {entry.get('rdata', '')}",
                        "description": f"Passive DNS record. First seen: {entry.get('time_first', '')}",
                        "status": "found",
                        "category": "passive_dns",
                        "confidence": 0.85,
                        "raw_data": entry,
                    })
                except Exception:
                    pass
            return results
        except Exception as e:
            logger.error(f"Passive DNS error: {e}")
            return []


class WaybackMachineCollector:
    """
    Wayback Machine — مجاني تماماً
    يجمع snapshots تاريخية للمواقع
    """

    def collect_snapshots(self, url: str) -> list[dict]:
        try:
            cdx_url = (
                f"http://web.archive.org/cdx/search/cdx"
                f"?url={quote(url)}&output=json&limit=20&fl=timestamp,statuscode,mimetype"
            )
            resp = httpx.get(cdx_url, timeout=15)
            data = resp.json()
            if len(data) <= 1:
                return []
            results = []
            for row in data[1:][:20]:  # Skip header
                timestamp, status, mime = row[0], row[1], row[2]
                year = timestamp[:4]
                results.append({
                    "source": "Wayback Machine",
                    "url": f"https://web.archive.org/web/{timestamp}/{url}",
                    "title": f"Archived snapshot ({year})",
                    "description": f"HTTP {status} — {mime}",
                    "status": "found",
                    "category": "archive",
                    "timestamp": timestamp,
                    "confidence": 0.9,
                })
            return results
        except Exception as e:
            logger.error(f"Wayback error: {e}")
            return []
