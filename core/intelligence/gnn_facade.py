"""
Unified GNN facade — PyTorch Geometric when available, heuristics otherwise (Phase 2).
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class GNNEngineFacade:
    def predict_links(self, nodes: list[dict], edges: list[dict], target_node: str, top_k: int = 5) -> list[dict]:
        try:
            from core.intelligence.gnn_engine import GNNEngine

            engine = GNNEngine()
            engine.load_graph(nodes, edges)
            return engine.predict_links(target_node, top_k=top_k)
        except Exception as exc:
            logger.debug("Heuristic GNN fallback: %s", exc)
            return []

    def detect_fraud_rings(self, nx_graph) -> dict[str, Any]:
        try:
            from core.ai.gnn_engine import GNNEngine as PyGGNNEngine

            result = PyGGNNEngine().detect_fraud_rings(nx_graph)
            if result and not result.get("error"):
                return result
        except Exception as exc:
            logger.info("PyG fraud detection unavailable: %s", exc)

        try:
            import networkx as nx
            from core.intelligence.gnn_engine import GNNEngine

            nodes = [{"id": n, "type": d.get("node_type", "entity")} for n, d in nx_graph.nodes(data=True)]
            edge_list = [{"source": u, "target": v} for u, v in nx_graph.edges()]
            engine = GNNEngine()
            engine.load_graph(nodes, edge_list)
            hubs = engine.detect_communities()
            anomalous = []
            for community in hubs[:3]:
                if len(community) >= 4:
                    for node in community:
                        anomalous.append({
                            "node_id": node,
                            "fraud_probability": min(0.85, 0.4 + len(community) * 0.05),
                            "risk_level": "MEDIUM",
                            "method": "heuristic_community",
                        })
            return {"anomalous_nodes": anomalous[:20], "method": "heuristic_fallback"}
        except Exception as exc2:
            return {"anomalous_nodes": [], "error": str(exc2), "method": "unavailable"}
