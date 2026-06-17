"""SQLite full-text index for fast local dataset search."""
from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path


class DatasetIndexer:
    def __init__(self, db_path: str = "data/dataset_index.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _conn(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def index_file(self, filepath: Path, source_name: str = "") -> int:
        filepath = Path(filepath)
        if not filepath.exists():
            return 0
        count = 0
        with self._conn() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS records ("
                "id INTEGER PRIMARY KEY, dataset TEXT, row_id TEXT, content TEXT)"
            )
            conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5("
                "dataset, row_id, content, content='records', content_rowid='id')"
            )
            conn.execute("DELETE FROM records WHERE dataset=?", (filepath.name,))
            ext = filepath.suffix.lower()
            if ext == ".csv":
                with filepath.open("r", encoding="utf-8", errors="ignore") as f:
                    reader = csv.DictReader(f)
                    for i, row in enumerate(reader):
                        text = " ".join(str(v) for v in row.values() if v)
                        conn.execute(
                            "INSERT INTO records(dataset,row_id,content) VALUES(?,?,?)",
                            (filepath.name, str(i), text),
                        )
                        count += 1
            elif ext == ".json":
                data = json.loads(filepath.read_text(encoding="utf-8"))
                items = data if isinstance(data, list) else [data]
                for i, row in enumerate(items):
                    text = json.dumps(row, ensure_ascii=False) if isinstance(row, dict) else str(row)
                    conn.execute(
                        "INSERT INTO records(dataset,row_id,content) VALUES(?,?,?)",
                        (filepath.name, str(i), text),
                    )
                    count += 1
            conn.commit()
            try:
                conn.execute("INSERT INTO records_fts(records_fts) VALUES('rebuild')")
            except Exception:
                pass
        return count

    def index_all(self, dataset_dir: str = "datasets", manifest_only: bool = True) -> dict:
        base = Path(dataset_dir)
        manifest = {}
        mp = base / "sources_manifest.json"
        if mp.exists():
            manifest = json.loads(mp.read_text(encoding="utf-8")).get("datasets", {})
        stats = {}
        for name, meta in manifest.items():
            if manifest_only and not meta.get("authorized"):
                continue
            path = base / name
            if path.is_file():
                stats[name] = self.index_file(path)
        return stats

    def search(self, query: str, limit: int = 50) -> list[dict]:
        q = (query or "").strip()
        if not q:
            return []
        results = []
        with self._conn() as conn:
            try:
                rows = conn.execute(
                    "SELECT dataset, row_id, content FROM records_fts WHERE records_fts MATCH ? LIMIT ?",
                    (q, limit),
                ).fetchall()
            except Exception:
                rows = conn.execute(
                    "SELECT dataset, row_id, content FROM records WHERE content LIKE ? LIMIT ?",
                    (f"%{q}%", limit),
                ).fetchall()
            for dataset, row_id, content in rows:
                results.append({
                    "source": f"Indexed Dataset: {dataset}",
                    "status": "found",
                    "category": "indexed_dataset",
                    "title": f"Row {row_id} in {dataset}",
                    "description": content[:300],
                    "raw_data": {"dataset": dataset, "row_id": row_id},
                })
        return results
