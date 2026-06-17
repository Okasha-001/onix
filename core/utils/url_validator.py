from urllib.parse import urlparse

def is_valid_url(url: str) -> bool:
    """Validate URL before opening or displaying as link."""
    if not url or not isinstance(url, str):
        return False
    try:
        result = urlparse(url.strip())
        return (
            result.scheme in ('http', 'https') and
            bool(result.netloc) and
            len(result.netloc) > 3 and
            '.' in result.netloc
        )
    except Exception:
        return False

def safe_open_url(url: str) -> tuple[bool, str]:
    """
    Returns (can_open: bool, reason: str).
    Only open URL if valid. Never open file://, javascript:, or data: URLs.
    """
    if not is_valid_url(url):
        return False, f"Invalid URL: {url[:100]}"
    try:
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl(url))
        return True, "opened"
    except ImportError:
        import webbrowser
        webbrowser.open(url)
        return True, "opened fallback"
