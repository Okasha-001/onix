"""
ONIX — Graph Neural Network (GNN) Predictive Engine
Provides predictive intelligence by analyzing graph structures
to identify hidden links, missing entities, and structural holes.
"""
import math
from typing import Optional, List, Dict


class GNNEngine:
    """
    Predictive Link Engine using GNN-inspired heuristics.
    Calculates connection probabilities, centrality, and community structures
    to predict where a target's digital footprint will appear next.
    """

    def __init__(self):
        self._nodes = {}
        self._edges = []
        self._adj_list = {}

    def load_graph(self, nodes: List[Dict], edges: List[Dict]):
        """Load network data into the engine."""
        self._nodes = {n["id"]: n for n in nodes}
        self._edges = edges
        self._adj_list = {n["id"]: set() for n in nodes}
        
        for edge in edges:
            u, v = edge.get("source"), edge.get("target")
            if u in self._adj_list and v in self._adj_list:
                self._adj_list[u].add(v)
                self._adj_list[v].add(u)

    def predict_links(self, target_node: str, top_k: int = 5) -> List[Dict]:
        """
        Predict hidden or future connections using structural similarity.
        Applies Adamic-Adar index, which gives higher weight to shared
        connections that are rare/exclusive.
        """
        if target_node not in self._adj_list:
            return []

        target_neighbors = self._adj_list[target_node]
        scores = []

        for candidate, neighbors in self._adj_list.items():
            if candidate == target_node or candidate in target_neighbors:
                continue  # Skip self and existing connections

            # Find common neighbors
            common = target_neighbors.intersection(neighbors)
            if not common:
                continue

            # Adamic-Adar Score: Sum( 1 / log(degree(u)) ) for u in common
            score = 0.0
            for u in common:
                degree = len(self._adj_list[u])
                if degree > 1:
                    score += 1.0 / math.log(degree)
                else:
                    score += 1.0

            # Normalize to a percentage-like probability
            probability = min(99.0, (score / (score + 1.5)) * 100)

            if probability > 15:  # Only suggest plausible links
                scores.append({
                    "node": candidate,
                    "type": self._nodes[candidate].get("type", "unknown"),
                    "probability": round(probability, 1),
                    "common_neighbors": list(common)[:3],
                    "reason": f"Shares {len(common)} rare connections",
                })

        scores.sort(key=lambda x: x["probability"], reverse=True)
        return scores[:top_k]

    def detect_communities(self) -> List[List[str]]:
        """
        Identify isolated cells or subgroups within the network
        using a simplified Label Propagation Algorithm (LPA).
        """
        labels = {node: node for node in self._nodes}
        
        for _ in range(5):  # 5 iterations
            for node, neighbors in self._adj_list.items():
                if not neighbors:
                    continue
                # Find most common label among neighbors
                neighbor_labels = [labels[n] for n in neighbors]
                most_common = max(set(neighbor_labels), key=neighbor_labels.count)
                labels[node] = most_common

        communities = {}
        for node, label in labels.items():
            communities.setdefault(label, []).append(node)

        return sorted(list(communities.values()), key=len, reverse=True)

    def calculate_influence(self) -> Dict[str, float]:
        """
        Identify the most influential nodes (gatekeepers) using
        Degree Centrality and PageRank approximation.
        """
        ranks = {node: 1.0 for node in self._nodes}
        damping = 0.85
        
        for _ in range(10):
            new_ranks = {}
            for node in self._nodes:
                rank_sum = 0.0
                for neighbor in self._adj_list[node]:
                    neighbor_degree = len(self._adj_list[neighbor])
                    if neighbor_degree > 0:
                        rank_sum += ranks[neighbor] / neighbor_degree
                new_ranks[node] = (1 - damping) + damping * rank_sum
            ranks = new_ranks

        # Normalize to 0-100 score
        max_rank = max(ranks.values()) if ranks else 1.0
        return {k: round((v / max_rank) * 100, 1) for k, v in ranks.items()}

    def generate_intelligence_report(self, target_node: str) -> Dict:
        """Generate a complete GNN intelligence overview."""
        return {
            "predicted_links": self.predict_links(target_node),
            "communities": self.detect_communities(),
            "influence_scores": self.calculate_influence(),
        }
