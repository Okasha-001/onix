"""
ONIX — SSRF Guard
=================

Server-Side Request Forgery protection for any fetch of a *user-supplied* URL.

An OSINT tool follows URLs an investigator (or a scraped page) provides. Without
a guard, a crafted URL like ``http://169.254.169.254/`` (cloud metadata),
``http://localhost:6379`` (local Redis) or ``http://192.168.1.1`` could make the
tool attack the machine it runs on or the internal network. This module refuses
any URL whose host is not a public address.

Pure and testable: ``is_safe_url`` accepts an optional ``resolver`` so DNS can
be stubbed in tests; in production it resolves via the system.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

_BLOCKED_HOSTNAMES = {
    "localhost",
    "metadata.google.internal",
    "metadata",
}


def _ips_blocked(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True  # not a parseable IP -> treat as unsafe
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _default_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return [info[4][0] for info in infos]


def is_safe_url(url: str, resolver=None) -> tuple[bool, str]:
    """Return (safe, reason). Safe only for http(s) URLs whose host resolves
    exclusively to public IP addresses."""
    if not url or not isinstance(url, str):
        return False, "empty url"
    parsed = urlparse(url.strip())

    if parsed.scheme not in ("http", "https"):
        return False, f"scheme not allowed: {parsed.scheme or 'none'}"
    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        return False, "credentials in URL are not allowed"

    host = parsed.hostname
    if not host:
        return False, "no host"
    if host.lower() in _BLOCKED_HOSTNAMES:
        return False, f"blocked host: {host}"

    # Host given as a literal IP — check directly, no DNS.
    try:
        ipaddress.ip_address(host)
        if _ips_blocked(host):
            return False, f"non-public IP: {host}"
        return True, "ok"
    except ValueError:
        pass  # it's a hostname; resolve it

    resolve = resolver or _default_resolver
    try:
        ips = resolve(host)
    except Exception as exc:
        return False, f"DNS resolution failed: {exc}"
    if not ips:
        return False, "host did not resolve"
    for ip in ips:
        if _ips_blocked(ip):
            return False, f"resolves to non-public IP: {ip}"
    return True, "ok"
