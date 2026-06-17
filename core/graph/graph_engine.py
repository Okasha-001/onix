"""
ONIX — Graph Engine
Build relationship graphs using NetworkX
"""
import networkx as nx


class GraphEngine:
    def __init__(self):
        self.graph = nx.Graph()

    def build_from_analysis(self, analysis: dict, results: list[dict] = None):
        self.graph.clear()

        # Add entities as nodes
        for entity in analysis.get("entities", []):
            self.graph.add_node(
                entity["text"],
                node_type=entity["category"],
                label=entity["label"],
            )

        # Connect entities that co-occur
        entities = analysis.get("entities", [])
        for i, e1 in enumerate(entities):
            for e2 in entities[i+1:]:
                if e1["category"] != e2["category"]:
                    self.graph.add_edge(
                        e1["text"], e2["text"],
                        relation="co_occurrence",
                        weight=1,
                    )

        # Add platform connections from results
        if results:
            found = [r for r in results if r.get("status") == "found"]
            for r in found:
                source = r.get("source", "")
                if source:
                    self.graph.add_node(source, node_type="platform")
                    # Connect platforms to people
                    for person in analysis.get("people", []):
                        self.graph.add_edge(
                            person, source,
                            relation="has_account",
                            weight=2,
                        )

        # Add interests
        for interest in analysis.get("interests", []):
            self.graph.add_node(interest, node_type="interest")
            for person in analysis.get("people", []):
                self.graph.add_edge(
                    person, interest,
                    relation="interested_in",
                    weight=1,
                )

    def get_central_nodes(self, top_n: int = 10) -> list[tuple]:
        if not self.graph.nodes():
            return []
        try:
            centrality = nx.eigenvector_centrality(self.graph, weight="weight", max_iter=500)
        except Exception:
            centrality = nx.degree_centrality(self.graph)
        return sorted(centrality.items(), key=lambda x: -x[1])[:top_n]

    def get_stats(self) -> dict:
        return {
            "nodes": self.graph.number_of_nodes(),
            "edges": self.graph.number_of_edges(),
            "components": nx.number_connected_components(self.graph) if self.graph.nodes() else 0,
        }
