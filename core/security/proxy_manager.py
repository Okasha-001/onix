"""
ONIX — Proxy & OPSEC Manager
Handles proxy rotation, Tor routing, user-agent randomization, and rate-limiting.
"""
import random
import time
import httpx
from typing import Dict, Optional

# stem (and the heavy cryptography stack it drags in) is imported lazily in
# renew_tor_ip(): only Tor users pay that cost — not every app startup.
def _stem():
    try:
        from stem import Signal
        from stem.control import Controller
        return Signal, Controller
    except ImportError:
        return None, None

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
]

class ProxyManager:
    """Manages secure outbound connections."""

    def __init__(self, use_tor: bool = False, proxies: list[str] = None):
        self._use_tor = use_tor
        self._proxies = proxies or []
        self._current_proxy_idx = 0
        self._rate_limits: Dict[str, float] = {}

    def get_random_ua(self) -> str:
        """Get a random modern User-Agent."""
        return random.choice(USER_AGENTS)

    def get_headers(self) -> dict:
        """Get standard OPSEC headers."""
        return {
            "User-Agent": self.get_random_ua(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1"
        }

    def _get_proxy_url(self) -> Optional[str]:
        if self._use_tor:
            return "socks5://127.0.0.1:9050"
        
        if self._proxies:
            proxy = self._proxies[self._current_proxy_idx]
            self._current_proxy_idx = (self._current_proxy_idx + 1) % len(self._proxies)
            return proxy
        
        return None

    def renew_tor_ip(self) -> bool:
        """Signal Tor to establish a new circuit."""
        if not self._use_tor:
            return False
        Signal, Controller = _stem()
        if Controller is None:
            return False

        try:
            with Controller.from_port(port=9051) as controller:
                controller.authenticate()  # Assumes Tor is configured without password or with cookie
                controller.signal(Signal.NEWNYM)
                time.sleep(2) # Give Tor some time to build new circuits
            return True
        except Exception as e:
            print(f"Failed to renew Tor identity: {e}")
            return False

    def get_client(self, timeout: int = 15, verify_ssl: bool = True) -> httpx.Client:
        """Get an httpx client configured with proxies and headers."""
        proxy_url = self._get_proxy_url()
        try:
            from core.security.network_guard import raw_httpx_client
            client_cls = raw_httpx_client()
        except Exception:
            client_cls = httpx.Client
        
        return client_cls(
            proxy=proxy_url,
            timeout=timeout,
            follow_redirects=True,
            verify=verify_ssl,
            headers=self.get_headers()
        )
        
    def get_async_client(self, timeout: int = 15, verify_ssl: bool = True) -> httpx.AsyncClient:
        """Get an async httpx client configured with proxies."""
        proxy_url = self._get_proxy_url()
        try:
            from core.security.network_guard import raw_httpx_async_client
            client_cls = raw_httpx_async_client()
        except Exception:
            client_cls = httpx.AsyncClient
        
        return client_cls(
            proxy=proxy_url,
            timeout=timeout,
            follow_redirects=True,
            verify=verify_ssl,
            headers=self.get_headers()
        )

    def rate_limit(self, domain: str, delay_s: float = 1.5):
        """Enforce rate limits per domain to avoid bans."""
        now = time.time()
        last_req = self._rate_limits.get(domain, 0)
        elapsed = now - last_req
        
        if elapsed < delay_s:
            time.sleep(delay_s - elapsed)
            
        self._rate_limits[domain] = time.time()
