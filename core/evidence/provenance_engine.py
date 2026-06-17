"""
ONIX — Provenance Engine
=========================
Tracks the complete lifecycle of every piece of evidence in an investigation.
Provides a forensic-grade audit trail that can be presented in court or
to a university committee.

The provenance chain is immutable and append-only. Every action taken on
evidence is recorded with:
  - WHO (actor: investigator name or agent name)
  - WHAT (action: collected, pinned, sent_to_agent, etc.)
  - WHEN (NTP-verified timestamp when available)
  - FROM/TO (source and target of the action)
  - WHY (human-readable details)
"""
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from core.schema.base_entity import ProvenanceAction

logger = logging.getLogger(__name__)


class ProvenanceEngine:
    """
    Forensic-grade provenance tracking for all investigation entities.
    
    Every entity (evidence, person, account, location) gets a provenance
    chain that documents its complete journey through the investigation.
    
    Usage:
        engine = ProvenanceEngine(case_id=1)
        engine.record(
            entity_uuid="abc-123",
            action=ProvenanceAction.COLLECTED,
            source="GitHub",
            details="Scraped public profile",
        )
        trail = engine.get_trail("abc-123")
    """

    def __init__(self, case_id: int = None):
        self.case_id = case_id

    def set_case(self, case_id: int):
        self.case_id = case_id

    def record(self, entity_uuid: str, action: str,
               entity_type: str = "", actor: str = "system",
               source: str = "", target: str = "",
               details: str = "", metadata: dict = None):
        """
        Record a provenance event for an entity.
        This is append-only and immutable.
        """
        from core.db.repository import Repository
        repo = Repository()
        repo.add_provenance_record(
            entity_uuid=entity_uuid,
            action=action,
            case_id=self.case_id,
            entity_type=entity_type,
            actor=actor,
            source=source,
            target=target,
            details=details,
            metadata=metadata,
        )
        logger.debug("Provenance: [%s] %s -> %s (%s)",
                      action, source or actor, target or entity_uuid[:8], details[:50])

    def get_trail(self, entity_uuid: str) -> list[dict]:
        """Get the complete provenance trail for an entity."""
        from core.db.repository import Repository
        repo = Repository()
        return repo.get_provenance_trail(entity_uuid)

    def ingest(self, result: dict, evidence_type: str = "search_result") -> dict:
        from core.db.repository import Repository
        from core.schema.confidence_matrix import ConfidenceMatrix
        repo = Repository()
        source = result.get("source", "unknown")
        title = result.get("title", source or "Evidence")
        confidence = ConfidenceMatrix().compute(
            source=source,
            confirmation_count=1,
            data_timestamp=datetime.now(timezone.utc).isoformat(),
            manually_verified=False,
        )
        card = repo.create_evidence_card(
            title=title,
            case_id=self.case_id,
            description=result.get("description", ""),
            evidence_type=evidence_type,
            source_platform=source,
            source_url=result.get("url", ""),
            raw_data=result,
            confidence=confidence,
            tags=[result.get("status", ""), source.lower()],
        )
        self.record_collection(
            card["uuid"],
            source=source,
            details=f"Evidence ingested and SHA-256 locked: {card['sha256']}",
            entity_type="evidence",
        )
        return card

    def create_manual(self, title: str, description: str = "", evidence_type: str = "note",
                      raw_data: dict = None, tags: list = None) -> dict:
        from core.db.repository import Repository
        repo = Repository()
        card = repo.create_evidence_card(
            title=title,
            case_id=self.case_id,
            description=description,
            evidence_type=evidence_type,
            source_platform="investigator",
            raw_data=raw_data or {},
            confidence=0.8,
            tags=tags or [],
        )
        self.record_collection(
            card["uuid"],
            source="manual_input",
            details=f"Manual evidence ingested and SHA-256 locked: {card['sha256']}",
            entity_type="evidence",
        )
        return card

    def ingest_media(self, title: str, description: str, evidence_type: str,
                     source_platform: str, source_url: str, raw_data: dict,
                     sha256: str, tags: list = None) -> dict:
        from core.db.repository import Repository
        repo = Repository()
        card = repo.create_evidence_card(
            title=title,
            case_id=self.case_id,
            description=description,
            evidence_type=evidence_type,
            source_platform=source_platform,
            source_url=source_url,
            raw_data=raw_data or {},
            confidence=0.8,
            tags=tags or ["media"],
            sha256_override=sha256,
        )
        self.record_collection(
            card["uuid"],
            source=source_platform,
            details=f"Media evidence ingested and SHA-256 locked: {sha256}",
            entity_type="evidence",
        )
        return card

    def fuse(self, entity_uuid: str, source_platform: str, source_url: str = ""):
        self.record(
            entity_uuid,
            "fused",
            entity_type="evidence",
            actor="system",
            source=source_platform,
            target=source_url,
            details=f"Duplicate media source fused from {source_platform}",
            metadata={"source_url": source_url},
        )

    def pin(self, entity_uuid: str, actor: str = "investigator"):
        from core.db.repository import Repository
        Repository().update_evidence_card(entity_uuid, {"is_pinned": True})
        self.record(entity_uuid, ProvenanceAction.PINNED, entity_type="evidence", actor=actor)

    def unpin(self, entity_uuid: str, actor: str = "investigator"):
        from core.db.repository import Repository
        Repository().update_evidence_card(entity_uuid, {"is_pinned": False})
        self.record(entity_uuid, "unpinned", entity_type="evidence", actor=actor)

    def confidence(self, entity_uuid: str, value: float, actor: str = "investigator"):
        from core.db.repository import Repository
        bounded = max(0.0, min(1.0, value))
        Repository().update_evidence_card(entity_uuid, {"confidence": bounded})
        self.record(
            entity_uuid,
            "confidence_updated",
            entity_type="evidence",
            actor=actor,
            details=f"Confidence updated to {bounded:.3f}",
            metadata={"confidence": bounded},
        )

    def mark(self, entity_uuid: str, status: str, actor: str = "investigator"):
        from core.db.repository import Repository
        updates = {"is_lead": status == "lead", "is_noise": status == "noise"}
        Repository().update_evidence_card(entity_uuid, updates)
        action = ProvenanceAction.VERIFIED if status == "lead" else ProvenanceAction.REJECTED
        self.record(entity_uuid, action, entity_type="evidence", actor=actor, details=f"Marked as {status}")

    def route(self, entity_uuid: str, target: str, actor: str = "system"):
        action_map = {
            "agent": ProvenanceAction.SENT_TO_AGENT,
            "map": ProvenanceAction.PUSHED_TO_GEO,
            "timeline": ProvenanceAction.PUSHED_TO_TIMELINE,
            "graph": ProvenanceAction.PUSHED_TO_GRAPH,
        }
        self.record(
            entity_uuid,
            action_map.get(target, ProvenanceAction.SENT_TO_AGENT),
            entity_type="evidence",
            actor=actor,
            target=target,
            details=f"Routed to {target}",
        )

    def get_trail_summary(self, entity_uuid: str) -> str:
        """Get a human-readable summary of the provenance trail."""
        trail = self.get_trail(entity_uuid)
        if not trail:
            return "No provenance records found."

        lines = []
        for record in trail:
            action = record.get("action", "?")
            actor = record.get("actor", "system")
            source = record.get("source", "")
            target = record.get("target", "")
            details = record.get("details", "")
            timestamp = record.get("timestamp", "")

            # Build human-readable line
            parts = [timestamp, action.upper()]
            if actor != "system":
                parts.append(f"by {actor}")
            if source:
                parts.append(f"from {source}")
            if target:
                parts.append(f"to {target}")
            if details:
                parts.append(f"- {details}")

            lines.append(" | ".join(parts))

        return "\n".join(lines)

    def get_entity_journey(self, entity_uuid: str) -> dict:
        """
        Get structured journey data for visualization.
        Returns a dict suitable for the UI provenance timeline.
        """
        trail = self.get_trail(entity_uuid)
        journey = {
            "entity_uuid": entity_uuid,
            "total_steps": len(trail),
            "first_seen": trail[0]["timestamp"] if trail else "",
            "last_action": trail[-1]["timestamp"] if trail else "",
            "agents_involved": [],
            "locations_touched": [],
            "steps": [],
        }

        agents = set()
        locations = set()

        for record in trail:
            step = {
                "action": record["action"],
                "actor": record["actor"],
                "timestamp": record["timestamp"],
                "details": record.get("details", ""),
                "source": record.get("source", ""),
                "target": record.get("target", ""),
            }
            journey["steps"].append(step)

            if record.get("target") and "agent" in record["action"].lower():
                agents.add(record["target"])
            if "geo" in record["action"].lower() or "map" in record["action"].lower():
                locations.add(record.get("target", "map"))

        journey["agents_involved"] = list(agents)
        journey["locations_touched"] = list(locations)
        return journey

    # ═══════════════════════════════════════════
    # Batch Operations
    # ═══════════════════════════════════════════

    def record_collection(self, entity_uuid: str, source: str,
                           details: str = "", entity_type: str = ""):
        """Shortcut: record that an entity was collected from a source."""
        self.record(
            entity_uuid=entity_uuid,
            action=ProvenanceAction.COLLECTED,
            entity_type=entity_type,
            source=source,
            details=details or f"Collected from {source}",
        )

    def record_agent_routing(self, entity_uuid: str, agent_name: str,
                              entity_type: str = ""):
        """Shortcut: record that an entity was sent to an agent."""
        self.record(
            entity_uuid=entity_uuid,
            action=ProvenanceAction.SENT_TO_AGENT,
            entity_type=entity_type,
            target=agent_name,
            details=f"Routed to {agent_name} for analysis",
        )

    def record_extraction(self, entity_uuid: str, agent_name: str,
                           extracted_count: int = 0, entity_type: str = ""):
        """Shortcut: record that data was extracted by an agent."""
        self.record(
            entity_uuid=entity_uuid,
            action=ProvenanceAction.EXTRACTED,
            entity_type=entity_type,
            actor=agent_name,
            details=f"Extracted {extracted_count} items",
            metadata={"extracted_count": extracted_count},
        )

    def record_correlation(self, entity_uuid: str, correlated_with: str,
                            correlation_type: str = "linked",
                            entity_type: str = ""):
        """Shortcut: record that an entity was correlated with another."""
        self.record(
            entity_uuid=entity_uuid,
            action=ProvenanceAction.CORRELATED,
            entity_type=entity_type,
            target=correlated_with,
            details=f"Correlated ({correlation_type}) with {correlated_with[:8]}",
            metadata={"correlated_with": correlated_with,
                      "correlation_type": correlation_type},
        )

    def record_verification(self, entity_uuid: str,
                              actor: str = "investigator",
                              entity_type: str = ""):
        """Shortcut: record investigator verification."""
        self.record(
            entity_uuid=entity_uuid,
            action=ProvenanceAction.VERIFIED,
            entity_type=entity_type,
            actor=actor,
            details="Manually verified by investigator",
        )

    def record_export(self, entity_uuid: str, report_format: str = "html",
                       entity_type: str = ""):
        """Shortcut: record that an entity was exported to a report."""
        self.record(
            entity_uuid=entity_uuid,
            action=ProvenanceAction.EXPORTED,
            entity_type=entity_type,
            details=f"Exported to {report_format} report",
            metadata={"format": report_format},
        )
