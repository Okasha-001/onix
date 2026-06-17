"""
ONIX — Investigation Workspace Engine
Case-centric investigation orchestration with evidence tracking,
timeline reconstruction, and entity correlation.
"""
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class InvestigationWorkspace:
    """
    Central investigation workspace — manages cases, evidence, entities,
    timelines, and AI summaries for a single investigation.
    """

    def __init__(self, case_id: int = None):
        self.case_id = case_id
        self._entities = []       # Discovered entities
        self._evidence = []       # Evidence chain
        self._timeline = []       # Chronological events
        self._pivots = []         # Follow-up leads
        self._notes = []          # Analyst notes
        self._graph_nodes = []    # For relationship graph
        self._graph_edges = []    # For relationship graph

    # ─── Case Lifecycle ──────────────────────────
    def create_case(self, title: str, description: str = "",
                    priority: str = "P3", tags: list = None) -> int:
        """Create a new investigation case."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            self.case_id = repo.create_case(title, description, priority, tags)
            self._add_timeline_event("case_created", f"Case '{title}' created",
                                     source="system")
            return self.case_id
        except Exception as e:
            print(f"Case creation error: {e}")
            return -1

    def load_case(self, case_id: int):
        """Load an existing case workspace."""
        self.case_id = case_id
        try:
            from core.db.repository import Repository
            repo = Repository()
            case = repo.get_case(case_id)
            if case:
                # Load existing evidence and entities
                self._load_case_items(repo, case_id)
        except Exception as e:
            print(f"Case load error: {e}")

    def close_case(self, resolution: str = ""):
        """Close the current case."""
        if not self.case_id:
            return
        try:
            from core.db.repository import Repository
            repo = Repository()
            repo.update_case(self.case_id, {
                "status": "closed",
                "notes": resolution,
            })
            self._add_timeline_event("case_closed", f"Case closed: {resolution}",
                                     source="system")
        except Exception as e:
            print(f"Case close error: {e}")

    # ─── Evidence Management ─────────────────────
    def add_evidence(self, content: str, evidence_type: str = "generic",
                     source: str = "", title: str = "",
                     metadata: dict = None) -> dict:
        """Add evidence with SHA256 hash for chain of custody."""
        evidence_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        evidence = {
            "id": len(self._evidence) + 1,
            "sha256": evidence_hash,
            "type": evidence_type,
            "title": title or f"Evidence #{len(self._evidence) + 1}",
            "content": content[:5000],  # Cap content size
            "source": source,
            "metadata": metadata or {},
            "acquired_at": datetime.now(timezone.utc).isoformat(),
            "analyst_notes": "",
            "confidence": 0.5,
            "linked_entities": [],
        }
        self._evidence.append(evidence)

        # Save to DB if case exists
        if self.case_id:
            try:
                from core.db.repository import Repository
                repo = Repository()
                repo.add_case_item(
                    self.case_id, "evidence", evidence["title"],
                    json.dumps(evidence, default=str),
                    tags=[evidence_type]
                )
            except Exception:
                pass

        self._add_timeline_event("evidence_added",
                                 f"Evidence added: {evidence['title']} ({evidence_type})",
                                 source=source)
        return evidence

    def add_search_results_as_evidence(self, query: str, search_type: str,
                                       results: list):
        """Bulk-convert search results into evidence items."""
        for r in results:
            if r.get("status") == "found":
                self.add_evidence(
                    content=json.dumps(r, default=str),
                    evidence_type=f"search_{search_type}",
                    source=r.get("source", "unknown"),
                    title=r.get("title", "Search result"),
                    metadata={
                        "query": query, "search_type": search_type,
                        "url": r.get("url", ""),
                        "verification": r.get("verification", ""),
                        "confidence": r.get("confidence", 0),
                    }
                )

        # Add entities from results
        self._extract_entities_from_results(query, results)

    # ─── Entity Management ───────────────────────
    def add_entity(self, value: str, entity_type: str,
                   source: str = "", confidence: float = 0.5,
                   metadata: dict = None) -> dict:
        """Register a discovered entity (person, email, phone, etc)."""
        entity = {
            "id": len(self._entities) + 1,
            "value": value,
            "type": entity_type,
            "source": source,
            "confidence": confidence,
            "metadata": metadata or {},
            "discovered_at": datetime.now(timezone.utc).isoformat(),
            "linked_entities": [],
            "risk_score": 0,
        }

        # Dedup check
        for existing in self._entities:
            if (existing["value"].lower() == value.lower() and
                    existing["type"] == entity_type):
                existing["confidence"] = max(existing["confidence"], confidence)
                return existing

        self._entities.append(entity)

        # Graph node
        self._graph_nodes.append({
            "id": f"{entity_type}_{len(self._graph_nodes)}",
            "label": value,
            "type": entity_type,
            "confidence": confidence,
        })

        self._add_timeline_event("entity_discovered",
                                 f"Entity discovered: {value} ({entity_type})",
                                 source=source)
        return entity

    def link_entities(self, entity_a: str, entity_b: str,
                      relation: str = "LINKED_TO",
                      confidence: float = 0.5):
        """Create a relationship between two entities."""
        edge = {
            "source": entity_a,
            "target": entity_b,
            "relation": relation,
            "confidence": confidence,
            "discovered_at": datetime.now(timezone.utc).isoformat(),
        }
        self._graph_edges.append(edge)

        self._add_timeline_event(
            "entities_linked",
            f"Link: {entity_a} —[{relation}]→ {entity_b}",
            source="correlation"
        )

    def _extract_entities_from_results(self, query: str, results: list):
        """Auto-extract entities from search results."""
        import re

        # Always add the query itself
        query_type = self._detect_entity_type(query)
        self.add_entity(query, query_type, source="query", confidence=1.0)

        for r in results:
            if r.get("status") != "found":
                continue

            source = r.get("source", "")
            text = f"{r.get('title', '')} {r.get('description', '')} {r.get('url', '')}"

            # Extract emails
            emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
            for email in emails:
                e = self.add_entity(email, "email", source=source, confidence=0.7)
                self.link_entities(query, email, "ASSOCIATED_WITH", 0.6)

            # Extract URLs/domains
            domains = re.findall(r'(?:https?://)?(?:www\.)?([a-z0-9-]+\.[a-z]{2,})', text.lower())
            for domain in set(domains):
                if domain not in ("github.com", "google.com", "facebook.com"):
                    self.add_entity(domain, "domain", source=source, confidence=0.5)

            # Extract phones
            phones = re.findall(r'\+?\d[\d\s()-]{6,}\d', text)
            for phone in phones:
                clean = re.sub(r'[^\d+]', '', phone)
                if len(clean) >= 10:
                    e = self.add_entity(clean, "phone", source=source, confidence=0.6)
                    self.link_entities(query, clean, "OWNS", 0.5)

    def _detect_entity_type(self, value: str) -> str:
        import re
        if re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', value):
            return "email"
        if re.match(r'^\+?\d[\d\s().-]{6,}\d$', value):
            return "phone"
        if re.match(r'^(?:\d{1,3}\.){3}\d{1,3}$', value):
            return "ip"
        if re.match(r'^(?:https?://)?(?:www\.)?([a-z0-9-]+\.)+[a-z]{2,}', value, re.I):
            return "domain"
        if " " in value:
            return "person"
        return "username"

    # ─── Timeline Reconstruction ─────────────────
    def _add_timeline_event(self, event_type: str, description: str,
                            source: str = "", timestamp: str = None):
        """Add event to the investigation timeline."""
        event = {
            "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
            "type": event_type,
            "description": description,
            "source": source,
        }
        self._timeline.append(event)

    def get_timeline(self) -> list:
        """Get chronologically sorted investigation timeline."""
        return sorted(self._timeline, key=lambda e: e["timestamp"])

    def add_analyst_note(self, note: str, category: str = "general"):
        """Add an analyst note to the investigation."""
        note_entry = {
            "id": len(self._notes) + 1,
            "text": note,
            "category": category,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._notes.append(note_entry)
        self._add_timeline_event("note_added", f"Note: {note[:100]}",
                                 source="analyst")

    # ─── Pivot / Lead Generation ─────────────────
    def suggest_pivots(self) -> list:
        """Suggest next investigation steps based on discovered entities."""
        pivots = []
        for entity in self._entities:
            etype = entity["type"]
            value = entity["value"]

            if etype == "email":
                pivots.append({
                    "action": "breach_check",
                    "query": value,
                    "reason": f"Check breaches for {value}",
                    "priority": "high",
                })
                pivots.append({
                    "action": "social_discovery",
                    "query": value,
                    "reason": f"Find social accounts linked to {value}",
                    "priority": "medium",
                })
            elif etype == "username":
                pivots.append({
                    "action": "platform_check",
                    "query": value,
                    "reason": f"Check username '{value}' across platforms",
                    "priority": "high",
                })
            elif etype == "phone":
                pivots.append({
                    "action": "phone_lookup",
                    "query": value,
                    "reason": f"Analyze phone number {value}",
                    "priority": "medium",
                })
            elif etype == "domain":
                pivots.append({
                    "action": "domain_analysis",
                    "query": value,
                    "reason": f"Analyze domain {value}",
                    "priority": "medium",
                })
            elif etype == "ip":
                pivots.append({
                    "action": "ip_analysis",
                    "query": value,
                    "reason": f"Analyze IP {value}",
                    "priority": "medium",
                })

        self._pivots = pivots
        return pivots

    # ─── Graph Export ────────────────────────────
    def get_graph_data(self) -> dict:
        """Export graph nodes and edges for visualization."""
        return {
            "nodes": self._graph_nodes,
            "edges": self._graph_edges,
            "node_count": len(self._graph_nodes),
            "edge_count": len(self._graph_edges),
        }

    # ─── Workspace State ─────────────────────────
    def get_workspace_state(self) -> dict:
        """Get complete workspace state for UI rendering."""
        return {
            "case_id": self.case_id,
            "entities": self._entities,
            "entity_count": len(self._entities),
            "evidence": self._evidence,
            "evidence_count": len(self._evidence),
            "timeline": self.get_timeline(),
            "timeline_count": len(self._timeline),
            "notes": self._notes,
            "pivots": self.suggest_pivots(),
            "graph": self.get_graph_data(),
        }

    def _load_case_items(self, repo, case_id: int):
        """Load items from an existing case."""
        try:
            items = repo.get_case_items(case_id)
            for item in items:
                if item.get("item_type") == "evidence":
                    try:
                        evidence = json.loads(item.get("content", "{}"))
                        self._evidence.append(evidence)
                    except Exception:
                        pass
        except Exception:
            pass
