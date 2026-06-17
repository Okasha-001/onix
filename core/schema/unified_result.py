"""
Unified result schema for ONIX processing layers.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any
import hashlib
import json
import uuid


@dataclass
class ConfidenceFactor:
    factor: str
    weight: float
    score: float


@dataclass
class EvidenceRef:
    type: str
    path: str


@dataclass
class RelationshipRef:
    to: str
    type: str
    strength: float


@dataclass
class Provenance:
    collected_at: str
    processed_by: str
    raw_hash: str


@dataclass
class UnifiedResult:
    id: str
    source: str
    type: str
    target: str
    value: str
    confidence: float = 0.0
    confidence_factors: list[ConfidenceFactor] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)
    evidence: list[EvidenceRef] = field(default_factory=list)
    relationships: list[RelationshipRef] = field(default_factory=list)
    provenance: Provenance | None = None

    @classmethod
    def from_raw(
        cls,
        source: str,
        result_type: str,
        target: str,
        value: str,
        raw_payload: dict[str, Any] | None = None,
        processed_by: str = "system",
    ) -> "UnifiedResult":
        payload = raw_payload or {}
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        raw_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        return cls(
            id=str(uuid.uuid4()),
            source=source,
            type=result_type,
            target=target,
            value=value,
            metadata=payload,
            provenance=Provenance(
                collected_at=datetime.now(timezone.utc).isoformat(),
                processed_by=processed_by,
                raw_hash=raw_hash,
            ),
        )

    def with_confidence(self, confidence: float, factors: list[ConfidenceFactor]) -> "UnifiedResult":
        self.confidence = max(0.0, min(1.0, float(confidence)))
        self.confidence_factors = factors
        return self

    def dedupe_key(self) -> str:
        source_id = str(self.metadata.get("platform_id", "")).strip()
        url = str(self.metadata.get("url", "")).strip()
        if source_id:
            return f"{self.source}:{source_id}".lower()
        if url:
            return f"{self.source}:{url}".lower()
        return f"{self.source}:{self.type}:{self.value}".lower()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
