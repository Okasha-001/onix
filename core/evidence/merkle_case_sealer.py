import hashlib
import json
import uuid
from typing import Any, Dict, List, Optional


class MerkleCaseSealer:
    @staticmethod
    def compute_sha256(data: str) -> str:
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    @staticmethod
    def _leaf_payload(card: Dict[str, Any]) -> str:
        return json.dumps({
            "uuid": card.get("uuid"),
            "title": card.get("title"),
            "description": card.get("description"),
            "sha256": card.get("sha256"),
        }, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def build_merkle_tree(evidence_cards: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not evidence_cards:
            return {"root": None, "levels": [], "leaves": []}
        leaves = []
        for index, card in enumerate(evidence_cards):
            leaf_hash = MerkleCaseSealer.compute_sha256(MerkleCaseSealer._leaf_payload(card))
            leaves.append({
                "level": 0,
                "index": index,
                "hash": leaf_hash,
                "left": None,
                "right": None,
                "evidence_uuid": card.get("uuid"),
            })
        leaves.sort(key=lambda item: item["hash"])
        levels = [leaves]
        current = leaves
        level_number = 1
        while len(current) > 1:
            next_level = []
            for index in range(0, len(current), 2):
                left = current[index]
                right = current[index + 1] if index + 1 < len(current) else current[index]
                node_hash = MerkleCaseSealer.compute_sha256(left["hash"] + right["hash"])
                next_level.append({
                    "level": level_number,
                    "index": len(next_level),
                    "hash": node_hash,
                    "left": left["hash"],
                    "right": right["hash"],
                    "evidence_uuid": None,
                })
            levels.append(next_level)
            current = next_level
            level_number += 1
        return {"root": levels[-1][0]["hash"], "levels": levels, "leaves": leaves}

    @staticmethod
    def build_merkle_root(evidence_cards: List[Dict[str, Any]]) -> Optional[str]:
        return MerkleCaseSealer.build_merkle_tree(evidence_cards)["root"]

    @staticmethod
    def verify_case_tree(evidence_cards: List[Dict[str, Any]], expected_root: str) -> bool:
        if not expected_root:
            return False
        return MerkleCaseSealer.build_merkle_root(evidence_cards) == expected_root

    @staticmethod
    def proof_for_artifact(evidence_cards: List[Dict[str, Any]], evidence_uuid: str) -> list[dict]:
        tree = MerkleCaseSealer.build_merkle_tree(evidence_cards)
        if not tree["levels"]:
            return []
        leaf = next((node for node in tree["leaves"] if node["evidence_uuid"] == evidence_uuid), None)
        if not leaf:
            return []
        proof = []
        current_hash = leaf["hash"]
        for level in tree["levels"][:-1]:
            index = next((idx for idx, node in enumerate(level) if node["hash"] == current_hash), None)
            if index is None:
                return []
            sibling_index = index + 1 if index % 2 == 0 else index - 1
            if sibling_index >= len(level):
                sibling_index = index
            sibling = level[sibling_index]
            proof.append({
                "hash": sibling["hash"],
                "side": "right" if index % 2 == 0 else "left",
            })
            pair_start = index - (index % 2)
            left = level[pair_start]
            right = level[pair_start + 1] if pair_start + 1 < len(level) else left
            current_hash = MerkleCaseSealer.compute_sha256(left["hash"] + right["hash"])
        return proof

    @staticmethod
    def verify_artifact(leaf_hash: str, proof: list[dict], expected_root: str) -> bool:
        current = leaf_hash
        for step in proof:
            sibling = step["hash"]
            if step.get("side") == "left":
                current = MerkleCaseSealer.compute_sha256(sibling + current)
            else:
                current = MerkleCaseSealer.compute_sha256(current + sibling)
        return current == expected_root

    @staticmethod
    def cache_tree_nodes(session, evidence_card_id: int, evidence_cards: List[Dict[str, Any]], changed_by: str = "system") -> str | None:
        from core.db.models import EvidenceVersionDB
        tree = MerkleCaseSealer.build_merkle_tree(evidence_cards)
        root = tree["root"]
        if not root:
            return None
        version = 1
        for level in tree["levels"]:
            for node in level:
                session.add(EvidenceVersionDB(
                    uuid=str(uuid.uuid4()),
                    evidence_card_id=evidence_card_id,
                    version_number=version,
                    change_description=f"merkle_node:{node['level']}:{node['index']}",
                    previous_data_json=json.dumps({"left": node["left"], "right": node["right"]}, sort_keys=True),
                    new_data_json=json.dumps(node, sort_keys=True),
                    changed_by=changed_by,
                    sha256_before=node["left"],
                    sha256_after=node["hash"],
                ))
                version += 1
        return root
