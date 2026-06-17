"""
ONIX — verifiable report registry.

Every generated report is stamped with a unique verification code (e.g.
``ONX-7F3K-9Q2M``) and stored alongside a SHA-256 of its exact bytes. Entering
that code in the Reports page looks the document back up and re-displays it,
and confirms the stored file has not been altered (integrity check).

Storage (local, free, no server):
  data/reports/registry.json     -> {code: metadata}
  data/reports/<code>.html       -> the rendered report
"""
from __future__ import annotations

import hashlib
import json
import logging
import secrets
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

REPORTS_DIR = Path("data") / "reports"
REGISTRY_FILE = REPORTS_DIR / "registry.json"

# Crockford base32 alphabet (no I, L, O, U — unambiguous when typed by hand).
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _random_block(n: int = 4) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(n))


def generate_code() -> str:
    """Return a fresh, unused verification code: ONX-XXXX-XXXX."""
    existing = _read()
    for _ in range(100):
        code = f"ONX-{_random_block()}-{_random_block()}"
        if code not in existing:
            return code
    # Extremely unlikely; widen with a third block.
    return f"ONX-{_random_block()}-{_random_block()}-{_random_block()}"


def _read() -> dict:
    if REGISTRY_FILE.exists():
        try:
            return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("report_registry_read_failed error=%s", e)
    return {}


def _write(data: dict) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def register_report(code: str, html: str, meta: dict | None = None) -> dict:
    """Persist a report under ``code`` and record its hash + metadata."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    html_path = REPORTS_DIR / f"{code}.html"
    html_path.write_text(html, encoding="utf-8")

    entry = {
        "code": code,
        "title": (meta or {}).get("title", "ONIX Intelligence Report"),
        "target": (meta or {}).get("target", ""),
        "analyst": (meta or {}).get("analyst", ""),
        "classification": (meta or {}).get("classification", "UNCLASSIFIED"),
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "sha256": sha256_text(html),
        "path": str(html_path),
    }
    data = _read()
    data[code] = entry
    _write(data)
    logger.info("report_registered code=%s sha256=%s", code, entry["sha256"][:12])
    return entry


def list_reports() -> list[dict]:
    return sorted(_read().values(), key=lambda e: e.get("created", ""), reverse=True)


def verify_code(code: str) -> dict:
    """Look a report up by code and verify the stored file is intact.

    Returns: {found, integrity_ok, meta, html}.
    """
    code = (code or "").strip().upper()
    entry = _read().get(code)
    if not entry:
        return {"found": False, "integrity_ok": False, "meta": None, "html": ""}

    html = ""
    integrity_ok = False
    path = Path(entry.get("path", ""))
    if path.exists():
        html = path.read_text(encoding="utf-8")
        integrity_ok = sha256_text(html) == entry.get("sha256")
    return {"found": True, "integrity_ok": integrity_ok, "meta": entry, "html": html}
