"""
Per-case data lake — single source of truth for investigation artifacts.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from core.config.settings import DATA_DIR


class CaseDataLake:
    """Filesystem layout for one investigation case."""

    def __init__(self, case_id: int):
        self.case_id = int(case_id)
        self.root = DATA_DIR / "cases" / str(self.case_id)
        self.raw = self.root / "raw"
        self.media = self.root / "media"
        self.segments = self.root / "segments"
        self.reports = self.root / "reports"
        self.index = self.root / "index"
        for d in (self.raw, self.media, self.segments, self.reports, self.index):
            d.mkdir(parents=True, exist_ok=True)
        self.dossier_path = self.root / "dossier.json"

    def save_raw(self, platform: str, payload: dict, suffix: str = "") -> Path:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        name = f"{platform.lower()}_{ts}{suffix}.json"
        path = self.raw / name
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        self._append_index("raw", platform, str(path), payload.get("target", ""))
        return path

    def save_media(self, filename: str, data: bytes) -> Path:
        path = self.media / filename
        path.write_bytes(data)
        self._append_index("media", "download", str(path), filename)
        return path

    def save_report(self, name: str, content: str, *, html: bool = False) -> Path:
        path = self.reports / (name if name.endswith((".html", ".json", ".md")) else f"{name}.json")
        path.write_text(content, encoding="utf-8")
        self._append_index("reports", "report", str(path), name)
        return path

    def update_dossier(self, patch: dict) -> dict:
        current = self.load_dossier()
        current.update(patch)
        current["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.dossier_path.write_text(
            json.dumps(current, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        return current

    def load_dossier(self) -> dict:
        if self.dossier_path.exists():
            try:
                return json.loads(self.dossier_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "case_id": self.case_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "collections": [],
            "agents": [],
        }

    def list_files(self, subdir: str = "") -> list[dict]:
        base = self.root / subdir if subdir else self.root
        if not base.exists():
            return []
        out = []
        for p in sorted(base.rglob("*")):
            if p.is_file():
                out.append({
                    "path": str(p),
                    "name": p.name,
                    "size": p.stat().st_size,
                    "subdir": subdir or p.parent.name,
                })
        return out

    def _append_index(self, category: str, source: str, path: str, label: str):
        idx_file = self.index / "manifest.jsonl"
        line = json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(),
            "category": category,
            "source": source,
            "path": path,
            "label": label,
        }, ensure_ascii=False)
        with idx_file.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    @staticmethod
    def ensure_case(case_id: int) -> "CaseDataLake":
        return CaseDataLake(case_id)
