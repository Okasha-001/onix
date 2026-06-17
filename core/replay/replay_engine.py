"""
ONIX — Semantic Investigation Replay Engine
=============================================
Records meaningful investigation events (not mouse movements) for:
  - Investigation audit trail
  - University committee presentation
  - Forensic report chronology
  - Investigation methodology documentation

Only records semantic actions:
  - pin_evidence, connect_nodes, verify_lead, reject_entity
  - add_to_map, run_agent, create_pipeline, generate_report
  - search_executed, profile_built, contradiction_found
"""
import json
import logging
from typing import Optional, Callable
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class ReplayEngine:
    """
    Semantic Investigation Replay Engine.
    
    Usage:
        engine = ReplayEngine(case_id=1)
        engine.record("pin_evidence", entity_uuid="abc-123", details="Key lead")
        
        # Replay
        events = engine.get_timeline()
        for event in events:
            print(f"{event['timestamp']} - {event['action']}")
    """

    # Semantic action types that we record
    ACTIONS = {
        # Evidence operations
        "pin_evidence": "Pinned evidence to investigation board",
        "unpin_evidence": "Unpinned evidence",
        "mark_lead": "Marked evidence as investigative lead",
        "mark_noise": "Marked evidence as noise/irrelevant",
        "ingest_evidence": "Ingested new evidence into workspace",
        
        # Entity operations
        "connect_nodes": "Connected two entities in the graph",
        "disconnect_nodes": "Disconnected two entities",
        "verify_entity": "Verified entity data",
        "reject_entity": "Rejected entity as false positive",
        "merge_entities": "Merged duplicate entities",
        
        # Map operations
        "add_to_map": "Added location to geospatial map",
        "verify_location": "Verified geographic location",
        
        # Agent operations
        "route_to_agent": "Sent evidence to AI agent for processing",
        "agent_completed": "AI agent completed analysis",
        "agent_failed": "AI agent failed",
        
        # Pipeline operations
        "create_pipeline": "Created investigation pipeline",
        "execute_pipeline": "Executed investigation pipeline",
        "pipeline_completed": "Pipeline execution completed",
        
        # Search operations
        "search_executed": "Executed OSINT search",
        "results_received": "Search results received",
        
        # Analysis operations
        "profile_built": "Built aggregated profile",
        "contradiction_found": "Contradiction detected",
        "correlation_found": "Cross-platform correlation found",
        "timeline_built": "Activity timeline generated",
        
        # Report operations
        "generate_report": "Generated investigation report",
        "export_evidence": "Exported evidence package",
        
        # Case operations
        "case_created": "Investigation case created",
        "case_updated": "Investigation case updated",
        "case_closed": "Investigation case closed",
        "note_added": "Investigator note added",
    }

    def __init__(self, case_id: int = None):
        self.case_id = case_id
        self._listeners: list[Callable] = []

    def set_case(self, case_id: int):
        self.case_id = case_id

    # ═══════════════════════════════════════════
    # Recording
    # ═══════════════════════════════════════════

    def record(self, action: str, actor: str = "investigator",
               entity_uuid: str = "", entity_type: str = "",
               details: str = "", metadata: dict = None):
        """
        Record a semantic investigation event.
        
        Args:
            action: Action type (see ACTIONS dict)
            actor: Who performed this (investigator or agent name)
            entity_uuid: Target entity UUID
            entity_type: Target entity type
            details: Human-readable description
            metadata: Additional structured data
        """
        if not self.case_id:
            logger.debug("ReplayEngine: no case_id set, skipping record")
            return

        # Auto-generate details from action if not provided
        if not details and action in self.ACTIONS:
            details = self.ACTIONS[action]

        try:
            from core.db.repository import Repository
            repo = Repository()
            repo.log_investigation_event(
                case_id=self.case_id,
                action=action,
                actor=actor,
                target_entity_uuid=entity_uuid,
                target_entity_type=entity_type,
                details=details,
                metadata=metadata,
            )

            # Notify listeners
            event_data = {
                "action": action,
                "actor": actor,
                "entity_uuid": entity_uuid,
                "details": details,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            for listener in self._listeners:
                try:
                    listener(event_data)
                except Exception:
                    pass

        except Exception as e:
            logger.warning("ReplayEngine failed to record: %s", e)

    def record_search(self, query: str, search_type: str, result_count: int):
        """Shortcut: record a search execution."""
        self.record(
            "search_executed",
            details=f"{search_type} search: '{query}' ({result_count} results)",
            metadata={"query": query, "type": search_type, "results": result_count},
        )

    def record_agent_run(self, agent_name: str, entity_uuid: str = "",
                          status: str = "completed"):
        """Shortcut: record an agent execution."""
        action = "agent_completed" if status == "completed" else "agent_failed"
        self.record(
            action,
            actor=agent_name,
            entity_uuid=entity_uuid,
            details=f"Agent {agent_name}: {status}",
        )

    # ═══════════════════════════════════════════
    # Playback
    # ═══════════════════════════════════════════

    def get_timeline(self, limit: int = 200) -> list[dict]:
        """Get the full investigation timeline."""
        if not self.case_id:
            return []
        from core.db.repository import Repository
        repo = Repository()
        return repo.get_investigation_events(self.case_id, limit=limit)

    def get_timeline_summary(self) -> str:
        """Get a human-readable timeline summary."""
        events = self.get_timeline()
        if not events:
            return "No investigation events recorded."

        lines = []
        for event in events:
            ts = event.get("timestamp", "")
            action = event.get("action", "")
            actor = event.get("actor", "")
            details = event.get("details", "")

            line = f"[{ts}] {action}"
            if actor != "investigator":
                line += f" (by {actor})"
            if details:
                line += f" — {details}"
            lines.append(line)

        return "\n".join(lines)

    def get_statistics(self) -> dict:
        """Get investigation statistics from the event log."""
        events = self.get_timeline(limit=1000)

        action_counts = {}
        actors = set()
        entities_touched = set()

        for event in events:
            action = event.get("action", "unknown")
            action_counts[action] = action_counts.get(action, 0) + 1
            actors.add(event.get("actor", ""))
            if event.get("target_entity_uuid"):
                entities_touched.add(event["target_entity_uuid"])

        return {
            "total_events": len(events),
            "action_counts": action_counts,
            "unique_actors": list(actors),
            "entities_touched": len(entities_touched),
            "first_event": events[0]["timestamp"] if events else "",
            "last_event": events[-1]["timestamp"] if events else "",
        }

    # ═══════════════════════════════════════════
    # Listeners
    # ═══════════════════════════════════════════

    def add_listener(self, callback: Callable):
        """Add a real-time event listener: callback(event_dict)."""
        self._listeners.append(callback)

    def remove_listener(self, callback: Callable):
        self._listeners = [l for l in self._listeners if l is not callback]
