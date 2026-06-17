"""
ONIX — Graph Centrality & Core Influencer Profiling Engine
==========================================================
Analyzes the topological structure of the case entity graph. Applies NetworkX
centrality formulations (Degree, Betweenness, and Eigenvector centralities)
locally. Calculates composite influence scores to rank nodes, identifying and
isolating the central "Core Influencers" (actors driving the target network).
"""
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class GraphCentralityProfiler:
    """Computes network centrality rankings to profile core influencers in target graphs."""

    def __init__(self, case_graph):
        """
        Initialize with a NetworkX Graph instance.
        """
        self.graph = case_graph

    def profile_influencers(self) -> List[Dict[str, Any]]:
        """
        Calculates centralities for all nodes and returns them ranked by composite score.
        
        Returns:
            List of dictionaries containing node names, centrality metrics, and rankings.
        """
        rankings = []
        try:
            import networkx as nx
        except ImportError:
            logger.warning("networkx not installed. Centrality profiling disabled.")
            return rankings

        if not self.graph or self.graph.number_of_nodes() == 0:
            return rankings

        try:
            # 1. Compute Degree Centrality
            deg_centrality = nx.degree_centrality(self.graph)

            # 2. Compute Betweenness Centrality (bridges)
            # Handle trivial single/double node graphs gracefully
            if self.graph.number_of_nodes() >= 3:
                bet_centrality = nx.betweenness_centrality(self.graph)
            else:
                bet_centrality = {node: 0.0 for node in self.graph.nodes()}

            # 3. Compute Eigenvector Centrality (popular nodes connected to popular nodes)
            try:
                eig_centrality = nx.eigenvector_centrality(self.graph, max_iter=500)
            except Exception:
                # Eigenvector centrality might not converge for disconnected components; fallback to degree
                eig_centrality = deg_centrality

            # 4. Compile composite influence scores
            for node in self.graph.nodes():
                d_score = deg_centrality.get(node, 0.0)
                b_score = bet_centrality.get(node, 0.0)
                e_score = eig_centrality.get(node, 0.0)

                # Weighted sum formula: 40% Degree, 40% Betweenness, 20% Eigenvector
                composite_score = (d_score * 0.4) + (b_score * 0.4) + (e_score * 0.2)
                
                # Check degree count
                deg = self.graph.degree(node)

                rankings.append({
                    "node": node,
                    "degree": deg,
                    "degree_centrality": round(d_score, 4),
                    "betweenness_centrality": round(b_score, 4),
                    "eigenvector_centrality": round(e_score, 4),
                    "influence_score": round(composite_score, 4),
                    "influence_pct": round(min(1.0, composite_score) * 100.0, 2)
                })

            # Sort by influence score descending
            rankings.sort(key=lambda x: x["influence_score"], reverse=True)

            # Assign rank index and classify "Core Influencer" status
            for rank, item in enumerate(rankings, start=1):
                item["rank"] = rank
                # Classify top 15% nodes (or at least the top 1 node if graph is small) as Core Influencer
                threshold_index = max(1, int(len(rankings) * 0.15))
                item["is_core_influencer"] = rank <= threshold_index

        except Exception as e:
            logger.exception("Centrality profiling execution failed: %s", e)

        return rankings
