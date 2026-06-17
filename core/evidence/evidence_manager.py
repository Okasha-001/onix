"""
ONIX — Evidence Manager
========================
Central manager for the Evidence Intelligence Workspace.
Handles creation, versioning, cryptographic locking, and routing
of immutable evidence cards.

Every search result, scraped profile, downloaded image, or agent output
enters the investigation as an EvidenceCard through this manager.

Design:
  - Evidence is immutable: writes create new versions, originals are preserved
  - SHA-256 cryptographic lock computed at creation time
  - Provenance tracking for every action on every evidence card
  - Route to Agent / Route to Map / Route to Timeline operations
  - Pin / Lead / Noise status management
"""
import json
import logging
from typing import Optional
from datetime import datetime, timezone

from core.schema.base_entity import EvidenceCard, ProvenanceAction
from core.schema.confidence_matrix import ConfidenceMatrix

logger = logging.getLogger(__name__)


class EvidenceManager:
    """
    Manages the Evidence Intelligence Workspace.
    
    Usage:
        mgr = EvidenceManager(case_id=1)
        card = mgr.ingest_search_result(result_dict)
        mgr.pin_evidence(card["uuid"])
        mgr.route_to_agent(card["uuid"], "CorrelationAgent")
    """

    def __init__(self, case_id: int = None):
        self.case_id = case_id
        self._confidence_matrix = ConfidenceMatrix()

    def set_case(self, case_id: int):
        """Set the active investigation case."""
        self.case_id = case_id

    # ═══════════════════════════════════════════
    # Evidence Ingestion
    # ═══════════════════════════════════════════

    def ingest_search_result(self, result: dict,
                              evidence_type: str = "search_result") -> dict:
        """
        Convert a search result dict into an immutable EvidenceCard.
        Returns the card dict with uuid and sha256.
        """
        from core.evidence.provenance_engine import ProvenanceEngine
        return ProvenanceEngine(case_id=self.case_id).ingest(result, evidence_type)

    def ingest_batch(self, results: list[dict],
                     evidence_type: str = "search_result") -> list[dict]:
        """Ingest multiple search results as evidence cards."""
        cards = []
        for result in results:
            try:
                card = self.ingest_search_result(result, evidence_type)
                cards.append(card)
            except Exception as e:
                logger.warning("Failed to ingest result: %s", e)
        return cards

    def create_manual_evidence(self, title: str, description: str = "",
                                evidence_type: str = "note",
                                raw_data: dict = None,
                                tags: list = None) -> dict:
        """Create an evidence card from investigator input."""
        from core.evidence.provenance_engine import ProvenanceEngine
        return ProvenanceEngine(case_id=self.case_id).create_manual(
            title, description, evidence_type, raw_data, tags
        )

    # ═══════════════════════════════════════════
    # Evidence Status Operations
    # ═══════════════════════════════════════════

    def pin_evidence(self, evidence_uuid: str):
        """Pin an evidence card for prominence."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).pin(evidence_uuid)
        self._log_event("pin_evidence", evidence_uuid)

    def unpin_evidence(self, evidence_uuid: str):
        """Unpin an evidence card."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).unpin(evidence_uuid)

    def mark_as_lead(self, evidence_uuid: str):
        """Mark evidence as an investigative lead."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).mark(evidence_uuid, "lead")
        self._log_event("mark_lead", evidence_uuid)

    def mark_as_noise(self, evidence_uuid: str):
        """Mark evidence as noise/irrelevant."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).mark(evidence_uuid, "noise")
        self._log_event("mark_noise", evidence_uuid)

    def update_confidence(self, evidence_uuid: str, new_confidence: float):
        """Update the confidence score of an evidence card."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).confidence(evidence_uuid, new_confidence)

    # ═══════════════════════════════════════════
    # Evidence Routing
    # ═══════════════════════════════════════════

    def route_to_agent(self, evidence_uuid: str, agent_name: str):
        """Route evidence to an AI agent for processing."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).route(evidence_uuid, agent_name)
        self._log_event("route_to_agent", evidence_uuid, {
            "agent": agent_name,
        })

    def route_to_map(self, evidence_uuid: str):
        """Route evidence to the geospatial map."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).route(evidence_uuid, "map")
        self._log_event("route_to_map", evidence_uuid)

    def route_to_timeline(self, evidence_uuid: str):
        """Route evidence to the investigation timeline."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).route(evidence_uuid, "timeline")
        self._log_event("route_to_timeline", evidence_uuid)

    def route_to_graph(self, evidence_uuid: str):
        """Route evidence to the relationship graph."""
        from core.evidence.provenance_engine import ProvenanceEngine
        ProvenanceEngine(case_id=self.case_id).route(evidence_uuid, "graph")
        self._log_event("route_to_graph", evidence_uuid)

    # ═══════════════════════════════════════════
    # Evidence Querying
    # ═══════════════════════════════════════════

    def get_all_evidence(self, limit: int = 100) -> list[dict]:
        """Get all evidence cards for the current case."""
        from core.db.repository import Repository
        repo = Repository()
        return repo.get_evidence_cards(case_id=self.case_id, limit=limit)

    def get_pinned_evidence(self) -> list[dict]:
        """Get only pinned evidence cards."""
        from core.db.repository import Repository
        repo = Repository()
        return repo.get_evidence_cards(
            case_id=self.case_id, pinned_only=True,
        )

    def get_leads(self) -> list[dict]:
        """Get evidence marked as investigative leads."""
        from core.db.repository import Repository
        repo = Repository()
        return repo.get_evidence_cards(
            case_id=self.case_id, leads_only=True,
        )

    def get_provenance(self, evidence_uuid: str) -> list[dict]:
        """Get the full provenance trail for an evidence card."""
        from core.db.repository import Repository
        repo = Repository()
        return repo.get_provenance_trail(evidence_uuid)

    # ═══════════════════════════════════════════
    # Internal Helpers
    # ═══════════════════════════════════════════

    def _log_event(self, action: str, entity_uuid: str,
                   metadata: dict = None):
        """Log a semantic investigation event for the Replay Engine."""
        if not self.case_id:
            return
        try:
            from core.db.repository import Repository
            repo = Repository()
            repo.log_investigation_event(
                case_id=self.case_id,
                action=action,
                target_entity_uuid=entity_uuid,
                target_entity_type="evidence",
                metadata=metadata,
            )
        except Exception as e:
            logger.warning("Failed to log investigation event: %s", e)
