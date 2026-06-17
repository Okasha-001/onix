"""
ONIX Standards — AI Provenance Builder
Commandment 3: AI Honesty & Provenance
Commandment 14: Deterministic & Reproducible Results

Every function that performs AI inference MUST return a dict built by
build_provenance().  This guarantees forensic reproducibility and prevents
false claims about which engine produced a result.
"""
import time
import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


def build_provenance(
    result: Any,
    inference_source: str,
    model_name: str,
    confidence_score: float,
    thresholds_used: dict,
    model_version: str = "unknown",
    fallback_reason: str = "",
    execution_start: float = None,
) -> dict:
    """
    Build a standard AI provenance dictionary per Commandment 3.

    Args:
        result: The actual inference result (string, dict, list, etc.)
        inference_source: One of 'local_model', 'heuristic', 'ollama'
        model_name: Exact model identifier (e.g. 'roberta-large-mnli', 'regex-heuristic')
        confidence_score: Float in [0.0, 1.0]
        thresholds_used: All thresholds that influenced the decision
        model_version: Semantic version string of the model/engine
        fallback_reason: Non-empty string if a fallback path was taken
        execution_start: time.time() value recorded before inference began

    Returns:
        Provenance-compliant dict with all mandatory fields
    """
    now = time.time()
    exec_ms = round((now - execution_start) * 1000, 1) if execution_start else 0.0

    record = {
        "result": result,
        "confidence_score": round(float(confidence_score), 4),
        "inference_source": inference_source,
        "model_name": model_name,
        "model_version": model_version,
        "thresholds_used": thresholds_used,
        "fallback_reason": fallback_reason,
        "execution_time_ms": exec_ms,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }

    logger.debug(
        "ai_provenance_built model=%s source=%s confidence=%.4f exec_ms=%.1f fallback=%s",
        model_name,
        inference_source,
        confidence_score,
        exec_ms,
        bool(fallback_reason),
    )
    return record
