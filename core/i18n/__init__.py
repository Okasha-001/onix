"""Bilingual helper for ONIX desktop UI."""
from __future__ import annotations

import json
from pathlib import Path

from core.i18n.strings import STRINGS

_SETTINGS = Path(__file__).resolve().parents[2] / "data" / "settings.json"
_lang = "en"


def _load_language() -> str:
    try:
        data = json.loads(_SETTINGS.read_text(encoding="utf-8"))
        lang = str(data.get("language", "English")).lower()
        return "ar" if lang.startswith("ar") else "en"
    except Exception:
        return "en"


def set_language(code: str) -> None:
    global _lang
    _lang = "ar" if str(code).lower().startswith("ar") else "en"


def get_language() -> str:
    return _lang or _load_language()


def tr(key: str, **fmt) -> str:
    entry = STRINGS.get(key, {})
    text = entry.get(get_language()) or entry.get("en") or key
    if fmt:
        try:
            return text.format(**fmt)
        except Exception:
            return text
    return text


# Initialize from persisted settings on import
set_language(_load_language())
