"""Dataset manifest vs filesystem health checks."""
from __future__ import annotations

import json
from pathlib import Path


class DatasetHealth:
    def __init__(self, dataset_dir: str = "datasets"):
        self.dataset_dir = Path(dataset_dir)
        self.manifest_path = self.dataset_dir / "sources_manifest.json"

    def scan(self) -> dict:
        manifest = self._load_manifest()
        datasets = manifest.get("datasets", {})
        rows = []
        missing = 0
        present = 0
        for filename, meta in datasets.items():
            path = self.dataset_dir / filename
            exists = path.is_file()
            size = path.stat().st_size if exists else 0
            row_count = self._estimate_rows(path) if exists else 0
            if exists:
                present += 1
            else:
                missing += 1
            rows.append({
                "filename": filename,
                "name": meta.get("name", filename),
                "authorized": meta.get("authorized", False),
                "exists": exists,
                "size_bytes": size,
                "row_estimate": row_count,
                "category": meta.get("category", ""),
            })
        orphan = []
        for p in self.dataset_dir.iterdir():
            if p.is_file() and p.name != "sources_manifest.json" and p.name not in datasets:
                if p.suffix.lower() in {".csv", ".json", ".jsonl", ".txt"}:
                    orphan.append(p.name)
        return {
            "total_manifest": len(datasets),
            "present": present,
            "missing": missing,
            "orphan_files": orphan,
            "datasets": rows,
        }

    def _load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            return {"datasets": {}}
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    @staticmethod
    def _estimate_rows(path: Path) -> int:
        try:
            if path.suffix.lower() == ".csv":
                with path.open("r", encoding="utf-8", errors="ignore") as f:
                    return max(0, sum(1 for _ in f) - 1)
            if path.suffix.lower() == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return len(data)
                return 1
        except Exception:
            pass
        return 0
