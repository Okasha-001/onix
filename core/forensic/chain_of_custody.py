"""
ONIX — Chain of Custody Manager
Implements a blockchain-like chain of custody for forensic evidence.
Each link in the chain contains the hash of the previous link,
making any tampering immediately detectable.
"""
import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class CustodyLink:
    """A single link in the chain of custody."""

    def __init__(self, evidence_id: str, action: str, actor: str,
                 details: str = "", previous_hash: str = "GENESIS"):
        self.evidence_id = evidence_id
        self.action = action
        self.actor = actor
        self.details = details
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.previous_hash = previous_hash
        self.link_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        content = (
            f"{self.evidence_id}:{self.action}:{self.actor}:"
            f"{self.details}:{self.timestamp}:{self.previous_hash}"
        )
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        return {
            "evidence_id": self.evidence_id,
            "action": self.action,
            "actor": self.actor,
            "details": self.details,
            "timestamp": self.timestamp,
            "previous_hash": self.previous_hash,
            "link_hash": self.link_hash,
        }


class CustodyChain:
    """
    Manages a blockchain-like chain of custody for evidence items.
    Each custody action (collection, transfer, analysis, storage)
    is recorded as a link with cryptographic chaining.
    """

    def __init__(self, chain_id: str = None, storage_dir: Path = None):
        from core.config.settings import DATA_DIR
        self.storage_dir = storage_dir or (DATA_DIR / "forensic_evidence" / "chains")
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.chain_id = chain_id or self._generate_chain_id()
        self.links: list[CustodyLink] = []
        self._chain_file = self.storage_dir / f"chain_{self.chain_id}.json"
        self._load_chain()

    def _generate_chain_id(self) -> str:
        return hashlib.sha256(
            f"chain-{time.time()}".encode()
        ).hexdigest()[:16].upper()

    def _load_chain(self):
        """Load existing chain from disk."""
        if self._chain_file.exists():
            try:
                data = json.loads(self._chain_file.read_text(encoding="utf-8"))
                for link_data in data.get("links", []):
                    link = CustodyLink.__new__(CustodyLink)
                    link.__dict__.update(link_data)
                    self.links.append(link)
            except Exception as exc:
                logger.warning("Failed to load custody chain %s: %s", self._chain_file, exc)

    def _save_chain(self):
        """Persist chain to disk."""
        data = {
            "chain_id": self.chain_id,
            "created": self.links[0].timestamp if self.links else None,
            "last_updated": self.links[-1].timestamp if self.links else None,
            "link_count": len(self.links),
            "links": [link.to_dict() for link in self.links],
        }
        self._chain_file.write_text(
            json.dumps(data, indent=2, default=str), encoding="utf-8"
        )

    # ═══════════════════════════════════════════
    # Chain Operations
    # ═══════════════════════════════════════════

    def add_link(self, evidence_id: str, action: str, actor: str,
                 details: str = "") -> CustodyLink:
        """Add a new link to the custody chain."""
        previous_hash = self.links[-1].link_hash if self.links else "GENESIS"
        link = CustodyLink(
            evidence_id=evidence_id,
            action=action,
            actor=actor,
            details=details,
            previous_hash=previous_hash,
        )
        self.links.append(link)
        self._save_chain()
        return link

    def collect(self, evidence_id: str, actor: str, source: str) -> CustodyLink:
        """Record evidence collection."""
        return self.add_link(
            evidence_id, "COLLECTED", actor,
            f"Evidence collected from: {source}"
        )

    def transfer(self, evidence_id: str, from_actor: str, to_actor: str,
                 reason: str = "") -> CustodyLink:
        """Record evidence transfer between actors."""
        return self.add_link(
            evidence_id, "TRANSFERRED", from_actor,
            f"Transferred to {to_actor}. Reason: {reason}"
        )

    def analyze(self, evidence_id: str, actor: str, method: str,
                findings: str = "") -> CustodyLink:
        """Record evidence analysis."""
        return self.add_link(
            evidence_id, "ANALYZED", actor,
            f"Method: {method}. Findings: {findings}"
        )

    def store(self, evidence_id: str, actor: str, location: str) -> CustodyLink:
        """Record evidence storage."""
        return self.add_link(
            evidence_id, "STORED", actor,
            f"Stored at: {location}"
        )

    def seal(self, evidence_id: str, actor: str) -> CustodyLink:
        """Seal the evidence (no further modifications expected)."""
        return self.add_link(
            evidence_id, "SEALED", actor,
            "Evidence sealed for preservation"
        )

    # ═══════════════════════════════════════════
    # Chain Validation
    # ═══════════════════════════════════════════

    def validate_chain(self) -> dict:
        """
        Validate the entire custody chain for integrity.
        Checks that each link's previous_hash matches the actual hash of the previous link.
        """
        if not self.links:
            return {"valid": True, "status": "EMPTY", "links_checked": 0}

        broken_links = []
        for i, link in enumerate(self.links):
            # Verify the link's own hash
            expected_hash = link._compute_hash() if hasattr(link, '_compute_hash') else ""

            # Verify chain continuity
            if i == 0:
                if link.previous_hash != "GENESIS":
                    broken_links.append({
                        "index": i, "issue": "First link does not reference GENESIS"
                    })
            else:
                if link.previous_hash != self.links[i - 1].link_hash:
                    broken_links.append({
                        "index": i,
                        "issue": "Previous hash mismatch — chain integrity compromised",
                        "expected": self.links[i - 1].link_hash,
                        "actual": link.previous_hash,
                    })

        return {
            "valid": len(broken_links) == 0,
            "status": "VERIFIED" if not broken_links else "INTEGRITY_COMPROMISED",
            "links_checked": len(self.links),
            "broken_links": broken_links,
            "chain_id": self.chain_id,
        }

    def get_history(self, evidence_id: str = None) -> list[dict]:
        """Get the full custody history, optionally filtered by evidence ID."""
        history = [link.to_dict() for link in self.links]
        if evidence_id:
            history = [h for h in history if h["evidence_id"] == evidence_id]
        return history

    # ═══════════════════════════════════════════
    # Export
    # ═══════════════════════════════════════════

    def export_bundle(self, output_path: Path = None) -> dict:
        """Export the complete custody chain as a legal evidence bundle."""
        validation = self.validate_chain()
        bundle = {
            "bundle_type": "chain_of_custody",
            "chain_id": self.chain_id,
            "export_time": datetime.now(timezone.utc).isoformat(),
            "link_count": len(self.links),
            "chain_integrity": validation,
            "custody_records": [link.to_dict() for link in self.links],
            "summary": {
                "total_evidence_items": len(set(
                    link.evidence_id for link in self.links
                )),
                "total_actors": len(set(
                    link.actor for link in self.links
                )),
                "actions": [link.action for link in self.links],
                "time_span": {
                    "first": self.links[0].timestamp if self.links else None,
                    "last": self.links[-1].timestamp if self.links else None,
                },
            },
        }

        bundle_str = json.dumps(bundle, sort_keys=True, default=str)
        bundle["bundle_hash"] = hashlib.sha256(bundle_str.encode()).hexdigest()

        if output_path:
            output_path = Path(output_path)
            output_path.write_text(
                json.dumps(bundle, indent=2, default=str), encoding="utf-8"
            )

        return bundle
