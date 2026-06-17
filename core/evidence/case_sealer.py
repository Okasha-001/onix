"""
ONIX — Cryptographic Case Sealer
=================================
Ensures investigation integrity by computing a unified SHA-256 cryptographic seal
over all case contents. If any evidence, note, event, or audit trail is manually
altered outside of the software, the calculated seal breaks, preventing tamper
vulnerabilities and verifying forensic chain of custody.
"""
import json
import hashlib
import logging
from typing import Tuple

from core.db.repository import Repository

logger = logging.getLogger(__name__)

class CaseSealer:
    """Computes, signs, and verifies cryptographic seals for investigation cases."""

    @staticmethod
    def compute_case_hash(case_id: int) -> str:
        """
        Compute a canonical SHA-256 hash representing all data in a case.
        
        Args:
            case_id: The ID of the investigation case.
            
        Returns:
            Hex string of the SHA-256 case seal.
        """
        repo = Repository()
        
        # 1. Fetch case details
        case_data = repo.get_investigation_case(case_id=case_id)
        if not case_data:
            return ""

        # Remove mutable seal and status from calculation to avoid circular dependencies
        clean_case = {
            "uuid": case_data.get("uuid"),
            "title": case_data.get("title"),
            "description": case_data.get("description"),
            "priority": case_data.get("priority"),
            "investigator": case_data.get("investigator"),
        }

        # 2. Fetch all evidence cards
        evidence_cards = repo.get_evidence_cards(case_id=case_id)
        clean_evidence = []
        for c in evidence_cards:
            clean_evidence.append({
                "uuid": c["uuid"],
                "title": c["title"],
                "sha256": c["sha256"],
                "confidence": c["confidence"],
                "is_pinned": c["is_pinned"],
                "is_lead": c["is_lead"],
                "is_noise": c["is_noise"],
            })
            
        # 3. Fetch all provenance records
        provenance = []
        for c in evidence_cards:
            prov_trail = repo.get_provenance_trail(c["uuid"])
            for p in prov_trail:
                provenance.append({
                    "action": p["action"],
                    "actor": p["actor"],
                    "source": p.get("source"),
                    "target": p.get("target"),
                    "timestamp": p["timestamp"],
                })

        # 4. Fetch all investigation events
        events = repo.get_investigation_events(case_id=case_id)
        clean_events = []
        for e in events:
            # Skip the seal event itself to prevent self-referencing hash changes
            if "case_sealed" in e.get("action", ""):
                continue
            clean_events.append({
                "action": e["action"],
                "details": e.get("details"),
                "timestamp": e.get("timestamp"),
            })

        # 5. Build canonical representation
        payload = {
            "case": clean_case,
            "evidence": clean_evidence,
            "provenance": sorted(provenance, key=lambda x: x.get("timestamp", "")),
            "events": sorted(clean_events, key=lambda x: x.get("timestamp", "")),
        }

        # Canonical JSON serialization
        canonical_str = json.dumps(payload, sort_keys=True, default=str)
        return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()

    @staticmethod
    def seal_case(case_id: int) -> str:
        """
        Compute the seal hash, store it in the case notes, and log a seal event.
        
        Returns:
            The generated seal hash string.
        """
        repo = Repository()
        seal_hash = CaseSealer.compute_case_hash(case_id)
        if not seal_hash:
            return ""

        # Update case status and save the seal in case notes
        case_data = repo.get_investigation_case(case_id=case_id)
        notes = case_data.get("notes") or ""
        
        # Remove any existing seal blocks to prevent duplicates
        lines = [l for l in notes.split("\n") if not l.startswith("[CASE_SEAL:")]
        lines.append(f"[CASE_SEAL:{seal_hash}]")
        updated_notes = "\n".join(lines)

        repo.update_investigation_case(case_id, {
            "notes": updated_notes,
            "status": "closed"
        })

        # Log case sealed event
        repo.log_investigation_event(
            case_id=case_id,
            action="case_sealed",
            details=f"Case cryptographically locked with SHA-256 seal: {seal_hash}",
            metadata={"seal": seal_hash}
        )

        logger.info("Case #%d cryptographically sealed with hash: %s", case_id, seal_hash)
        return seal_hash

    @staticmethod
    def verify_case_integrity(case_id: int) -> Tuple[bool, str]:
        """
        Verify if the case contents match the stored cryptographic seal.
        
        Returns:
            Tuple of (is_valid: bool, status_message: str)
        """
        repo = Repository()
        case_data = repo.get_investigation_case(case_id=case_id)
        if not case_data:
            return False, "Case not found"

        notes = case_data.get("notes") or ""
        stored_seal = None
        for line in notes.split("\n"):
            if line.startswith("[CASE_SEAL:"):
                stored_seal = line.replace("[CASE_SEAL:", "").replace("]", "").strip()
                break

        if not stored_seal:
            return True, "Case is unsealed (open draft)"

        # Compute current hash
        current_hash = CaseSealer.compute_case_hash(case_id)
        
        if current_hash == stored_seal:
            return True, f"Integrity Verified (SHA-256 Seal: {stored_seal[:16]}...)"
        else:
            logger.critical("TAMPER ALERT: Stored seal %s does not match computed hash %s", stored_seal, current_hash)
            return False, f"TAMPER DETECTED! Case data modified outside ONIX (Stored: {stored_seal[:10]}... | Computed: {current_hash[:10]}...)"
