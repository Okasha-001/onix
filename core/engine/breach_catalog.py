"""
ONIX — Breach Catalog (keyless HIBP breach metadata)
====================================================

Have I Been Pwned's *breach catalog* — the list of all known breaches and their
metadata — is public and **keyless** (only per-account lookups need a key). ONIX
fetches it once, caches it (in-memory + on disk, 7-day TTL), and uses it to
enrich the breach NAMES that the keyless per-account sources return
(XposedOrNot / LeakCheck / COMB) with real breach dates, record counts,
descriptions and — most importantly — *what data was exposed* (data classes).

This turns "found in 450 breaches" into a dated, itemized dossier with zero API
keys. It never stores or returns passwords (catalog metadata only).
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import time

import httpx

logger = logging.getLogger(__name__)

_CATALOG_URL = "https://haveibeenpwned.com/api/v3/breaches"
_CACHE_TTL = 7 * 24 * 3600  # 7 days
_UA = "ONIX-OSINT/2.0 (+https://github.com/onix-osint) python-httpx"
_TAG = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return _TAG.sub("", text or "").replace("&quot;", '"').strip()


class BreachCatalog:
    """Keyless HIBP breach-catalog cache + name enrichment."""

    _cache: dict | None = None
    _fetched_at: float = 0.0

    # ------------------------------------------------------------------ #
    @classmethod
    def _cache_path(cls) -> str:
        return os.path.join(tempfile.gettempdir(), "onix_hibp_breaches.json")

    @classmethod
    def _fetch(cls) -> dict:
        """Fetch + normalize the HIBP breach catalog (best-effort)."""
        try:
            resp = httpx.get(_CATALOG_URL, timeout=12, headers={"User-Agent": _UA})
            if resp.status_code != 200:
                return {}
            out: dict[str, dict] = {}
            for b in resp.json() or []:
                name = (b.get("Name") or "").lower()
                if not name:
                    continue
                date = b.get("BreachDate") or ""
                out[name] = {
                    "title": b.get("Title") or b.get("Name"),
                    "date": date,
                    "year": date[:4],
                    "pwn_count": b.get("PwnCount") or 0,
                    "data_classes": b.get("DataClasses") or [],
                    "description": _strip_html(b.get("Description") or "")[:300],
                    "verified": bool(b.get("IsVerified")),
                    "stealer": bool(b.get("IsStealerLog")),
                    "sensitive": bool(b.get("IsSensitive")),
                    "domain": b.get("Domain") or "",
                }
            return out
        except Exception as exc:
            logger.debug("breach_catalog_fetch_failed error=%s", exc)
            return {}

    @classmethod
    def _load(cls) -> dict:
        """Return the catalog from memory, disk cache, or a fresh fetch."""
        if cls._cache is not None and (time.time() - cls._fetched_at) < _CACHE_TTL:
            return cls._cache
        path = cls._cache_path()
        try:
            if os.path.exists(path) and (time.time() - os.path.getmtime(path)) < _CACHE_TTL:
                with open(path, "r", encoding="utf-8") as fh:
                    cls._cache = json.load(fh)
                cls._fetched_at = time.time()
                return cls._cache
        except Exception:
            pass
        cls._cache = cls._fetch()
        cls._fetched_at = time.time()
        if cls._cache:
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(cls._cache, fh)
            except Exception:
                pass
        return cls._cache

    # ------------------------------------------------------------------ #
    @classmethod
    def lookup(cls, name: str) -> dict:
        """Return metadata for a breach name (fuzzy on spaces/hyphens)."""
        if not name:
            return {}
        cat = cls._load() or {}
        key = name.strip().lower()
        if key in cat:
            return cat[key]
        norm = key.replace(" ", "").replace("-", "")
        for k, v in cat.items():
            if k.replace(" ", "").replace("-", "") == norm:
                return v
        return {}

    @classmethod
    def enrich(cls, names) -> list[dict]:
        """Enrich a list of breach names with catalog metadata (skips unknowns)."""
        out: list[dict] = []
        for n in names or []:
            meta = cls.lookup(n)
            if meta:
                out.append({"name": n, **meta})
        return out


def data_class_rollup(details: list[dict]) -> dict:
    """Count how many breaches exposed each data class, most-common first."""
    roll: dict[str, int] = {}
    for d in details or []:
        for dc in d.get("data_classes") or []:
            dc = str(dc).strip()
            if dc:
                roll[dc] = roll.get(dc, 0) + 1
    return dict(sorted(roll.items(), key=lambda x: x[1], reverse=True))
