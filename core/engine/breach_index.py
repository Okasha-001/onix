"""
ONIX — Local Breach Index (privacy-preserving)
==============================================

The safe, legal way to answer "has this identifier appeared in a breach?"
without ever storing the breach data itself.

When an investigator imports a list of identifiers they are authorized to
process, ONIX stores **only the SHA-256 hashes** of those identifiers together
with the breach label — never the emails, passwords, names, or any other
personal data. A lookup hashes the query and checks membership. The stored
artifact is therefore useless as a data dump: it cannot be reversed into the
original people's information, exactly like the model HaveIBeenPwned uses.

This deliberately does NOT download or bundle raw breach dumps. ONIX ships no
breach data; it only indexes what the operator already holds, in hashed form.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


def _normalize(identifier: str) -> str:
    return (identifier or "").strip().lower()


def hash_identifier(identifier: str) -> str:
    """SHA-256 of the normalized identifier — the only thing we persist."""
    return hashlib.sha256(_normalize(identifier).encode("utf-8")).hexdigest()


class LocalBreachIndex:
    """A hash-only index of which breaches an identifier appears in."""

    def __init__(self, index_dir: str = "data/breach_index"):
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "index.json"
        self._lock = threading.RLock()
        self._data = self._load()

    # ------------------------------------------------------------------ #
    # Loading / saving
    # ------------------------------------------------------------------ #
    def _load(self) -> dict:
        if self.index_path.exists():
            try:
                return json.loads(self.index_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"algo": "sha256", "entries": {}, "breaches": {}}

    def _save(self) -> None:
        tmp = self.index_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.index_path)

    # ------------------------------------------------------------------ #
    # Building the index (hashes only)
    # ------------------------------------------------------------------ #
    def add_breach(self, breach_name: str, identifiers: Iterable[str]) -> int:
        """Hash each identifier and record it under ``breach_name``.

        Returns the number of new (identifier, breach) associations added.
        The plaintext identifiers are never stored.
        """
        breach_name = (breach_name or "Unnamed").strip()
        added = 0
        with self._lock:
            entries = self._data["entries"]
            for ident in identifiers:
                norm = _normalize(ident)
                if not norm:
                    continue
                h = hashlib.sha256(norm.encode("utf-8")).hexdigest()
                bucket = entries.setdefault(h, [])
                if breach_name not in bucket:
                    bucket.append(breach_name)
                    added += 1
            meta = self._data["breaches"].setdefault(
                breach_name, {"added_at": datetime.now(timezone.utc).isoformat(), "count": 0}
            )
            meta["count"] = meta.get("count", 0) + added
            self._save()
        return added

    def import_file(self, path: str, breach_name: str | None = None, column: int | None = None) -> int:
        """Import identifiers from a text/CSV file. Only hashes are kept.

        One identifier per line, or a specific 0-based CSV ``column``. The file
        itself is read and discarded; nothing from it is persisted in plaintext.
        """
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(path)
        label = breach_name or p.stem

        def _identifiers() -> Iterable[str]:
            with p.open("r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    if column is not None:
                        cells = line.split(",")
                        if column < len(cells):
                            yield cells[column].strip()
                    else:
                        yield line

        return self.add_breach(label, _identifiers())

    def import_directory(self, dir_path: str, column: int | None = None) -> dict:
        """Bulk-import every supported file in a folder. Each file becomes a
        breach named after the file. Only hashes are stored."""
        from pathlib import Path as _P

        d = _P(dir_path)
        if not d.is_dir():
            raise NotADirectoryError(dir_path)
        summary = {"files": 0, "added": 0, "breaches": []}
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix.lower() in (".txt", ".csv", ".lst", ""):
                added = self.import_file(str(p), breach_name=p.stem, column=column)
                summary["files"] += 1
                summary["added"] += added
                summary["breaches"].append(p.stem)
        return summary

    # ------------------------------------------------------------------ #
    # Lookup
    # ------------------------------------------------------------------ #
    def lookup(self, identifier: str) -> list[str]:
        """Return the breach labels this identifier's hash appears in."""
        h = hash_identifier(identifier)
        with self._lock:
            return list(self._data["entries"].get(h, []))

    def stats(self) -> dict:
        with self._lock:
            return {
                "breaches": len(self._data["breaches"]),
                "hashed_identifiers": len(self._data["entries"]),
                "breach_names": sorted(self._data["breaches"].keys()),
            }

    def as_result(self, identifier: str) -> dict | None:
        """Lookup formatted as an ONIX result dict, or None if not present."""
        breaches = self.lookup(identifier)
        if not breaches:
            return None
        return {
            "source": "Local Breach Index",
            "url": "",
            "status": "found",
            "title": f"Identifier appears in {len(breaches)} indexed breach(es)",
            "description": (
                "Matched the local hash index: "
                + ", ".join(breaches[:15])
                + ". (Index stores hashes only — no breach data is held.)"
            ),
            "verification": "local_authorized",
            "breach_found": True,
            "category": "breach",
            "confidence": 95,
            "extra": {"breaches": breaches, "breach_count": len(breaches)},
        }
