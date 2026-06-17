"""
ONIX — Predictive Network Link Analytics Engine
================================================
Analyzes the topological structure of the investigation's NetworkX graph.
Finds non-adjacent nodes, computes mathematical proximity indices (Jaccard Coefficient
and Resource Allocation Index), and predicts high-probability hidden links
to proactively guide investigators to blind spots.
"""
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class PredictiveLinkAnalyzer:
    """Predicts missing relations and hidden links using graph theory algorithms on NetworkX."""

    def __init__(self, case_graph):
        """
        Initialize with a NetworkX Graph instance.
        
        Args:
            case_graph: networkx.Graph object representing the case entity network.
        """
        self.graph = case_graph

    def predict_links(self, threshold: float = 0.5) -> List[Dict[str, Any]]:
        """
        Scan all non-adjacent nodes in the graph, compute proximity indices,
        and return predictions above the threshold.
        
        Returns:
            List of dictionaries containing predictions, similarity scores, and justifications.
        """
        predictions = []
        try:
            import networkx as nx
        except ImportError:
            logger.warning("networkx not installed. Link predictions disabled.")
            return predictions

        if not self.graph or self.graph.number_of_nodes() < 3:
            return predictions

        try:
            # 1. Get all pairs of non-adjacent nodes
            non_edges = list(nx.non_edges(self.graph))
            if not non_edges:
                return predictions

            # 2. Compute Jaccard Coefficients
            jaccard_preds = list(nx.jaccard_coefficient(self.graph, non_edges))
            jaccard_map = {(u, v): score for u, v, score in jaccard_preds}

            # 3. Compute Resource Allocation Indices (RA)
            # Deals with the strength of mutual neighbors (hubs give less weight, scarce ones give more)
            ra_preds = list(nx.resource_allocation_index(self.graph, non_edges))
            ra_map = {(u, v): score for u, v, score in ra_preds}

            for u, v in non_edges:
                j_score = jaccard_map.get((u, v), 0.0)
                ra_score = ra_map.get((u, v), 0.0)
                
                # Composite score
                combined_score = (j_score * 0.7) + (min(1.0, ra_score) * 0.3)
                
                # Check threshold
                if combined_score >= threshold:
                    # Find mutual neighbors
                    neighbors_u = set(self.graph.neighbors(u))
                    neighbors_v = set(self.graph.neighbors(v))
                    mutuals = list(neighbors_u.intersection(neighbors_v))
                    
                    predictions.append({
                        "node_a": u,
                        "node_b": v,
                        "jaccard_score": round(j_score, 4),
                        "resource_allocation_score": round(ra_score, 4),
                        "confidence_pct": round(combined_score * 100.0, 2),
                        "mutual_neighbors": mutuals,
                        "reason": (
                            f"High structural proximity: '{u}' and '{v}' share {len(mutuals)} mutual connection(s) "
                            f"(including {', '.join(str(m) for m in mutuals[:3])}). "
                            f"Jaccard coefficient is {j_score:.2f}."
                        )
                    })

            # Sort by confidence descending
            predictions.sort(key=lambda x: x["confidence_pct"], reverse=True)

        except Exception as e:
            logger.exception("Link prediction computation failed: %s", e)

        return predictions
