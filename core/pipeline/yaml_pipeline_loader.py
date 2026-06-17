"""
Declarative YAML pipeline loader (Phase 4).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PIPELINES_DIR = Path(__file__).resolve().parents[2] / "data" / "pipelines"


def load_pipeline_yaml(path: str | Path) -> dict[str, Any] | None:
    path = Path(path)
    if not path.exists():
        return None
    try:
        import yaml
    except ImportError:
        logger.warning("PyYAML not installed; cannot load %s", path)
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    return normalize_yaml_pipeline(data)


def normalize_yaml_pipeline(doc: dict[str, Any]) -> dict[str, Any]:
    """Convert YAML pipeline document to wired JSON pipeline shape."""
    steps_in = doc.get("steps") or doc.get("pipeline") or []
    steps = []
    for raw in steps_in:
        if isinstance(raw, str):
            steps.append({"action": raw, "label": raw, "input": "query"})
            continue
        if not isinstance(raw, dict):
            continue
        action = raw.get("action") or raw.get("task") or raw.get("name")
        if not action:
            continue
        steps.append({
            "action": action,
            "label": raw.get("label") or action,
            "input": raw.get("input") or raw.get("input_mode") or "query",
            **{k: v for k, v in raw.items() if k not in ("action", "task", "name", "label", "input", "input_mode")},
        })
    return {
        "id": doc.get("id") or doc.get("name", "yaml_pipeline"),
        "name": doc.get("name") or doc.get("id") or "YAML Pipeline",
        "description": doc.get("description", "Loaded from YAML"),
        "steps": steps,
        "manual_only": True,
        "source_format": "yaml",
    }


def save_pipeline_as_json_from_yaml(yaml_path: str | Path) -> dict[str, Any] | None:
    doc = load_pipeline_yaml(yaml_path)
    if not doc:
        return None
    from core.pipeline.custom_pipeline_store import save_pipeline

    return save_pipeline(doc["name"], doc["steps"], pipeline_id=doc.get("id"))


def list_yaml_pipelines() -> list[Path]:
    PIPELINES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PIPELINES_DIR.glob("*.yaml")) + sorted(PIPELINES_DIR.glob("*.yml"))
