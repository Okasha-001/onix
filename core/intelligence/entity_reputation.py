"""
ONIX — Entity Reputation Engine
===============================

A local, persistent memory of every entity ONIX has seen across all searches.
For each entity (an email, username, domain, phone, name...) it tracks:

  * first_seen / last_seen
  * source_count   — how many distinct sources have asserted it
  * sightings      — total times observed
  * verification_count / contradiction_count
  * trust_score    — derived 0..1

This gives later searches institutional memory: an entity corroborated by many
distinct sources over time is more trustworthy than one seen once. It is fully
offline — no network, no API — and persists to a small JSON store.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(value: str) -> str:
    return (value or "").strip().lower()


class EntityReputation:
    """Persistent per-entity reputation derived from observations."""

    def __init__(self, store_dir: str = "data/reputation"):
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.store_path = self.store_dir / "entities.json"
        self._lock = threading.RLock()
        self._data = self._load()

    def _load(self) -> dict:
        if self.store_path.exists():
            try:
                return json.loads(self.store_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save(self) -> None:
        tmp = self.store_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.store_path)

    @staticmethod
    def _key(entity_type: str, value: str) -> str:
        return f"{(entity_type or 'value').lower()}:{_norm(value)}"

    # ------------------------------------------------------------------ #
    def observe(
        self,
        value: str,
        entity_type: str = "value",
        source: str = "Unknown",
        *,
        verified: bool = False,
        contradicted: bool = False,
        persist: bool = True,
    ) -> dict:
        """Record one observation of an entity and return its updated record."""
        norm = _norm(value)
        if not norm:
            return {}
        key = self._key(entity_type, value)
        with self._lock:
            rec = self._data.get(key)
            if rec is None:
                rec = {
                    "value": value,
                    "type": entity_type,
                    "first_seen": _now(),
                    "last_seen": _now(),
                    "sightings": 0,
                    "sources": [],
                    "verification_count": 0,
                    "contradiction_count": 0,
                }
                self._data[key] = rec
            rec["last_seen"] = _now()
            rec["sightings"] += 1
            if source and source not in rec["sources"]:
                rec["sources"].append(source)
            if verified:
                rec["verification_count"] += 1
            if contradicted:
                rec["contradiction_count"] += 1
            rec["source_count"] = len(rec["sources"])
            rec["trust_score"] = self._trust(rec)
            if persist:
                self._save()
            return dict(rec)

    def get(self, value: str, entity_type: str = "value") -> dict | None:
        with self._lock:
            rec = self._data.get(self._key(entity_type, value))
            return dict(rec) if rec else None

    @staticmethod
    def _trust(rec: dict) -> float:
        """Trust grows with distinct sources & verifications, falls with
        contradictions. Bounded 0..1."""
        sources = len(rec.get("sources", []))
        verifications = rec.get("verification_count", 0)
        contradictions = rec.get("contradiction_count", 0)
        score = 0.3
        score += min(0.4, 0.13 * sources)        # corroboration by distinct sources
        score += min(0.3, 0.15 * verifications)  # independent verification
        score -= 0.25 * contradictions           # contradictions hurt
        return round(max(0.0, min(1.0, score)), 3)

    def annotate(self, result: dict, value: str, entity_type: str = "value") -> dict:
        """Attach the current reputation of an entity onto a result dict."""
        rec = self.get(value, entity_type)
        if rec:
            result["reputation"] = {
                "trust_score": rec.get("trust_score"),
                "source_count": rec.get("source_count"),
                "sightings": rec.get("sightings"),
                "first_seen": rec.get("first_seen"),
                "last_seen": rec.get("last_seen"),
            }
        return result

    def flush(self) -> None:
        """Persist accumulated observations once (e.g. at end of a search)."""
        with self._lock:
            self._save()

    def stats(self) -> dict:
        with self._lock:
            return {"entities": len(self._data)}
