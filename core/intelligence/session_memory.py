"""
ONIX — Session Memory ("ذاكرة السيشن")
======================================

A professional, living memory of the CURRENT investigation session: every
search result that flows through the app is folded in, and the memory keeps a
filterable, typed inventory of everything the session has learned —

  * **identifiers** — emails, usernames/handles, domains, IPs, phones, URLs,
    crypto addresses (extracted by the same engine as the entity graph);
  * **names** — display names / person names seen in profiles;
  * **places** — location strings (profile locations, mentioned cities,
    landmarks) **with real coordinates**: explicit lat/lon when a source
    carried them, else geocoded via Nominatim (keyless, cached on disk,
    politely rate-limited) so the Map can plot them precisely;
  * provenance — which sources said it and how many times (count = weight).

The memory autosaves to ``~/.onix/session_memory.json`` (crash-safe) and is
the data backbone of the rebuilt Map page; the topbar deep search indexes it
too. Pure except the optional geocoding step, which is injectable for tests.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_COORD = re.compile(r"(?<![\d.])(-?\d{1,2}\.\d{3,})[,\s]+(-?\d{1,3}\.\d{3,})(?![\d.])")
_NAME_KEYS = ("display_name", "name", "full_name", "real_name", "author_name")
_PLACE_KEYS = ("location", "city", "region", "country", "address", "place",
               "geo", "hometown")

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_GEOCODE_CACHE = Path.home() / ".onix" / "geocode_cache.json"
_AUTOSAVE = Path.home() / ".onix" / "session_memory.json"

KIND_LABELS = {
    "email": "Emails", "handle": "Usernames", "domain": "Domains",
    "ip": "IP addresses", "phone": "Phones", "url": "URLs",
    "crypto": "Crypto wallets", "name": "Names", "place": "Places",
}


class SessionMemory:
    """Accumulating, typed memory of one investigation session."""

    _instance: "SessionMemory | None" = None
    _lock = threading.Lock()

    def __init__(self):
        self.started_at = datetime.now().isoformat(timespec="seconds")
        self.entities: dict[tuple, dict] = {}   # (kind, value) -> record
        self.places: dict[str, dict] = {}       # normalized place -> record
        self.targets: list[str] = []
        self._geocode_cache = self._load_geocode_cache()

    # ── singleton access (the app shares one session memory) ────────────
    @classmethod
    def instance(cls) -> "SessionMemory":
        with cls._lock:
            if cls._instance is None:
                cls._instance = SessionMemory()
            return cls._instance

    @classmethod
    def reset(cls) -> "SessionMemory":
        with cls._lock:
            cls._instance = SessionMemory()
            return cls._instance

    # ── ingestion ────────────────────────────────────────────────────────
    def ingest(self, results: list, target: str = "") -> dict:
        """Fold one batch of search results into the memory. Returns counts."""
        if target and target not in self.targets:
            self.targets.append(target)
        added = {"identifiers": 0, "names": 0, "places": 0}
        for r in results or []:
            if not isinstance(r, dict) or r.get("status") != "found":
                continue
            if r.get("category") in ("auto_summary", "execution_summary"):
                continue
            source = str(r.get("source") or "?")
            added["identifiers"] += self._ingest_identifiers(r, source)
            added["names"] += self._ingest_names(r, source)
            added["places"] += self._ingest_places(r, source)
        self._autosave()
        return added

    def _touch(self, kind: str, value: str, source: str, context: str = "") -> bool:
        value = str(value).strip()
        if not value:
            return False
        key = (kind, value.lower())
        rec = self.entities.get(key)
        new = rec is None
        if new:
            rec = self.entities[key] = {
                "kind": kind, "value": value, "sources": [], "count": 0,
                "first_seen": datetime.now().strftime("%H:%M:%S"),
                "context": context[:140],
            }
        rec["count"] += 1
        if source not in rec["sources"]:
            rec["sources"].append(source)
        return new

    def _ingest_identifiers(self, r: dict, source: str) -> int:
        try:
            from core.intelligence.entity_graph import _entities_in_result
            ents = _entities_in_result(r)
        except Exception:
            ents = set()
        title = str(r.get("title") or "")[:120]
        return sum(1 for kind, value in ents
                   if self._touch(kind, value, source, title))

    def _ingest_names(self, r: dict, source: str) -> int:
        added = 0
        raw = r.get("raw_data") or {}
        if isinstance(raw, dict):
            for k in _NAME_KEYS:
                v = raw.get(k)
                if isinstance(v, str) and 2 < len(v.strip()) < 60 \
                        and not v.strip().startswith("http"):
                    if self._touch("name", v.strip(), source,
                                   str(r.get("title") or "")[:120]):
                        added += 1
        return added

    def _ingest_places(self, r: dict, source: str) -> int:
        added = 0
        raw = r.get("raw_data") or {}
        texts: list[str] = []
        if isinstance(raw, dict):
            # explicit coordinates carried by the source (most precise)
            lat, lon = raw.get("lat"), raw.get("lon") or raw.get("lng")
            label = (raw.get("location") or raw.get("city")
                     or str(r.get("title") or ""))[:80]
            try:
                if lat is not None and lon is not None:
                    if self._add_place(str(label or f"{lat},{lon}"),
                                       float(lat), float(lon), source,
                                       precise=True):
                        added += 1
            except (TypeError, ValueError):
                pass
            for k in _PLACE_KEYS:
                v = raw.get(k)
                if isinstance(v, str) and 1 < len(v.strip()) < 80:
                    texts.append(v.strip())
        blob = " ".join(str(r.get(k) or "") for k in ("title", "description"))
        for m in _COORD.finditer(blob):
            try:
                la, lo = float(m.group(1)), float(m.group(2))
                if abs(la) <= 90 and abs(lo) <= 180:
                    if self._add_place(f"{la},{lo}", la, lo, source, precise=True):
                        added += 1
            except ValueError:
                continue
        for t in texts:
            if self._add_place(t, None, None, source):
                added += 1
        return added

    def _add_place(self, name: str, lat, lon, source: str,
                   precise: bool = False) -> bool:
        key = name.strip().lower()
        if not key:
            return False
        rec = self.places.get(key)
        new = rec is None
        if new:
            rec = self.places[key] = {
                "name": name.strip(), "lat": None, "lon": None,
                "sources": [], "count": 0, "precise": False,
                "first_seen": datetime.now().strftime("%H:%M:%S"),
                "category": "",        # the Map lets the analyst categorize
            }
        rec["count"] += 1
        if source not in rec["sources"]:
            rec["sources"].append(source)
        if lat is not None and lon is not None and (new or not rec["precise"]):
            rec["lat"], rec["lon"], rec["precise"] = lat, lon, precise
        return new

    def add_manual_place(self, name: str, lat=None, lon=None,
                         category: str = "") -> dict:
        """The analyst types a place by hand (Map page manual entry)."""
        self._add_place(name, lat, lon, "manual", precise=lat is not None)
        rec = self.places[name.strip().lower()]
        if category:
            rec["category"] = category
        self._autosave()
        return rec

    # ── geocoding (network; injectable; cached; polite) ─────────────────
    def geocode_pending(self, limit: int = 10, fetch_fn=None) -> int:
        """Resolve coordinates for places that don't have them yet.
        Returns how many got coordinates. Keyless Nominatim, disk-cached,
        1 req/s politeness."""
        fetch = fetch_fn or self._nominatim
        done = 0
        for rec in list(self.places.values()):
            if done >= limit:
                break
            if rec["lat"] is not None or rec["name"].replace(".", "").isdigit():
                continue
            q = rec["name"]
            cached = self._geocode_cache.get(q.lower())
            if cached is None:
                try:
                    cached = fetch(q) or {}
                except Exception as exc:
                    logger.debug("geocode_failed q=%s err=%s", q, exc)
                    cached = {}
                self._geocode_cache[q.lower()] = cached
                self._save_geocode_cache()
                if fetch_fn is None:
                    time.sleep(1.0)        # Nominatim politeness
            if cached.get("lat") is not None:
                rec["lat"] = float(cached["lat"])
                rec["lon"] = float(cached["lon"])
                rec["precise"] = False
                rec["display"] = cached.get("display", "")
                done += 1
        if done:
            self._autosave()
        return done

    @staticmethod
    def _nominatim(query: str) -> dict:
        import httpx
        r = httpx.get(NOMINATIM_URL,
                      params={"q": query, "format": "json", "limit": 1},
                      headers={"User-Agent": "ONIX-OSINT/2.0 (research tool)"},
                      timeout=12)
        if r.status_code != 200:
            return {}
        hits = r.json() or []
        if not hits:
            return {}
        h = hits[0]
        return {"lat": float(h["lat"]), "lon": float(h["lon"]),
                "display": h.get("display_name", "")}

    # ── queries ──────────────────────────────────────────────────────────
    def snapshot(self, kind: str = "", query: str = "") -> list[dict]:
        """Filterable inventory: by kind and/or substring."""
        out = []
        q = (query or "").lower()
        for rec in self.entities.values():
            if kind and rec["kind"] != kind:
                continue
            if q and q not in rec["value"].lower():
                continue
            out.append(dict(rec))
        if not kind or kind == "place":
            for rec in self.places.values():
                if q and q not in rec["name"].lower():
                    continue
                row = dict(rec)
                row["kind"] = "place"
                row["value"] = rec["name"]
                out.append(row)
        out.sort(key=lambda r: (-r["count"], r["value"]))
        return out

    def map_points(self) -> list[dict]:
        """Places that have coordinates → ready for the Map."""
        return [dict(rec) for rec in self.places.values()
                if rec["lat"] is not None]

    def stats(self) -> dict:
        by_kind: dict[str, int] = {}
        for rec in self.entities.values():
            by_kind[rec["kind"]] = by_kind.get(rec["kind"], 0) + 1
        by_kind["place"] = len(self.places)
        located = sum(1 for p in self.places.values() if p["lat"] is not None)
        return {"total": len(self.entities) + len(self.places),
                "by_kind": by_kind, "places_located": located,
                "targets": list(self.targets), "started_at": self.started_at}

    # ── persistence ──────────────────────────────────────────────────────
    def _autosave(self):
        try:
            _AUTOSAVE.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "started_at": self.started_at, "targets": self.targets,
                "entities": [v for v in self.entities.values()],
                "places": list(self.places.values()),
            }
            _AUTOSAVE.write_text(json.dumps(data, ensure_ascii=False, default=str),
                                 encoding="utf-8")
        except Exception:
            pass

    @classmethod
    def load_last(cls) -> "SessionMemory":
        """Recover the previous session's memory (crash recovery / continuity)."""
        mem = cls.instance()
        try:
            data = json.loads(_AUTOSAVE.read_text(encoding="utf-8"))
            mem.started_at = data.get("started_at", mem.started_at)
            mem.targets = list(data.get("targets") or [])
            for e in data.get("entities") or []:
                mem.entities[(e["kind"], e["value"].lower())] = e
            for p in data.get("places") or []:
                mem.places[p["name"].strip().lower()] = p
        except Exception:
            pass
        return mem

    def _load_geocode_cache(self) -> dict:
        try:
            return json.loads(_GEOCODE_CACHE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_geocode_cache(self):
        try:
            _GEOCODE_CACHE.parent.mkdir(parents=True, exist_ok=True)
            _GEOCODE_CACHE.write_text(
                json.dumps(self._geocode_cache, ensure_ascii=False),
                encoding="utf-8")
        except Exception:
            pass
