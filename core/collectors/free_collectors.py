"""
ONIX — Free Massive OSINT Collectors
نظام يجمع البيانات من مصادر مجانية 100% ويشمل:
- Metadata Sources (DNS, WHOIS, SSL)
- Public APIs & Threat Feeds
- Web & Social Crawlers
"""
import logging
import httpx
import asyncio
from typing import Dict, Any, List
import socket
import ssl
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

class MassiveFreeCollectors:
    """
    يحتوي على مجموعة من Collectors المجانية التي تغطي مختلف الـ OSINT Domains.
    لا يحتاج أي API Keys مدفوعة.
    """

    def __init__(self):
        self.timeout = 15.0

    async def _fetch_json(self, url: str) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.debug(f"Failed to fetch {url}: {e}")
        return {}
        
    async def _fetch_text(self, url: str) -> str:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return resp.text
        except Exception as e:
            logger.debug(f"Failed to fetch {url}: {e}")
        return ""

    # ==========================================
    # 1. PUBLIC METADATA SOURCES
    # ==========================================
    
    async def get_ssl_certificate(self, hostname: str) -> Dict[str, Any]:
        """استخراج بيانات الـ SSL مجاناً، يكشف البنية التحتية."""
        try:
            # We use a trick with socket and ssl to get cert details without external APIs
            context = ssl.create_default_context()
            with socket.create_connection((hostname, 443), timeout=5) as sock:
                with context.wrap_socket(sock, server_hostname=hostname) as ssock:
                    cert = ssock.getpeercert()
                    return {
                        "source": "SSL Metadata",
                        "issuer": dict(x[0] for x in cert.get('issuer', [])),
                        "subject": dict(x[0] for x in cert.get('subject', [])),
                        "valid_from": cert.get('notBefore'),
                        "valid_to": cert.get('notAfter'),
                        "san": cert.get('subjectAltName', [])
                    }
        except Exception as e:
            return {"source": "SSL Metadata", "error": str(e)}

    # ==========================================
    # 2. THREAT & PHISHING FEEDS
    # ==========================================
    
    async def check_urlhaus(self, domain_or_url: str) -> Dict[str, Any]:
        """البحث في قاعدة بيانات URLhaus المجانية للبرمجيات الخبيثة."""
        # API doesn't require auth for basic checks
        payload = {'url': domain_or_url}
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post("https://urlhaus-api.abuse.ch/v1/url/", data=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "source": "URLhaus",
                        "status": data.get("query_status"),
                        "threat": data.get("threat", "unknown"),
                        "tags": data.get("tags", [])
                    }
        except Exception:
            pass
        return {}

    async def fetch_openphish(self) -> List[str]:
        """جلب قائمة الـ Phishing الحالية من OpenPhish مجاناً."""
        text = await self._fetch_text("https://openphish.com/feed.txt")
        return [line.strip() for line in text.split("\n") if line.strip()]

    # ==========================================
    # 3. SOCIAL & PUBLIC PLATFORMS
    # ==========================================

    async def search_reddit(self, keyword: str) -> List[Dict[str, Any]]:
        """البحث في Reddit باستخدام الـ JSON API المفتوح."""
        url = f"https://www.reddit.com/search.json?q={keyword}&limit=10"
        # Reddit requires a custom User-Agent
        headers = {"User-Agent": "Mozilla/5.0 ONIX Bot/1.0"}
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    results = []
                    for child in data.get("data", {}).get("children", []):
                        post = child["data"]
                        results.append({
                            "source": "Reddit",
                            "title": post.get("title"),
                            "author": post.get("author"),
                            "subreddit": post.get("subreddit"),
                            "url": f"https://reddit.com{post.get('permalink')}",
                            "timestamp": post.get("created_utc")
                        })
                    return results
        except Exception as e:
            logger.debug(f"Reddit search failed: {e}")
        return []

    async def search_mastodon(self, keyword: str) -> List[Dict[str, Any]]:
        """البحث في شبكة Mastodon (Fediverse) باستخدام API مجاني."""
        url = f"https://mastodon.social/api/v2/search?q={keyword}&limit=5"
        data = await self._fetch_json(url)
        results = []
        for status in data.get("statuses", []):
            results.append({
                "source": "Mastodon",
                "content": status.get("content"), # HTML needs cleaning later
                "author": status.get("account", {}).get("username"),
                "url": status.get("url"),
                "timestamp": status.get("created_at")
            })
        return results

    # ==========================================
    # 4. INFRASTRUCTURE & ARCHIVES
    # ==========================================

    async def get_github_user_events(self, username: str) -> List[Dict[str, Any]]:
        """استخراج النشاط العام لمستخدم على Github."""
        url = f"https://api.github.com/users/{username}/events/public"
        data = await self._fetch_json(url)
        results = []
        if isinstance(data, list):
            for event in data[:10]:
                results.append({
                    "source": "GitHub",
                    "type": event.get("type"),
                    "repo": event.get("repo", {}).get("name"),
                    "timestamp": event.get("created_at")
                })
        return results

    async def run_all_collectors(self, target: str, target_type: str) -> Dict[str, Any]:
        """
        تشغيل جميع الـ Collectors المناسبة للـ Target في نفس الوقت.
        """
        tasks = []
        task_names = []
        
        if target_type == "domain":
            tasks.append(self.get_ssl_certificate(target))
            task_names.append("ssl_cert")
            tasks.append(self.check_urlhaus(target))
            task_names.append("urlhaus")
            
        elif target_type in ["keyword", "username"]:
            tasks.append(self.search_reddit(target))
            task_names.append("reddit")
            tasks.append(self.search_mastodon(target))
            task_names.append("mastodon")
            if target_type == "username":
                tasks.append(self.get_github_user_events(target))
                task_names.append("github")
                
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        final_output = {}
        for name, result in zip(task_names, results):
            if isinstance(result, Exception):
                final_output[name] = {"error": str(result)}
            else:
                final_output[name] = result
                
        return final_output
