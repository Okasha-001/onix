"""
ONIX — Continuous Monitoring & Change Alerts
============================================

Turns ONIX from a one-shot lookup into *continuous* intelligence: put a target
under watch, and on each re-check ONIX compares the new findings against the last
snapshot and raises alerts on what **changed** — a new account, a new email /
phone / crypto address, a new breach, a new connection.

Two pure pieces (fully tested, no I/O):
  * ``make_snapshot(results)`` — a stable fingerprint of a target's findings
    (per-source signatures + typed identifiers + breaches + counts).
  * ``diff_snapshots(old, new)`` — the alert list between two snapshots.

A thin ``MonitoringStore`` persists snapshot history as JSON, and
``run_check`` ties search → snapshot → diff → persist together (search is
injectable, so it is testable with no network).
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import re
from pathlib import Path

from core.intelligence.entity_graph import build_entity_graph

logger = logging.getLogger(__name__)

_WS = re.compile(r"\s+")
_SUMMARY_CATS = {"auto_summary", "execution_summary"}
_HIGH_VALUE_IDS = {"email", "phone", "crypto"}


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _sig(result: dict) -> str:
    src = str(result.get("source", "?"))
    key = str(result.get("url") or result.get("title") or result.get("value") or "")
    return f"{src}|{_WS.sub(' ', key.strip().lower())[:120]}"


def _identifiers(graph: dict) -> dict:
    out: dict[str, list] = {}
    for n in graph.get("nodes", []):
        nid = n.get("id", "")
        if ":" in nid and not n.get("is_query"):
            t, v = nid.split(":", 1)
            out.setdefault(t, [])
            if v not in out[t]:
                out[t].append(v)
    return {k: sorted(v) for k, v in out.items()}


def make_snapshot(results, *, target: str, search_type: str, when: str | None = None) -> dict:
    """A stable, comparable fingerprint of a target's current findings."""
    found = [r for r in (results or [])
             if isinstance(r, dict) and r.get("status") == "found"
             and r.get("category") not in _SUMMARY_CATS]
    graph = build_entity_graph(target, search_type, found)
    breaches = sorted({str(r.get("title", ""))[:100] for r in found
                       if r.get("breach_found") or "breach" in str(r.get("category", "")).lower()})
    return {
        "target": target,
        "search_type": search_type,
        "when": when or _now_iso(),
        "signatures": sorted({_sig(r) for r in found}),
        "identifiers": _identifiers(graph),
        "breaches": breaches,
        "counts": {"found": len(found),
                   "sources": len({str(r.get("source", "?")) for r in found})},
    }


def diff_snapshots(old: dict | None, new: dict) -> dict:
    """Alerts describing what changed from ``old`` to ``new``."""
    old = old or {}
    old_sigs = set(old.get("signatures", []))
    new_sigs = set(new.get("signatures", []))
    old_ids = old.get("identifiers", {}) or {}
    new_ids = new.get("identifiers", {}) or {}
    old_breaches = set(old.get("breaches", []))
    new_breaches = set(new.get("breaches", []))

    alerts: list[dict] = []

    for b in sorted(new_breaches - old_breaches):
        alerts.append({"kind": "new_breach", "severity": "critical", "detail": b})

    for t, vals in new_ids.items():
        for v in sorted(set(vals) - set(old_ids.get(t, []))):
            alerts.append({"kind": f"new_{t}",
                           "severity": "high" if t in _HIGH_VALUE_IDS else "medium",
                           "detail": v})

    added_sigs = new_sigs - old_sigs
    for s in sorted(added_sigs):
        src = s.split("|", 1)[0]
        alerts.append({"kind": "new_finding", "severity": "low", "source": src, "detail": s})

    removed = old_sigs - new_sigs
    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    alerts.sort(key=lambda a: sev_rank.get(a.get("severity", "low"), 9))

    return {
        "target": new.get("target"),
        "from": old.get("when"),
        "to": new.get("when"),
        "is_baseline": not old,
        "alerts": alerts,
        "summary": {
            "new_findings": len(added_sigs),
            "removed_findings": len(removed),
            "new_breaches": len(new_breaches - old_breaches),
            "new_identifiers": sum(len(set(v) - set(old_ids.get(t, [])))
                                   for t, v in new_ids.items()),
        },
    }


class MonitoringStore:
    """Persists per-target snapshot history as JSON (one file per target/type)."""

    def __init__(self, base_dir: str | Path | None = None):
        self.base = Path(base_dir) if base_dir else (Path.home() / ".onix" / "monitoring")
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, target: str, search_type: str) -> Path:
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{search_type}_{target}")[:120]
        return self.base / f"{slug}.json"

    def history(self, target: str, search_type: str) -> list[dict]:
        p = self._path(target, search_type)
        if not p.exists():
            return []
        try:
            return json.loads(p.read_text(encoding="utf-8")) or []
        except Exception:
            return []

    def latest(self, target: str, search_type: str) -> dict | None:
        hist = self.history(target, search_type)
        return hist[-1] if hist else None

    def append(self, snapshot: dict) -> None:
        p = self._path(snapshot["target"], snapshot["search_type"])
        hist = self.history(snapshot["target"], snapshot["search_type"])
        hist.append(snapshot)
        p.write_text(json.dumps(hist[-50:], ensure_ascii=False, indent=2), encoding="utf-8")

    def watched(self) -> list[dict]:
        out = []
        for f in sorted(self.base.glob("*.json")):
            try:
                hist = json.loads(f.read_text(encoding="utf-8")) or []
            except Exception:
                continue
            if hist:
                last = hist[-1]
                out.append({"target": last.get("target"), "search_type": last.get("search_type"),
                            "snapshots": len(hist), "last_check": last.get("when")})
        return out


def _default_search_fn(search_type: str, query: str) -> list:
    from core.engine.search_orchestrator import SearchOrchestrator
    return list(SearchOrchestrator().run(search_type, query, max_depth=0).get("results", []))


def run_check(target: str, search_type: str, *, store: MonitoringStore | None = None,
              search_fn=None) -> dict:
    """Search the target, snapshot it, diff against the last snapshot, persist, return alerts."""
    store = store or MonitoringStore()
    search_fn = search_fn or _default_search_fn
    results = list(search_fn(search_type, target) or [])
    snap = make_snapshot(results, target=target, search_type=search_type)
    prev = store.latest(target, search_type)
    diff = diff_snapshots(prev, snap)
    store.append(snap)
    return diff
