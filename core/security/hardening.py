"""ONIX — Security hardening utilities."""
from __future__ import annotations
import os
import re
import stat
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Characters not allowed in search queries (prevent command injection)
_UNSAFE_SEARCH_PATTERN = re.compile(r'[;&|`$<>\\]')
# Max length for any user input passed to search engines
_MAX_QUERY_LEN = 512


def restrict_file_permissions(path: Path) -> None:
    """Set restrictive permissions on a sensitive file (owner read/write only)."""
    try:
        if os.name == "nt":
            import subprocess
            # Remove inherited permissions and grant only current user Full Control
            username = os.environ.get("USERNAME", "")
            if username:
                subprocess.run(
                    ["icacls", str(path), "/inheritance:r", "/grant:r", f"{username}:(R,W)"],
                    capture_output=True, check=False
                )
        else:
            path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except Exception as e:
        logger.debug("Could not restrict permissions on %s: %s", path, e)


def ensure_data_dir_restricted(data_dir: Path) -> None:
    """Ensure the data directory is not world-readable."""
    try:
        if os.name != "nt" and data_dir.exists():
            data_dir.chmod(stat.S_IRWXU)
    except Exception as e:
        logger.debug("Could not restrict data dir: %s", e)


def sanitize_query(query: str) -> str:
    """Remove shell-dangerous characters and trim to max length."""
    if not query:
        return ""
    sanitized = _UNSAFE_SEARCH_PATTERN.sub("", query)
    return sanitized[:_MAX_QUERY_LEN].strip()


def sanitize_filename(name: str) -> str:
    """Remove path traversal and unsafe characters from a filename."""
    name = os.path.basename(name)
    return re.sub(r'[^\w\-_. ]', '_', name)[:255]


def validate_url(url: str) -> bool:
    """Return True only if URL is http/https and doesn't contain obvious SSRF targets."""
    if not url:
        return False
    url_lower = url.lower().strip()
    if not url_lower.startswith(("http://", "https://")):
        return False
    # Block internal/loopback SSRF targets
    blocked = ("localhost", "127.", "0.0.0.0", "169.254.", "::1", "10.", "192.168.", "172.16.")
    for b in blocked:
        if b in url_lower:
            return False
    return True


class RateLimiter:
    """Simple in-memory rate limiter to prevent abuse of external requests."""

    def __init__(self, max_calls: int = 60, window_seconds: int = 60):
        self._max_calls = max_calls
        self._window = window_seconds
        self._calls: list[float] = []

    def allow(self) -> bool:
        import time
        now = time.monotonic()
        self._calls = [t for t in self._calls if now - t < self._window]
        if len(self._calls) >= self._max_calls:
            return False
        self._calls.append(now)
        return True

    def remaining(self) -> int:
        import time
        now = time.monotonic()
        recent = [t for t in self._calls if now - t < self._window]
        return max(0, self._max_calls - len(recent))


# Singleton rate limiter for outbound search requests
_search_rate_limiter = RateLimiter(max_calls=120, window_seconds=60)


def check_search_rate_limit() -> bool:
    """Return True if a search is allowed under the rate limit."""
    return _search_rate_limiter.allow()


def apply_startup_hardening(data_dir: Path) -> None:
    """Call once at application startup to lock down sensitive files."""
    ensure_data_dir_restricted(data_dir)
    for filename in (".enc_key", "api_keys.enc", ".credentials"):
        f = data_dir / filename
        if f.exists():
            restrict_file_permissions(f)
