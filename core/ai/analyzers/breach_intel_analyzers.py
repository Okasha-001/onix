"""Breach metadata intelligence (local, offline).

Answers "what is breach X / which breaches hit domain Y / breaches in year Z"
from the bundled HaveIBeenPwned breach metadata (names, domains, dates, counts,
exposed data classes) — public breach *metadata*, never the breached data.
Prefers a freshly-downloaded HIBP breaches JSON if present, else the bundled CSV.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text

_DATASET_DIR = Path("datasets")
_JSON = _DATASET_DIR / "HIBP_Breaches.json"
_CSV = _DATASET_DIR / "HIBP_Real_Breaches.csv"


def _load() -> list[dict]:
    """Normalize either source into a common record shape."""
    if _JSON.exists():
        try:
            data = json.loads(_JSON.read_text(encoding="utf-8", errors="ignore"))
            out = []
            for b in data if isinstance(data, list) else []:
                out.append({
                    "name": b.get("Name") or b.get("Title", ""),
                    "domain": b.get("Domain", ""),
                    "date": b.get("BreachDate", ""),
                    "count": b.get("PwnCount", 0),
                    "data_classes": ", ".join(b.get("DataClasses", []) or []),
                })
            if out:
                return out
        except Exception:
            pass
    if _CSV.exists():
        try:
            with _CSV.open("r", encoding="utf-8", errors="ignore", newline="") as f:
                return [{
                    "name": r.get("breach_name", ""), "domain": r.get("domain", ""),
                    "date": r.get("breach_date", ""), "count": r.get("pwn_count", 0),
                    "data_classes": r.get("data_classes", ""),
                } for r in csv.DictReader(f)]
        except Exception:
            pass
    return []


class BreachMetadataAnalyzer(BaseAnalyzer):
    id = "breach_metadata"
    task = "breach"
    name_en = "Breach Metadata Lookup"
    name_ar = "بيانات التسريبات"
    category = "breach"

    _cache: list[dict] | None = None

    def analyze(self, payload) -> dict:
        q = _text(payload).strip().lower()
        if not q:
            return self._result("No query", "Provide a breach name, domain or year.",
                                status="unknown")
        if BreachMetadataAnalyzer._cache is None:
            BreachMetadataAnalyzer._cache = _load()
        records = BreachMetadataAnalyzer._cache
        if not records:
            return self._result("No breach metadata available",
                                "Download HIBP breaches or keep the bundled CSV.",
                                status="unknown")
        is_year = q.isdigit() and len(q) == 4
        matches = []
        for r in records:
            name, dom, date = r["name"].lower(), r["domain"].lower(), str(r["date"])
            if (is_year and date.startswith(q)) or (not is_year and (q in name or q in dom)):
                matches.append(r)
        matches = matches[:25]
        if not matches:
            return self._result(f"No breach matched '{q}'", "", {"matches": []},
                                status="not_found")
        top = matches[0]
        return self._result(
            f"{len(matches)} breach(es) matched '{q}'",
            f"e.g. {top['name']} ({top['domain']}, {top['date']}) — "
            f"{top['count']} accounts | {top['data_classes'][:80]}",
            {"matches": matches, "total_indexed": len(records)},
        )


ANALYZERS = [
    BreachMetadataAnalyzer,
]
