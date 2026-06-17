"""
Authorized local dataset search.

This engine is intentionally conservative. It can search CSV/JSON/TXT files in
the local datasets directory, but only when a source is marked as authorized in
datasets/sources_manifest.json or ONIX_ALLOW_UNVERIFIED_LOCAL_DATA=1 is set for
lab/demo use. This keeps the app useful for internal case data, public exports,
and consented datasets without turning it into a leaked-data lookup tool.
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List

from core.engine.query_planner import QueryPlanner, best_text_match
from core.security.data_classifier import DataClassifier


SUPPORTED_EXTENSIONS = {".csv", ".json", ".jsonl", ".txt"}


class LocalDatasetEngine:
    def __init__(self, dataset_dir: str = "datasets", manifest_name: str = "sources_manifest.json"):
        self.dataset_dir = Path(dataset_dir)
        self.manifest_name = manifest_name
        self.manifest_path = self.dataset_dir / manifest_name
        self.dataset_dir.mkdir(parents=True, exist_ok=True)
        self._planner = QueryPlanner()
        self._classifier = DataClassifier()

    def list_datasets(self) -> List[str]:
        if not self.dataset_dir.exists():
            return []
        return sorted(
            p.name
            for p in self.dataset_dir.iterdir()
            if p.is_file()
            and p.name != self.manifest_name
            and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )

    def search_all(
        self,
        query: str,
        search_type: str | None = None,
        *,
        max_results: int = 50,
        redact_pii: bool = True,
    ) -> List[Dict[str, Any]]:
        plan = self._planner.plan(query, search_type)
        manifest = self._load_manifest()
        allow_unverified = os.environ.get("ONIX_ALLOW_UNVERIFIED_LOCAL_DATA") == "1"
        results: list[dict[str, Any]] = []
        skipped = 0
        checked = 0
        match_values = self._match_values_for_local(plan)

        for filename in self.list_datasets():
            source_meta = manifest.get(filename, {})
            authorized = bool(source_meta.get("authorized")) or allow_unverified
            if not authorized:
                skipped += 1
                continue

            filepath = self.dataset_dir / filename
            checked += 1
            effective_redact = redact_pii and bool(source_meta.get("redact_pii", True))
            for row_idx, record in self._iter_records(filepath):
                record_text = self._record_to_text(record)
                matched, confidence, matched_value = best_text_match(match_values, record_text)
                if not matched:
                    continue

                display_record = self._redact_record(record) if effective_redact else record
                preview = self._safe_preview(record_text, redact_pii=effective_redact)
                results.append({
                    "source": f"Local Dataset: {source_meta.get('name') or filename}",
                    "status": "found",
                    "title": f"{plan.primary_type.title()} match in {filename}",
                    "description": self._describe_match(filename, row_idx, matched_value, preview),
                    "url": source_meta.get("source_url", ""),
                    "confidence": round(confidence * 100, 1),
                    "category": source_meta.get("category", "local_dataset"),
                    "verification": "local_authorized",
                    "raw_data": {
                        "dataset": filename,
                        "dataset_name": source_meta.get("name") or filename,
                        "row": row_idx,
                        "matched_value": matched_value,
                        "license": source_meta.get("license", "unspecified"),
                        "provenance": source_meta.get("provenance", ""),
                        "record": display_record,
                    },
                    "evidence": [{
                        "type": "text_match",
                        "matched": matched_value,
                        "query_type": plan.primary_type,
                        "dataset": filename,
                        "row": row_idx,
                    }],
                })
                if len(results) >= max_results:
                    return results

        if results:
            return results

        if checked:
            return [{
                "source": "Local Dataset Search",
                "status": "not_found",
                "title": "No local dataset match",
                "description": f"Searched {checked} authorized dataset(s); no exact {plan.primary_type} match was found.",
                "confidence": 0,
                "verification": "local_authorized",
                "raw_data": {
                    "datasets_checked": checked,
                    "query_type": plan.primary_type,
                    "match_values": match_values,
                },
            }]

        if skipped and not results:
            results.append({
                "source": "Local Dataset Guard",
                "status": "not_found",
                "title": "Local files skipped until they are marked authorized",
                "description": (
                    "Add entries to datasets/sources_manifest.json with authorized=true, "
                    "license, provenance, and source_url for datasets you are legally allowed to search."
                ),
                "confidence": 0,
                "verification": "policy_guard",
            })

        return results

    def _match_values_for_local(self, plan) -> list[str]:
        """Use strict identity matching for local datasets to avoid noisy hits."""
        if plan.primary_type == "email":
            return [plan.normalized]
        if plan.primary_type == "phone":
            return [
                value for value in plan.values()
                if any(ch.isdigit() for ch in value)
            ]
        if plan.primary_type in {"domain", "ip", "hash", "crypto"}:
            return [plan.normalized]
        if plan.primary_type == "username":
            return [plan.normalized]
        return plan.values()

    def _describe_match(self, filename: str, row_idx: int, matched_value: str, preview: str) -> str:
        parts = [
            f"Found '{matched_value}' in {filename}",
            f"row {row_idx}",
        ]
        if preview:
            parts.append(f"preview: {preview}")
        return " | ".join(parts)

    def _load_manifest(self) -> dict[str, dict[str, Any]]:
        if not self.manifest_path.exists():
            return {}
        try:
            with self.manifest_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return {}
        if isinstance(data, dict) and "datasets" in data:
            data = data.get("datasets", {})
        return data if isinstance(data, dict) else {}

    def _iter_records(self, path: Path) -> Iterable[tuple[int, Any]]:
        suffix = path.suffix.lower()
        if suffix == ".csv":
            yield from self._iter_csv(path)
        elif suffix in {".jsonl", ".txt"}:
            yield from self._iter_lines(path)
        elif suffix == ".json":
            yield from self._iter_json(path)

    def _iter_csv(self, path: Path) -> Iterable[tuple[int, Any]]:
        with path.open("r", encoding="utf-8-sig", errors="ignore", newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                has_header = csv.Sniffer().has_header(sample) if sample else False
            except csv.Error:
                has_header = False
            if has_header:
                reader = csv.DictReader(f)
                for idx, row in enumerate(reader, start=2):
                    yield idx, dict(row)
            else:
                reader = csv.reader(f)
                for idx, row in enumerate(reader, start=1):
                    yield idx, row

    def _iter_lines(self, path: Path) -> Iterable[tuple[int, Any]]:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            for idx, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    yield idx, json.loads(line)
                except Exception:
                    yield idx, line

    def _iter_json(self, path: Path) -> Iterable[tuple[int, Any]]:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            data = json.load(f)
        if isinstance(data, list):
            for idx, item in enumerate(data, start=1):
                yield idx, item
        elif isinstance(data, dict):
            rows = data.get("records") or data.get("items") or data.get("data")
            if isinstance(rows, list):
                for idx, item in enumerate(rows, start=1):
                    yield idx, item
            else:
                yield 1, data

    def _record_to_text(self, record: Any) -> str:
        if isinstance(record, (dict, list)):
            return json.dumps(record, ensure_ascii=False, sort_keys=True)
        return str(record)

    def _safe_preview(self, text: str, *, redact_pii: bool) -> str:
        preview = text[:1000]
        if redact_pii:
            preview = self._classifier.redact(preview)
        return preview[:350]

    def _redact_record(self, record: Any) -> Any:
        if isinstance(record, dict):
            return {k: self._redact_record(v) for k, v in record.items()}
        if isinstance(record, list):
            return [self._redact_record(v) for v in record]
        if isinstance(record, str):
            return self._classifier.redact(record)
        return record
