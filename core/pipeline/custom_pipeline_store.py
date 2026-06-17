"""
User-defined investigation pipelines (manual wiring).

Pipelines are stored as JSON under data/pipelines/ and only run when
the investigator explicitly clicks Run in the Pipeline Composer.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

PIPELINES_DIR = Path(__file__).resolve().parents[2] / "data" / "pipelines"


def _ensure_dir() -> Path:
    PIPELINES_DIR.mkdir(parents=True, exist_ok=True)
    return PIPELINES_DIR


def list_pipelines() -> list[dict]:
    _ensure_dir()
    out = []
    for path in sorted(PIPELINES_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            data.setdefault("id", path.stem)
            out.append(data)
        except Exception:
            continue
    return out


def load_pipeline(pipeline_id: str) -> Optional[dict]:
    path = _ensure_dir() / f"{pipeline_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["id"] = pipeline_id
    return data


def save_pipeline(name: str, steps: list[dict], pipeline_id: str | None = None) -> dict:
    _ensure_dir()
    pid = pipeline_id or _slug(name) or str(uuid.uuid4())[:8]
    doc = {
        "id": pid,
        "name": name.strip() or pid,
        "description": "User-wired pipeline — runs only on explicit Run.",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "manual_only": True,
    }
    path = PIPELINES_DIR / f"{pid}.json"
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return doc


def delete_pipeline(pipeline_id: str) -> bool:
    path = _ensure_dir() / f"{pipeline_id}.json"
    if path.exists():
        path.unlink()
        return True
    return False


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_\u0600-\u06ff]+", "_", name.strip().lower())
    return s.strip("_")[:48]
