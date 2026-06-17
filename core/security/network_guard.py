import random
import time
import urllib.request
from urllib.parse import urlparse

import httpx


_RAW_HTTPX_CLIENT = httpx.Client
_RAW_HTTPX_ASYNC_CLIENT = httpx.AsyncClient
_RAW_URLOPEN = urllib.request.urlopen
_INSTALLED = False


def raw_httpx_client():
    return _RAW_HTTPX_CLIENT


def raw_httpx_async_client():
    return _RAW_HTTPX_ASYNC_CLIENT


def _preflight(url):
    parsed = urlparse(str(url))
    if parsed.scheme in {"http", "https"} and parsed.hostname:
        from core.security.dns_leak_resolver import DNSLeakResolver
        DNSLeakResolver().resolve(parsed.hostname)
        time.sleep(random.uniform(0.15, 0.75))


class GuardedClient(_RAW_HTTPX_CLIENT):
    def request(self, method, url, *args, **kwargs):
        raise RuntimeError("Direct HTTP sockets are disabled. Use ProxyManager or OpSecGuard.guarded_client.")


class GuardedAsyncClient(_RAW_HTTPX_ASYNC_CLIENT):
    async def request(self, method, url, *args, **kwargs):
        raise RuntimeError("Direct HTTP sockets are disabled. Use ProxyManager or OpSecGuard.guarded_async_client.")


def guarded_urlopen(url, *args, **kwargs):
    raise RuntimeError("Direct urllib HTTP sockets are disabled. Use ProxyManager or OpSecGuard.")


def install_network_guard(force: bool = False) -> bool:
    """
    Optionally block direct httpx/urllib usage so callers route via ProxyManager.

    Enabled only when ONIX_STRICT_NETWORK=1 or force=True.
    """
    import os

    global _INSTALLED
    if _INSTALLED:
        return True

    strict = force or os.environ.get("ONIX_STRICT_NETWORK", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if not strict:
        return False

    httpx.Client = GuardedClient
    httpx.AsyncClient = GuardedAsyncClient
    urllib.request.urlopen = guarded_urlopen
    _INSTALLED = True
    return True


def create_http_client(**kwargs):
    """Create an httpx client that bypasses the strict network guard."""
    return raw_httpx_client()(**kwargs)
