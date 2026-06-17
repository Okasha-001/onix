import hashlib
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class MediaDeduplicator:
    @staticmethod
    def compute_file_sha256(filepath: str) -> Optional[str]:
        if not filepath or not os.path.exists(filepath):
            return None
        try:
            sha256_hash = hashlib.sha256()
            with open(filepath, "rb") as f:
                for byte_block in iter(lambda: f.read(65536), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            logger.error("Failed to compute file SHA-256 hash: %s", e)
        return None

    @staticmethod
    def ingest_with_fusion(case_id: int, title: str, description: str,
                           evidence_type: str, source_platform: str,
                           source_url: str, filepath: str, db_repo: Any) -> Dict[str, Any]:
        sha256 = MediaDeduplicator.compute_file_sha256(filepath)
        if not sha256:
            payload = f"{title}_{evidence_type}_{source_platform}_{source_url}"
            sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()

        try:
            cards = db_repo.get_evidence_cards(case_id=case_id)
            for card in cards:
                if card.get("sha256") == sha256:
                    from core.evidence.provenance_engine import ProvenanceEngine
                    ProvenanceEngine(case_id=case_id).fuse(card["uuid"], source_platform, source_url)
                    return {
                        "id": card["id"],
                        "uuid": card["uuid"],
                        "sha256": sha256,
                        "fused": True,
                        "message": "Media duplicate merged through provenance fusion.",
                    }
        except Exception as e:
            logger.error("Deduplication lookup failed: %s", e)

        raw_payload = {
            "filepath": filepath,
            "fused_platforms": [source_platform],
            "fused_urls": [source_url],
            "static_id": None,
        }

        from core.evidence.provenance_engine import ProvenanceEngine
        card = ProvenanceEngine(case_id=case_id).ingest_media(
            title=title,
            description=description,
            evidence_type=evidence_type,
            source_platform=source_platform,
            source_url=source_url,
            raw_data=raw_payload,
            sha256=sha256,
        )

        return {
            "id": card["id"],
            "uuid": card["uuid"],
            "sha256": sha256,
            "fused": False,
            "message": "New media evidence ingested through provenance.",
        }
