"""
ONIX — Graph Renderer
Render NetworkX graphs to interactive HTML using pyvis.

Layer rule: core never imports ui, so the palette is declared here as plain
constants (kept in sync with the ONIX theme).
"""


class Colors:
    """Theme constants mirrored from ui.styles.colors (core stays Qt/ui-free)."""
    GRAPH_PERSON = "#3B82F6"
    GRAPH_PLATFORM = "#56C7FA"
    GRAPH_LOCATION = "#3FB950"
    GRAPH_ORG = "#E3B341"
    GRAPH_INTEREST = "#8B5CF6"
    GRAPH_EDGE = "#2A3441"
    BG_DARK = "#0D1117"
    TEXT_PRIMARY = "#E8EDF4"


class GraphRenderer:
    NODE_COLORS = {
        "person": Colors.GRAPH_PERSON,
        "platform": Colors.GRAPH_PLATFORM,
        "location": Colors.GRAPH_LOCATION,
        "organization": Colors.GRAPH_ORG,
        "interest": Colors.GRAPH_INTEREST,
        "other": "#94a3b8",
    }

    NODE_SHAPES = {
        "person": "dot",
        "platform": "diamond",
        "location": "triangle",
        "organization": "square",
        "interest": "star",
    }

    def render(self, graph, height="600px") -> str:
        try:
            from pyvis.network import Network
            net = Network(height=height, width="100%", bgcolor=Colors.BG_DARK, font_color=Colors.TEXT_PRIMARY, cdn_resources="remote")
            net.barnes_hut(gravity=-8000, central_gravity=0.3, spring_length=200)

            for node, data in graph.nodes(data=True):
                node_type = data.get("node_type", "other")
                color = self.NODE_COLORS.get(node_type, "#94a3b8")
                shape = self.NODE_SHAPES.get(node_type, "dot")
                net.add_node(
                    node, label=node, color=color, shape=shape,
                    size=25, title=f"{node} ({node_type})",
                    font={"color": Colors.TEXT_PRIMARY, "size": 12},
                )

            for u, v, data in graph.edges(data=True):
                relation = data.get("relation", "")
                weight = data.get("weight", 1)
                net.add_edge(u, v, title=relation, width=weight, color=Colors.GRAPH_EDGE)

            html = net.generate_html()
            # Fix for embedding in QWebEngineView
            html = html.replace('width="100%"', 'width="100%" style="border:none;"')
            return html
        except ImportError:
            return self._fallback_html(graph)

    def _fallback_html(self, graph) -> str:
        nodes = list(graph.nodes())
        edges = list(graph.edges())
        return f"""
        <html><body style="background:{Colors.BG_DARK};color:{Colors.TEXT_PRIMARY};
        font-family:'Segoe UI';display:flex;justify-content:center;align-items:center;height:100vh;">
        <div style="text-align:center;">
            <h2>Graph: {len(nodes)} nodes, {len(edges)} edges</h2>
            <p>Install pyvis for interactive visualization: pip install pyvis</p>
            <p style="color:{Colors.TEXT_MUTED}">Nodes: {', '.join(nodes[:20])}</p>
        </div></body></html>
        """
