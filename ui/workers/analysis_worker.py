"""
ONIX — Analysis Worker (Background Thread)
Runs AI analysis in background to keep UI responsive.
Generates graph and map even when NLP libraries are unavailable.
"""
import json
import re
from PyQt6.QtCore import QObject, pyqtSignal
from core.dispatcher.task_dispatcher import TaskDispatcher, TaskPriority, TaskType


class AnalysisWorker(QObject):
    """Background worker for AI analysis of search results."""

    finished = pyqtSignal(dict)
    progress = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, results: list, query: str = "", parent=None):
        super().__init__(parent)
        self._results = results
        self._query = query

    def start(self):
        TaskDispatcher.instance().submit(
            callable=self.run,
            task_type=TaskType.ANALYSIS,
            priority=TaskPriority.HIGH,
            name="result_analysis",
            retryable=False,
        )

    def run(self):
        try:
            analysis = {}

            # ── Step 1: NLP Analysis (graceful fallback) ──
            self.progress.emit("Running NLP analysis...")
            combined_text = self._extract_text()

            try:
                from core.ai.analyzer import AIAnalyzer
                analyzer = AIAnalyzer()
                analysis = analyzer.analyze(combined_text, self._results, query=self._query)
            except Exception as e:
                # Fallback: build analysis without NLP
                print(f"NLP analysis fallback: {e}")
                analysis = self._fallback_analysis(combined_text)

            # ── Step 2: Enrich with result-based data ──
            self.progress.emit("Enriching data from search results...")
            self._enrich_from_results(analysis)

            if self._query and "@" in self._query:
                try:
                    from core.engine.identity_resolution import IdentityResolutionEngine
                    analysis["identity_resolution"] = IdentityResolutionEngine().resolve(
                        self._query, self._results
                    )
                except Exception as e:
                    analysis["identity_resolution"] = {"error": str(e)}

            # ── Step 2b: Cross-source correlation / intelligence fusion ──
            self.progress.emit("Correlating evidence across sources...")
            try:
                from core.ai.data_correlator import DataCorrelator
                correlation = DataCorrelator().correlate(self._results, analysis.get("entities", []))
                analysis["correlation"] = correlation
                analysis["fusion_summary"] = self._build_fusion_summary(correlation)
            except Exception as exc:
                analysis["correlation"] = {"error": str(exc)}

            # ── Step 3: Build graph ──
            self.progress.emit("Building relationship graph...")
            graph_html, node_count, edge_count = self._build_graph(analysis)
            analysis["graph_html"] = graph_html
            analysis["node_count"] = node_count
            analysis["edge_count"] = edge_count

            # ── Step 4: Build map ──
            self.progress.emit("Generating map...")
            locations = analysis.get("locations", [])
            if locations:
                map_html = self._build_map(locations)
                if map_html:
                    analysis["map_html"] = map_html

            # ── Step 5: Digital Twin (Phase 2) ──
            self.progress.emit("Building digital twin...")
            try:
                from core.intelligence.digital_twin import DigitalTwin

                analysis["digital_twin"] = DigitalTwin().build_twin(
                    self._query, self._results, analysis=analysis
                )
            except Exception as exc:
                analysis["digital_twin"] = {"error": str(exc)}

            # ── Step 6: GNN link hints (Phase 2) ──
            try:
                import networkx as nx
                from core.intelligence.gnn_facade import GNNEngineFacade

                graph = nx.Graph()
                for entity in analysis.get("entities", []):
                    label = entity.get("text") or entity.get("label")
                    if label:
                        graph.add_node(label, node_type=entity.get("category", "entity"))
                nodes = [{"id": n, "type": d.get("node_type", "entity")} for n, d in graph.nodes(data=True)]
                edges = [{"source": u, "target": v} for u, v in graph.edges()]
                facade = GNNEngineFacade()
                if nodes and self._query:
                    target = nodes[0]["id"]
                    analysis["gnn_predictions"] = facade.predict_links(nodes, edges, target)
                if graph.number_of_nodes() > 2:
                    analysis["fraud_ring_analysis"] = facade.detect_fraud_rings(graph)
            except Exception as exc:
                analysis["gnn_predictions"] = {"error": str(exc)}

            try:
                from core.events.bus import event_bus
                from core.events.sqlite_bus import SQLiteEventStore

                event_bus.publish("analysis.completed", {"query": self._query})
                SQLiteEventStore().append("analysis.completed", {"query": self._query})
            except Exception:
                pass

            self.finished.emit(analysis)

        except Exception as e:
            self.error.emit(str(e))
            self.finished.emit({"error": str(e), "summary": f"Analysis failed: {e}"})

    def _build_fusion_summary(self, correlation: dict) -> dict:
        """Turn the raw correlation output into a clear, scored intelligence picture."""
        found = [r for r in self._results if r.get("status") == "found"]
        sources = {r.get("source", "?") for r in found}
        identity = correlation.get("identity_links", {}) or {}
        cross_refs = correlation.get("cross_references", []) or []
        pivots = correlation.get("pivot_suggestions", []) or []
        entities = correlation.get("entity_resolution", []) or []

        # Confirmed identifiers seen across more than one source = high confidence.
        from collections import Counter
        ident_counter = Counter()
        for r in found:
            for key in ("email", "username", "phone"):
                val = (r.get(key) or (r.get("extra", {}) or {}).get(key) or "").strip().lower()
                if val:
                    ident_counter[(key, val)] += 1
        confirmed = [{"type": k, "value": v, "sources": n}
                     for (k, v), n in ident_counter.most_common() if n > 1]

        # ── Names: fuzzy-cluster name-like strings across sources ──
        confirmed += self._confirm_names(found)
        # ── Images: same perceptual hash seen on multiple sources ──
        confirmed += self._confirm_images(found)

        confidence = float(identity.get("score", 0) or 0)
        if confidence <= 1:
            confidence = round(confidence * 100, 1)

        headline = (
            f"{len(found)} confirmed hits across {len(sources)} sources; "
            f"{len(confirmed)} cross-confirmed identifier(s); "
            f"{len(cross_refs)} cross-reference link(s); "
            f"identity-link confidence {confidence}/100."
        )
        return {
            "headline": headline,
            "confidence": confidence,
            "confirmed_identifiers": confirmed[:15],
            "cross_references": cross_refs[:20],
            "linked_evidence": identity.get("evidence", [])[:15],
            "next_leads": pivots[:10],
            "resolved_entities": len(entities),
            "source_count": len(sources),
        }

    def _confirm_names(self, found: list) -> list:
        """Fuzzy-cluster person names across sources via EntityResolver."""
        names = []
        for r in found:
            extra = r.get("extra", {}) or {}
            for key in ("full_name", "name"):
                v = (r.get(key) or extra.get(key) or "").strip()
                if v and len(v.split()) >= 2 and len(v) <= 60:
                    names.append(v)
        if len(names) < 2:
            return []
        resolver = None
        try:
            from core.engine.entity_resolution import EntityResolver
            resolver = EntityResolver()
        except Exception:
            resolver = None  # fall back to normalized matching below

        def _same(a: str, b: str) -> bool:
            if resolver is not None:
                try:
                    return bool(resolver.match_score(a, b).get("match"))
                except Exception:
                    pass
            # Fallback: case/space-insensitive token match.
            na = " ".join(a.lower().split())
            nb = " ".join(b.lower().split())
            return na == nb or set(na.split()) == set(nb.split())

        clusters: list[dict] = []
        for name in names:
            placed = False
            for c in clusters:
                if _same(c["canonical"], name):
                    c["count"] += 1
                    placed = True
                    break
            if not placed:
                clusters.append({"canonical": name, "count": 1})
        return [{"type": "name", "value": c["canonical"], "sources": c["count"]}
                for c in clusters if c["count"] > 1]

    def _confirm_images(self, found: list) -> list:
        """Same perceptual hash appearing on multiple sources = same image reused."""
        import re
        from collections import Counter
        hashes = Counter()
        for r in found:
            extra = r.get("extra", {}) or {}
            ph = extra.get("phash") or extra.get("hash")
            if not ph:
                m = re.search(r"pHash:\s*([0-9a-fA-F]+)", str(r.get("description", "")))
                if m:
                    ph = m.group(1)
            if ph:
                hashes[str(ph)] += 1
        return [{"type": "image (pHash)", "value": h, "sources": n}
                for h, n in hashes.most_common() if n > 1]

    def _extract_text(self) -> str:
        texts = []
        for r in self._results:
            if r.get("status") == "found":
                texts.append(r.get("title", ""))
                texts.append(r.get("description", ""))
                texts.append(r.get("content", ""))
        return "\n".join(t for t in texts if t)

    def _fallback_analysis(self, text: str) -> dict:
        """Build analysis data without NLP libraries."""
        # Simple entity extraction using regex
        entities = []
        people = []
        locations = []
        orgs = []
        interests = []

        # Extract URLs
        urls = re.findall(r'https?://[^\s<>"]+', text)
        for url in urls[:20]:
            entities.append({"text": url, "category": "url", "label": "URL"})

        # Extract emails
        emails = re.findall(r'[\w.+-]+@[\w-]+\.[\w.-]+', text)
        for email in emails[:10]:
            entities.append({"text": email, "category": "email", "label": "EMAIL"})

        # Simple keyword extraction (word frequency)
        words = re.findall(r'\b[a-zA-Z]{4,}\b', text.lower())
        word_freq = {}
        stop_words = {"this", "that", "with", "from", "have", "been", "will", "would",
                      "could", "should", "about", "their", "there", "these", "those",
                      "which", "where", "when", "what", "http", "https", "www", "com",
                      "found", "result", "error", "profile", "user", "page", "site",
                      "available", "online", "account", "search"}
        for w in words:
            if w not in stop_words:
                word_freq[w] = word_freq.get(w, 0) + 1
        keywords = sorted(word_freq, key=word_freq.get, reverse=True)[:25]

        # Simple summarization
        sentences = re.split(r'[.\n]', text)
        summary = ". ".join(s.strip() for s in sentences[:5] if len(s.strip()) > 20)

        return {
            "entities": entities,
            "keywords": keywords,
            "classifications": [],
            "summary": summary or "Analysis complete.",
            "key_findings": keywords[:10],
            "interests": interests,
            "locations": locations,
            "people": people,
            "organizations": orgs,
            "entity_count": len(entities),
            "keyword_count": len(keywords),
        }

    def _enrich_from_results(self, analysis: dict):
        """Add platform-based entities and structure from search results."""
        found_results = [r for r in self._results if r.get("status") == "found"]
        error_results = [r for r in self._results if r.get("status") == "error"]
        not_found = [r for r in self._results if r.get("status") == "not_found"]

        # Extract platform names as entities
        platforms = []
        for r in found_results:
            source = r.get("source", "")
            if source and source not in platforms:
                platforms.append(source)

        # Build summary stats
        analysis.setdefault("summary", "")
        stats_text = (
            f"Search found {len(found_results)} confirmed results across {len(platforms)} platforms. "
            f"{len(not_found)} platforms returned negative, {len(error_results)} had errors."
        )
        if analysis["summary"]:
            analysis["summary"] = stats_text + "\n\n" + analysis["summary"]
        else:
            analysis["summary"] = stats_text

        # Ensure people list has at least the search query
        if not analysis.get("people"):
            # Try to extract query from titles
            for r in self._results[:1]:
                title = r.get("title", "")
                parts = title.split(" on ")
                if len(parts) >= 2:
                    analysis["people"] = [parts[0].strip()]
                    break
            if not analysis.get("people"):
                analysis["people"] = ["Target"]

        # Add platform nodes for graph
        analysis["platforms"] = platforms

        # Extract domains for location hints
        import re
        domain_tlds = {}
        for r in found_results:
            url = r.get("url", "")
            tld_match = re.search(r'\.([a-z]{2,3})(?:/|$)', url)
            if tld_match:
                tld = tld_match.group(1)
                if tld not in ("com", "org", "net", "io", "me", "co"):
                    domain_tlds[tld] = domain_tlds.get(tld, 0) + 1

        # Map TLDs to countries for map visualization
        tld_to_country = {
            "ru": "Russia", "cn": "China", "jp": "Japan", "de": "Germany",
            "fr": "France", "uk": "United Kingdom", "br": "Brazil",
            "in": "India", "au": "Australia", "ca": "Canada", "es": "Spain",
            "it": "Italy", "nl": "Netherlands", "se": "Sweden", "ch": "Switzerland",
            "kr": "South Korea", "mx": "Mexico", "ar": "Argentina",
        }
        for tld, count in domain_tlds.items():
            country = tld_to_country.get(tld)
            if country:
                analysis.setdefault("locations", []).append(
                    {"name": country, "type": "country_tld"}
                )

    def _build_graph(self, analysis: dict) -> tuple:
        """Build relationship graph from analysis data."""
        try:
            from core.graph.graph_engine import GraphEngine
            from core.graph.graph_renderer import GraphRenderer

            engine = GraphEngine()

            # Build from analysis with explicit people and platforms
            engine.graph.clear()

            # Add query/people nodes
            people = analysis.get("people", [])
            for person in people:
                engine.graph.add_node(person, node_type="person", label="PERSON")

            # Add found platforms
            platforms = analysis.get("platforms", [])
            for platform in platforms:
                engine.graph.add_node(platform, node_type="platform", label="PLATFORM")
                for person in people:
                    engine.graph.add_edge(person, platform, relation="has_account", weight=2)

            # Add organizations
            for org in analysis.get("organizations", []):
                engine.graph.add_node(org, node_type="organization", label="ORG")
                for person in people:
                    engine.graph.add_edge(person, org, relation="associated_with", weight=1)

            # Add locations
            for loc in analysis.get("locations", []):
                loc_name = loc.get("name", "") if isinstance(loc, dict) else str(loc)
                if loc_name:
                    engine.graph.add_node(loc_name, node_type="location", label="LOCATION")
                    for person in people:
                        engine.graph.add_edge(person, loc_name, relation="located_in", weight=1)

            # Add interests/keywords as nodes (top 10)
            interests = analysis.get("interests", []) or analysis.get("keywords", [])[:10]
            for interest in interests[:8]:
                interest_str = str(interest)
                engine.graph.add_node(interest_str, node_type="interest", label="INTEREST")
                for person in people:
                    engine.graph.add_edge(person, interest_str, relation="interested_in", weight=1)

            # Add NER entities
            for entity in analysis.get("entities", []):
                e_text = entity.get("text", "")
                e_cat = entity.get("category", "other")
                if e_text and e_text not in engine.graph.nodes():
                    engine.graph.add_node(e_text, node_type=e_cat, label=entity.get("label", ""))
                    for person in people:
                        engine.graph.add_edge(person, e_text, relation="related_to", weight=1)

            renderer = GraphRenderer()
            graph_html = renderer.render(engine.graph)
            return graph_html, engine.graph.number_of_nodes(), engine.graph.number_of_edges()

        except Exception as e:
            # Fallback: build a simple HTML graph manually
            return self._fallback_graph(analysis), 0, 0

    def _fallback_graph(self, analysis: dict) -> str:
        """Generate a simple D3.js graph if pyvis/networkx fail."""
        people = analysis.get("people", ["Target"])
        platforms = analysis.get("platforms", [])

        nodes_js = []
        links_js = []

        # Add person node
        for i, person in enumerate(people):
            nodes_js.append(f'{{"id": {i}, "label": "{person}", "color": "#06b6d4", "size": 20}}')

        # Add platform nodes
        for j, plat in enumerate(platforms[:30]):
            idx = len(people) + j
            nodes_js.append(f'{{"id": {idx}, "label": "{plat}", "color": "#8b5cf6", "size": 12}}')
            for pi in range(len(people)):
                links_js.append(f'{{"source": {pi}, "target": {idx}}}')

        nodes_str = ",".join(nodes_js)
        links_str = ",".join(links_js)

        return f"""<!DOCTYPE html>
<html><head><style>
body {{ margin:0; background:#0a0e17; overflow:hidden; }}
canvas {{ display:block; }}
.label {{ position:absolute; color:#f1f5f9; font-family:'Segoe UI'; font-size:11px;
          pointer-events:none; text-shadow: 0 0 4px rgba(0,0,0,0.8); }}
.title {{ position:absolute; top:16px; left:16px; color:#64748b; font-family:'Segoe UI'; font-size:13px; }}
</style></head><body>
<div class="title">Relationship Graph • {len(people)} subjects • {len(platforms)} platforms</div>
<canvas id="c"></canvas>
<script>
const nodes=[{nodes_str}]; const links=[{links_str}];
const W=window.innerWidth, H=window.innerHeight;
const canvas=document.getElementById('c'); canvas.width=W; canvas.height=H;
const ctx=canvas.getContext('2d');
nodes.forEach((n,i)=>{{ n.x=W/2+Math.cos(i*0.5)*200+Math.random()*100; n.y=H/2+Math.sin(i*0.5)*200+Math.random()*100; n.vx=0; n.vy=0; }});
function draw(){{
  ctx.fillStyle='#0a0e17'; ctx.fillRect(0,0,W,H);
  links.forEach(l=>{{ const s=nodes[l.source], t=nodes[l.target];
    ctx.beginPath(); ctx.moveTo(s.x,s.y); ctx.lineTo(t.x,t.y);
    ctx.strokeStyle='rgba(100,116,139,0.3)'; ctx.lineWidth=0.5; ctx.stroke(); }});
  nodes.forEach(n=>{{ ctx.beginPath(); ctx.arc(n.x,n.y,n.size/2,0,Math.PI*2);
    ctx.fillStyle=n.color; ctx.fill();
    ctx.fillStyle='#f1f5f9'; ctx.font='10px Segoe UI'; ctx.textAlign='center';
    ctx.fillText(n.label,n.x,n.y-n.size/2-4); }});
  // Simple force-directed layout animation
  nodes.forEach((n1,i)=>{{ nodes.forEach((n2,j)=>{{ if(i!==j){{
    const dx=n2.x-n1.x, dy=n2.y-n1.y, d=Math.max(Math.sqrt(dx*dx+dy*dy),1);
    const f=-200/(d*d); n1.vx+=dx/d*f*0.01; n1.vy+=dy/d*f*0.01; }} }}); }});
  links.forEach(l=>{{ const s=nodes[l.source], t=nodes[l.target];
    const dx=t.x-s.x, dy=t.y-s.y, d=Math.sqrt(dx*dx+dy*dy);
    const f=(d-120)*0.005; s.vx+=dx/d*f; s.vy+=dy/d*f; t.vx-=dx/d*f; t.vy-=dy/d*f; }});
  nodes.forEach(n=>{{ n.vx*=0.9; n.vy*=0.9; n.x+=n.vx; n.y+=n.vy;
    n.x=Math.max(20,Math.min(W-20,n.x)); n.y=Math.max(20,Math.min(H-20,n.y)); }});
  requestAnimationFrame(draw);
}}
draw();
</script></body></html>"""

    def _build_map(self, locations: list) -> str:
        """Build a Folium map from locations."""
        try:
            from core.geo.map_renderer import MapRenderer
            renderer = MapRenderer()
            return renderer.render(locations)
        except Exception as e:
            print(f"Map render fallback: {e}")
            return self._fallback_map(locations)

    def _fallback_map(self, locations: list) -> str:
        """Simple Leaflet map fallback."""
        markers = []
        # Use some well-known coordinates for common locations
        known_coords = {
            "united states": [39.8, -98.5], "russia": [61.5, 105.3],
            "china": [35.8, 104.1], "japan": [36.2, 138.2],
            "germany": [51.1, 10.4], "france": [46.2, 2.2],
            "united kingdom": [55.3, -3.4], "brazil": [-14.2, -51.9],
            "india": [20.5, 78.9], "australia": [-25.2, 133.7],
            "canada": [56.1, -106.3], "south korea": [35.9, 127.7],
        }

        for loc in locations:
            name = loc.get("name", "") if isinstance(loc, dict) else str(loc)
            coords = known_coords.get(name.lower())
            if coords:
                markers.append(f'L.marker([{coords[0]},{coords[1]}]).addTo(map).bindPopup("{name}");')

        markers_js = "\n".join(markers)

        # NOTE: Tile URL uses {{s}}/{{z}}/{{x}}/{{y}} to escape Python f-string
        # so Leaflet receives the raw {s}/{z}/{x}/{y} template literals
        return f"""<!DOCTYPE html>
<html><head>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>body{{margin:0;}}#map{{width:100%;height:100vh;}}</style>
</head><body>
<div id="map"></div>
<script>
window.onload = function() {{
    var map=L.map('map').setView([20,0],2);
    L.tileLayer('https://{{{{s}}}}.basemaps.cartocdn.com/dark_all/{{{{z}}}}/{{{{x}}}}/{{{{y}}}}{{{{r}}}}.png',{{
      attribution:'&copy; CartoDB', maxZoom:19 }}).addTo(map);
    {markers_js}
}};
</script></body></html>"""

