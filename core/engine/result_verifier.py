import httpx
import asyncio
from typing import Dict, Any
from core.utils.url_validator import is_valid_url

class ResultVerifier:
    """
    Verifies URLs for search results to avoid False Positives.
    Does an HTTP HEAD/GET request to ensure the URL actually exists (200, 301, 302).
    """
    def __init__(self):
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    async def verify_url_async(self, url: str) -> str:
        """Returns 'verified', 'unverified', or 'dead_link'"""
        if not is_valid_url(url):
            return "unverified"
            
        try:
            async with httpx.AsyncClient(timeout=5.0, verify=True, follow_redirects=True) as client:
                response = await client.head(url, headers=self.headers)
                if response.status_code in (405, 403):  # Method not allowed or forbidden, try GET
                    response = await client.get(url, headers=self.headers)
                
                if response.status_code in (200, 301, 302, 304):
                    return "verified"
                elif response.status_code == 404:
                    return "dead_link"
                else:
                    return "unverified"
        except Exception:
            return "unverified"

    def verify_url_sync(self, url: str) -> str:
        if not is_valid_url(url):
            return "unverified"
            
        try:
            with httpx.Client(timeout=5.0, verify=True, follow_redirects=True) as client:
                response = client.head(url, headers=self.headers)
                if response.status_code in (405, 403):
                    response = client.get(url, headers=self.headers)
                    
                if response.status_code in (200, 301, 302, 304):
                    return "verified"
                elif response.status_code == 404:
                    return "dead_link"
                else:
                    return "unverified"
        except Exception:
            return "unverified"

    def process_result(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """Processes a single search result dictionary and adds verification status."""
        if result.get("verification") in {
            "local_authorized",
            "policy_guard",
            "manual_review",
            "platform_verified",
            "candidate_only",
            "model_boundary",
            "identity_resolution",
            "analysis",
            "not_found",
            "missing_positive_marker",
        }:
            return result
        url = result.get('url', '')
        if url:
            status = self.verify_url_sync(url)
            result['verification'] = status
            
            # If it was marked as found but link is dead, demote it
            if result.get('status') == 'found' and status == 'dead_link':
                result['status'] = 'unverified'
        else:
            result['verification'] = "unverified"
            
        return result
