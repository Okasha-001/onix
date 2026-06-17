"""
ONIX — Application Settings & Configuration
"""
import os
import sys
from pathlib import Path

from core.security.network_guard import install_network_guard

# Strict HTTP blocking is opt-in (ONIX_STRICT_NETWORK=1).
install_network_guard()

# ─── Application Info ───────────────────────────────────────────
APP_NAME = "ONIX"
APP_VERSION = "2.0.0"
APP_SUBTITLE = "OSINT Command Center"
APP_DESCRIPTION = "Open Source Intelligence Command Center"

# ─── Paths ──────────────────────────────────────────────────────
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
    APP_DIR = Path(os.path.dirname(sys.executable))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent.parent
    APP_DIR = BASE_DIR

DATA_DIR = APP_DIR / "data"
REPORTS_DIR = APP_DIR / "reports"
ASSETS_DIR = BASE_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
FONTS_DIR = ASSETS_DIR / "fonts"
PLUGINS_DIR = APP_DIR / "plugins"
CACHE_DIR = DATA_DIR / "cache"
DB_PATH = DATA_DIR / "onix.db"
LOG_PATH = DATA_DIR / "onix.log"
SETTINGS_FILE = DATA_DIR / "settings.json"
API_KEYS_FILE = Path.home() / ".onix" / "api_keys.json"

# Create directories
for d in [DATA_DIR, REPORTS_DIR, CACHE_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ─── Search Configuration ──────────────────────────────────────
MAX_CONCURRENT_REQUESTS = 20
REQUEST_TIMEOUT = 10  # seconds
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_2) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

# Wikimedia (Wikipedia / Wikidata) enforces a User-Agent policy: a blank or
# generic/browser UA is answered with HTTP 403 ("respect our robot policy").
# Identify the tool + a contact so the keyless Wikimedia APIs keep answering.
# https://meta.wikimedia.org/wiki/User-Agent_policy
WIKIMEDIA_USER_AGENT = (
    "ONIX-OSINT/2.0 (open-source intelligence desktop tool; "
    "+https://github.com/onix-osint) python-httpx"
)

# PLATFORMS comes from username_checker but is resolved lazily (PEP 562):
# importing it eagerly dragged the entire engine + stem + cryptography into
# every `import settings`, which stalled first launch behind AV scanning.
def __getattr__(name):
    if name in ("PLATFORMS", "VERIFIED_PLATFORMS"):
        from core.engine.username_checker import VERIFIED_PLATFORMS
        return VERIFIED_PLATFORMS
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

# ─── AI Configuration ──────────────────────────────────────────
SPACY_MODEL = "en_core_web_sm"
CONTENT_CATEGORIES = [
    "Technology", "Finance", "Politics", "Science",
    "Health", "Education", "Entertainment", "Sports",
    "Social", "Security", "Legal", "Travel",
    "Food", "Art", "Music", "Gaming",
]

# ─── Database ──────────────────────────────────────────────────
DB_URL = f"sqlite:///{DB_PATH}"

# ─── Security ──────────────────────────────────────────────────
SESSION_TIMEOUT_MINUTES = 30
MIN_PASSWORD_LENGTH = 8
ENCRYPTION_KEY_FILE = DATA_DIR / ".key"

# Optional API keys: ~/.onix/api_keys.json, UI settings, or ONIX_*_KEY env vars.
