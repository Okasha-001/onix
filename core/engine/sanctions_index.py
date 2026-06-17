"""
ONIX — Local Sanctions / PEP Index
==================================

Screens a name against an open sanctions / PEP dataset the operator places in
``datasets/`` — for example the free OpenSanctions "targets" export
(https://www.opensanctions.org/datasets/, CC-licensed) or any OFAC/EU/UN list
in CSV. ONIX bundles no such list; it searches whatever legal open dataset the
operator chooses to provide. Fully offline, keyless.

A row matches when the query name (normalized, token-overlap) is found in the
record's name fields. Matches are returned as high-trust results carrying the
sanction/PEP metadata (program, country, list) for due-diligence workflows.
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Candidate filenames / substrings we treat as sanctions sources.
_SANCTION_HINTS = ("sanction", "opensanctions", "ofac", "sdn", "pep", "consolidated", "watchlist")

# Column names commonly holding the entity name across these datasets.
_NAME_COLUMNS = ("name", "caption", "aliases", "alias", "full_name", "fullname", "title")
_META_COLUMNS = {
    "program": ("program", "programs", "sanction_program", "topics"),
    "country": ("country", "countries", "nationality", "citizenship"),
    "list": ("list", "source", "dataset", "datasets"),
    "type": ("schema", "type", "entity_type"),
}


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def _tokens(text: str) -> set[str]:
    return {t for t in _norm(text).replace(",", " ").split() if len(t) > 1}


class SanctionsIndex:
    """Offline name screening against operator-supplied open sanctions data."""

    def __init__(self, dataset_dir: str = "datasets"):
        self.dataset_dir = Path(dataset_dir)

    def available_sources(self) -> list[Path]:
        if not self.dataset_dir.exists():
            return []
        return [
            p for p in self.dataset_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".csv"
            and any(h in p.name.lower() for h in _SANCTION_HINTS)
        ]

    def screen(self, name: str, *, min_overlap: int = 2, max_results: int = 20) -> list[dict]:
        """Return sanctions/PEP matches for a name, or [] if none/no dataset."""
        query_tokens = _tokens(name)
        if not query_tokens:
            return []
        # A single-token name still screens, but requires an exact token hit.
        need = min(min_overlap, len(query_tokens))

        results: list[dict] = []
        for source in self.available_sources():
            try:
                results.extend(self._screen_file(source, name, query_tokens, need))
            except Exception as exc:
                logger.debug("sanctions_screen_failed file=%s error=%s", source.name, exc)
            if len(results) >= max_results:
                break
        return results[:max_results]

    # ------------------------------------------------------------------ #
    def _screen_file(self, path: Path, name: str, query_tokens: set[str], need: int) -> list[dict]:
        out: list[dict] = []
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                return out
            name_cols = [c for c in reader.fieldnames if c and c.lower() in _NAME_COLUMNS]
            if not name_cols:
                return out
            for row in reader:
                record_name = " ".join(str(row.get(c, "")) for c in name_cols)
                overlap = query_tokens & _tokens(record_name)
                if len(overlap) < need:
                    continue
                out.append(self._to_result(path, name, record_name, row, overlap))
                if len(out) >= 50:
                    break
        return out

    def _to_result(self, path: Path, query: str, record_name: str, row: dict, overlap: set[str]) -> dict:
        meta = {}
        for label, candidates in _META_COLUMNS.items():
            for c in row:
                if c and c.lower() in candidates and row[c]:
                    meta[label] = str(row[c])[:120]
                    break
        confidence = round(60 + 12 * min(3, len(overlap)), 1)
        desc = f"Possible match in {path.name}: '{record_name.strip()}'"
        if meta:
            desc += " | " + " | ".join(f"{k}: {v}" for k, v in meta.items())
        return {
            "source": f"Sanctions/PEP ({path.stem})",
            "url": "",
            "status": "found",
            "title": f"Sanctions/PEP possible match: {record_name.strip()[:80]}",
            "description": desc + ". Verify identity before acting — names are not unique.",
            "verification": "candidate_review",
            "category": "sanctions",
            "confidence": confidence,
            "is_sanctioned_candidate": True,
            "raw_data": {"matched_tokens": sorted(overlap), "record_name": record_name.strip(), **meta},
        }
