"""
ONIX — Web Scraper
Scrape public metadata from URLs (title, meta, text, links)
"""
import httpx
from bs4 import BeautifulSoup
from core.config.settings import USER_AGENTS, REQUEST_TIMEOUT
import random


class WebScraper:
    def __init__(self):
        self._headers = {"User-Agent": random.choice(USER_AGENTS)}

    def scrape_url(self, url: str) -> list[dict]:
        """List wrapper used by the search dispatcher."""
        return [self.scrape(url)]

    def scrape(self, url: str) -> dict:
        # SSRF guard: never fetch a user-supplied URL that points at internal
        # infrastructure (localhost, private ranges, cloud metadata, ...).
        from core.security.ssrf_guard import is_safe_url

        safe, reason = is_safe_url(url)
        if not safe:
            return {"source": "Web Scraper", "url": url, "status": "error",
                    "title": "Blocked unsafe URL", "error": f"SSRF guard: {reason}"}
        try:
            with httpx.Client(timeout=REQUEST_TIMEOUT, follow_redirects=True) as client:
                resp = client.get(url, headers=self._headers)

            soup = BeautifulSoup(resp.text, "lxml")
            title = soup.title.string.strip() if soup.title and soup.title.string else ""
            meta_desc = ""
            meta_tag = soup.find("meta", attrs={"name": "description"})
            if meta_tag:
                meta_desc = meta_tag.get("content", "")

            og_title = ""
            og_tag = soup.find("meta", attrs={"property": "og:title"})
            if og_tag:
                og_title = og_tag.get("content", "")

            og_desc = ""
            og_desc_tag = soup.find("meta", attrs={"property": "og:description"})
            if og_desc_tag:
                og_desc = og_desc_tag.get("content", "")

            og_image = ""
            og_img_tag = soup.find("meta", attrs={"property": "og:image"})
            if og_img_tag:
                og_image = og_img_tag.get("content", "")

            # Extract visible text (limited)
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            text = soup.get_text(separator=" ", strip=True)[:3000]

            # Extract links
            links = []
            for a in soup.find_all("a", href=True)[:50]:
                href = a["href"]
                if href.startswith("http"):
                    links.append({"text": a.get_text(strip=True)[:100], "url": href})

            # Extract emails
            import re
            emails = list(set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', resp.text)))

            return {
                "source": "Web Scraper", "url": url, "status": "found",
                "title": title or og_title or url,
                "description": meta_desc or og_desc,
                "content": text, "links": links, "emails": emails,
                "og_image": og_image, "response_time": "OK",
            }
        except Exception as e:
            return {"source": "Web Scraper", "url": url, "status": "error",
                    "title": f"Error scraping {url}", "error": str(e)}
