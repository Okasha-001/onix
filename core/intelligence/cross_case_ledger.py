"""
ONIX — Cross-Case Intelligence Ledger
======================================
Allows cross-referencing and correlating evidence across distinct cases.
When a new piece of evidence is added to Case A, this ledger scans all other cases
in the database (Case B, C, etc.) to discover overlaps (e.g. matching username, 
similar email, exact GPS coordinates). It triggers warnings in the Runtime Console
if historical correlation paths are discovered.
"""
import logging
from typing import Dict, Any, List

from core.db.repository import Repository

logger = logging.getLogger(__name__)

class CrossCaseLedger:
    """Scans and matches evidence cross-case to build a cumulative knowledge base."""

    def __init__(self, current_case_id: int):
        self.current_case_id = current_case_id
        self.repo = Repository()

    def check_overlap(self, new_card: dict) -> List[Dict[str, Any]]:
        """
        Check if the new evidence card matches any data in historical cases.
        
        Args:
            new_card: Dict representing the newly ingested evidence card.
            
        Returns:
            List of matching records from other cases.
        """
        overlaps = []
        try:
            new_title = new_card.get("title", "").lower().strip()
            new_platform = new_card.get("source_platform", "").lower().strip()
            
            raw = new_card.get("raw_data") or {}
            new_username = str(raw.get("username", "")).lower().strip()
            new_lat = raw.get("latitude") or raw.get("lat")
            new_lng = raw.get("longitude") or raw.get("lng")

            # Skip checking if there's no unique identifier
            if not new_title and not new_username and new_lat is None:
                return overlaps

            # 1. Fetch all cases in the database
            all_cases = self.repo.get_investigation_cases()
            other_cases = [c for c in all_cases if c["id"] != self.current_case_id]

            for case in other_cases:
                case_id = case["id"]
                # Fetch all cards for this other case
                other_cards = self.repo.get_evidence_cards(case_id=case_id)
                
                for oc in other_cards:
                    match_found = False
                    reason = ""
                    
                    oc_raw = oc.get("raw_data") or {}
                    oc_username = str(oc_raw.get("username", "")).lower().strip()
                    oc_lat = oc_raw.get("latitude") or oc_raw.get("lat")
                    oc_lng = oc_raw.get("longitude") or oc_raw.get("lng")
                    
                    # Match by Username
                    if new_username and oc_username and new_username == oc_username:
                        match_found = True
                        reason = f"Identical username match: '{oc_username}' on {oc.get('source_platform')}"
                    
                    # Match by Exact Coordinates
                    elif (new_lat is not None and oc_lat is not None and 
                          abs(float(new_lat) - float(oc_lat)) < 0.001 and 
                          abs(float(new_lng) - float(oc_lng)) < 0.001):
                        match_found = True
                        reason = f"Matching coordinates (within ~100m): {new_lat:.4f}, {new_lng:.4f}"

                    # Match by Title
                    elif new_title and len(new_title) > 5 and new_title == oc.get("title", "").lower().strip():
                        match_found = True
                        reason = f"Identical evidence title: '{oc.get('title')}'"

                    if match_found:
                        overlaps.append({
                            "case_id": case_id,
                            "case_title": case["title"],
                            "matched_evidence_uuid": oc["uuid"],
                            "matched_evidence_title": oc["title"],
                            "reason": reason,
                            "msg": f"🌐 CROSS-CASE MATCH: Indicator already present in historical '{case['title']}' (Case #{case_id}) -> {reason}"
                        })

        except Exception as e:
            logger.exception("Error checking cross-case overlap: %s", e)

        return overlaps
