"""
Execute user-wired pipelines step-by-step.

Input modes per step:
  - query: use the investigator's manual target string
  - previous: use URL/path/text extracted from prior step results
  - nota: use first pinned Nota card for active case

Skips steps when required input is missing (no silent auto-run on empty).
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

from core.pipeline.custom_pipeline_store import load_pipeline

logger = logging.getLogger(__name__)


class WiredPipelineExecutor:
    def __init__(self, case_id: int = 1):
        self.case_id = case_id
        self._accumulated: list[dict] = []
        self._last_payload: str = ""

    def execute(
        self,
        pipeline_id: str,
        query: str,
        progress_callback: Callable = None,
        result_callback: Callable = None,
        pinned_nota_uuid: str | None = None,
    ) -> list[dict]:
        doc = load_pipeline(pipeline_id)
        if not doc:
            err = [{
                "source": "Pipeline Composer",
                "status": "error",
                "title": f"Unknown pipeline: {pipeline_id}",
            }]
            return err

        steps = doc.get("steps") or []
        if not steps:
            return [{
                "source": "Pipeline Composer",
                "status": "error",
                "title": "Pipeline has zero wired steps",
                "description": "Add steps in Pipeline Composer before running.",
            }]

        from core.intelligence.pipeline_engine import PipelineExecutor
        engine = PipelineExecutor()
        all_results: list[dict] = []
        total = len(steps)

        from core.pipeline.pipeline_debug_log import PipelineDebugLog
        import time

        debug = PipelineDebugLog.instance()
        debug.clear(pipeline_id)

        for i, step in enumerate(steps, start=1):
            action = step.get("action", "")
            label = step.get("label") or action
            input_mode = step.get("input", "query")
            started = time.time()

            if progress_callback:
                progress_callback(label, i, total)

            step_query = self._resolve_input(input_mode, query, pinned_nota_uuid)
            if not step_query:
                skip = {
                    "source": f"Pipeline: {label}",
                    "status": "skipped",
                    "title": f"Skipped — no input for '{input_mode}'",
                    "description": "Wire a previous step or provide manual target.",
                }
                all_results.append(skip)
                if result_callback:
                    result_callback(skip)
                debug.record(
                    pipeline_id, i, action, label, "skipped", started,
                    message="no input", result_count=1,
                )
                continue

            try:
                engine._case_id = self.case_id
                if action == "video_segment_analyze":
                    step_results = self._run_video_segments(step_query, step)
                else:
                    step_results = engine._execute_step(action, step_query)
            except Exception as exc:
                logger.error("Wired step %s failed: %s", action, exc)
                step_results = [{
                    "source": f"Pipeline: {label}",
                    "status": "error",
                    "title": f"Step failed: {label}",
                    "description": str(exc),
                }]

            self._accumulated.extend(step_results)
            all_results.extend(step_results)
            self._last_payload = self._extract_carry_payload(step_results) or step_query

            if result_callback:
                for r in step_results:
                    result_callback(r)

            debug.record(
                pipeline_id, i, action, label, "ok", started,
                result_count=len(step_results),
            )
            try:
                from core.events.bus import event_bus
                event_bus.publish("pipeline.step", {
                    "pipeline_id": pipeline_id,
                    "step": action,
                    "index": i,
                })
            except Exception:
                pass

        return all_results

    def _resolve_input(
        self,
        mode: str,
        manual_query: str,
        pinned_uuid: str | None,
    ) -> str:
        mode = (mode or "query").lower()
        if mode == "query":
            return (manual_query or "").strip()
        if mode == "previous":
            return (self._last_payload or "").strip()
        if mode == "nota":
            return self._load_nota_payload(pinned_uuid).strip()
        return (manual_query or "").strip()

    def _load_nota_payload(self, pinned_uuid: str | None) -> str:
        try:
            from core.db.repository import Repository
            cards = Repository().get_evidence_cards(case_id=self.case_id)
            if pinned_uuid:
                cards = [c for c in cards if c.get("uuid") == pinned_uuid]
            else:
                cards = [c for c in cards if c.get("is_pinned")]
            if not cards:
                return ""
            card = cards[0]
            raw = card.get("raw_data") or {}
            return (
                card.get("source_url")
                or raw.get("url")
                or raw.get("video_path")
                or card.get("title")
                or card.get("description")
                or ""
            )
        except Exception:
            return ""

    @staticmethod
    def _extract_carry_payload(results: list[dict]) -> str:
        for r in reversed(results):
            if r.get("status") in ("found", "candidate", "skipped"):
                raw = r.get("raw_data") or {}
                if isinstance(raw, dict):
                    for key in ("url", "video_path", "keyframe_path", "username"):
                        val = raw.get(key)
                        if val:
                            return str(val)
                if r.get("url"):
                    return str(r["url"])
        return ""

    def _run_video_segments(self, video_path: str, step: dict) -> list[dict]:
        from core.media.video_segment_analyzer import VideoSegmentAnalyzer
        seconds = float(step.get("segment_seconds", 30))
        use_shots = bool(step.get("use_shot_boundaries", False))
        analyzer = VideoSegmentAnalyzer(
            segment_seconds=seconds,
            use_shot_boundaries=use_shots,
        )
        return analyzer.analyze(video_path)
