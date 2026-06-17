"""
ONIX — Pipeline Nodes Catalog
===============================
Defines all available pipeline node types and their execution functions.
Each node has:
  - A unique name
  - Input/output type contract (validated by TaskRegistry)
  - An executor function that takes (input_data, config) -> result
  - UI metadata (category, icon, color) for the Pipeline Composer
"""
import logging
from typing import Optional, Callable, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


@dataclass
class PipelineNode:
    """Definition of a pipeline node type."""
    name: str = ""
    display_name: str = ""
    description: str = ""
    category: str = "general"
    icon: str = "box"
    color: str = "#64748b"
    # I/O contract
    input_types: list = field(default_factory=lambda: ["any"])
    output_type: str = "dict"
    # Execution
    executor: Optional[Callable] = None
    is_async: bool = False
    # Config schema (for the Pipeline Composer UI)
    config_schema: list = field(default_factory=list)
    # e.g., [{"key": "query", "type": "str", "label": "Username", "required": True}]


class NodeCatalog:
    """
    Singleton catalog of all available pipeline nodes.
    
    Usage:
        catalog = NodeCatalog.instance()
        node = catalog.get("username_search")
        executor = catalog.get_executor("username_search")
        all_nodes = catalog.get_all()
    """

    _instance = None

    @classmethod
    def instance(cls) -> "NodeCatalog":
        if cls._instance is None:
            cls._instance = cls()
            cls._instance._register_builtin_nodes()
        return cls._instance

    def __init__(self):
        self._nodes: dict[str, PipelineNode] = {}

    def register(self, node: PipelineNode):
        self._nodes[node.name] = node

    def get(self, name: str) -> Optional[PipelineNode]:
        return self._nodes.get(name)

    def get_executor(self, name: str) -> Optional[Callable]:
        node = self._nodes.get(name)
        return node.executor if node else None

    def get_all(self) -> dict[str, PipelineNode]:
        return self._nodes.copy()

    def get_by_category(self, category: str) -> list[PipelineNode]:
        return [n for n in self._nodes.values() if n.category == category]

    def get_categories(self) -> list[str]:
        return list(set(n.category for n in self._nodes.values()))

    def to_json_catalog(self) -> list[dict]:
        """Export catalog as JSON for the Pipeline Composer UI."""
        result = []
        for node in self._nodes.values():
            result.append({
                "name": node.name,
                "display_name": node.display_name,
                "description": node.description,
                "category": node.category,
                "icon": node.icon,
                "color": node.color,
                "input_types": node.input_types,
                "output_type": node.output_type,
                "config_schema": node.config_schema,
            })
        return result

    # ═══════════════════════════════════════════
    # Built-in Node Executors
    # ═══════════════════════════════════════════

    def _register_builtin_nodes(self):
        """Register all built-in pipeline nodes with their executors."""

        # ── Search Nodes ──
        self.register(PipelineNode(
            name="username_search",
            display_name="Username Search",
            description="Search for a username across 50+ platforms",
            category="search",
            icon="search",
            color="#06b6d4",
            input_types=["str", "dict"],
            output_type="list[dict]",
            config_schema=[
                {"key": "query", "type": "str", "label": "Username", "required": True},
                {"key": "max_results", "type": "int", "label": "Max Results", "default": 50},
            ],
            executor=self._exec_username_search,
        ))

        self.register(PipelineNode(
            name="email_search",
            display_name="Email Search",
            description="Email enrichment and breach checking",
            category="search",
            icon="mail",
            color="#06b6d4",
            input_types=["str", "dict"],
            output_type="list[dict]",
            config_schema=[
                {"key": "email", "type": "str", "label": "Email Address", "required": True},
            ],
            executor=self._exec_email_search,
        ))

        self.register(PipelineNode(
            name="domain_search",
            display_name="Domain Search",
            description="Domain WHOIS, DNS, and subdomain analysis",
            category="search",
            icon="globe",
            color="#06b6d4",
            input_types=["str", "dict"],
            output_type="list[dict]",
            config_schema=[
                {"key": "domain", "type": "str", "label": "Domain", "required": True},
            ],
            executor=self._exec_domain_search,
        ))

        self.register(PipelineNode(
            name="phone_search",
            display_name="Phone Search",
            description="Phone number analysis and carrier lookup",
            category="search",
            icon="phone",
            color="#06b6d4",
            input_types=["str", "dict"],
            output_type="list[dict]",
            config_schema=[
                {"key": "phone", "type": "str", "label": "Phone Number", "required": True},
            ],
            executor=self._exec_phone_search,
        ))

        # ── Analysis Nodes ──
        self.register(PipelineNode(
            name="profile_analysis",
            display_name="Profile Analysis",
            description="Build aggregated profile from search results",
            category="analysis",
            icon="user",
            color="#8b5cf6",
            input_types=["list[dict]", "dict"],
            output_type="dict",
            executor=self._exec_profile_analysis,
        ))

        self.register(PipelineNode(
            name="sentiment_analysis",
            display_name="Sentiment Analysis",
            description="Analyze sentiment of text content using VADER",
            category="analysis",
            icon="heart",
            color="#8b5cf6",
            input_types=["str", "list[str]", "dict"],
            output_type="dict",
            executor=self._exec_sentiment_analysis,
        ))

        self.register(PipelineNode(
            name="entity_extraction",
            display_name="Entity Extraction",
            description="Extract named entities (people, locations, orgs) from text",
            category="analysis",
            icon="tag",
            color="#8b5cf6",
            input_types=["str", "dict"],
            output_type="list[dict]",
            executor=self._exec_entity_extraction,
        ))

        # ── Media Nodes ──
        self.register(PipelineNode(
            name="ocr_extraction",
            display_name="OCR Text Extraction",
            description="Extract text from images using Tesseract OCR",
            category="media",
            icon="eye",
            color="#f59e0b",
            input_types=["str", "dict"],
            output_type="str",
            config_schema=[
                {"key": "filepath", "type": "str", "label": "Image Path", "required": True},
                {"key": "language", "type": "str", "label": "Language", "default": "eng+ara"},
            ],
            executor=self._exec_ocr,
        ))

        self.register(PipelineNode(
            name="media_verification",
            display_name="Media Verification",
            description="Verify image authenticity (AI detection, manipulation check)",
            category="media",
            icon="shield",
            color="#f59e0b",
            input_types=["str", "dict"],
            output_type="dict",
            config_schema=[
                {"key": "filepath", "type": "str", "label": "Media Path", "required": True},
            ],
            executor=self._exec_media_verification,
        ))

        # ── Geo Nodes ──
        self.register(PipelineNode(
            name="geo_resolve",
            display_name="Geo Resolver",
            description="Resolve location names to coordinates",
            category="geo",
            icon="map-pin",
            color="#22c55e",
            input_types=["str", "list[str]", "dict"],
            output_type="list[dict]",
            executor=self._exec_geo_resolve,
        ))

        # ── Intelligence Nodes ──
        self.register(PipelineNode(
            name="contradiction_detection",
            display_name="Contradiction Detector",
            description="Find contradictions across profiles and data sources",
            category="intelligence",
            icon="alert-triangle",
            color="#ef4444",
            input_types=["list[dict]", "dict"],
            output_type="list[dict]",
            executor=self._exec_contradiction_detection,
        ))

        self.register(PipelineNode(
            name="timeline_correlation",
            display_name="Timeline Correlator",
            description="Build and analyze activity timeline",
            category="intelligence",
            icon="clock",
            color="#ef4444",
            input_types=["list[dict]", "dict"],
            output_type="dict",
            executor=self._exec_timeline_correlation,
        ))

        self.register(PipelineNode(
            name="behavioral_analysis",
            display_name="Behavioral Analyzer",
            description="Analyze behavioral patterns and contextual indicators",
            category="intelligence",
            icon="activity",
            color="#ef4444",
            input_types=["list[dict]", "dict"],
            output_type="dict",
            executor=self._exec_behavioral_analysis,
        ))

        # ── Export Nodes ──
        self.register(PipelineNode(
            name="social_candidate_builder",
            display_name="Social Candidate Builder",
            description="Generate review-first TikTok/Facebook/Instagram/etc. account candidates",
            category="search",
            icon="users",
            color="#06b6d4",
            input_types=["str", "dict"],
            output_type="list[dict]",
            config_schema=[
                {"key": "query", "type": "str", "label": "Name or Username", "required": True},
            ],
            executor=self._exec_social_candidate_builder,
        ))

        self.register(PipelineNode(
            name="safe_visual_observer",
            display_name="Safe Visual Observer",
            description="Create bounded media observations without sensitive trait inference",
            category="media",
            icon="image",
            color="#f59e0b",
            input_types=["str", "dict"],
            output_type="dict",
            config_schema=[
                {"key": "media_ref", "type": "str", "label": "Image/Video Path or URL", "required": True},
            ],
            executor=self._exec_safe_visual_observer,
        ))

        self.register(PipelineNode(
            name="place_extractor",
            display_name="Nota Place Extractor",
            description="Extract known/famous places for map heatmaps and route lines",
            category="geo",
            icon="map",
            color="#22c55e",
            input_types=["str", "dict"],
            output_type="list[dict]",
            config_schema=[
                {"key": "text", "type": "str", "label": "Text or Nota", "required": True},
            ],
            executor=self._exec_place_extractor,
        ))

        self.register(PipelineNode(
            name="report_generation",
            display_name="Report Generator",
            description="Generate investigation report (HTML/PDF)",
            category="export",
            icon="file-text",
            color="#64748b",
            input_types=["dict", "list[dict]"],
            output_type="dict",
            config_schema=[
                {"key": "format", "type": "str", "label": "Format", "default": "html"},
                {"key": "title", "type": "str", "label": "Report Title", "default": "Investigation Report"},
            ],
            executor=self._exec_report_generation,
        ))

    # ═══════════════════════════════════════════
    # Node Executor Functions
    # ═══════════════════════════════════════════

    @staticmethod
    def _exec_username_search(input_data: dict, config: dict) -> list:
        """Execute username search across platforms."""
        query = config.get("query") or input_data.get("query", "")
        if not query:
            return []
        try:
            from core.engine.search_engine import SearchEngine
            engine = SearchEngine()
            # Run synchronous search
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                results = loop.run_until_complete(engine.search_username(query))
            finally:
                loop.close()
            return results if isinstance(results, list) else []
        except Exception as e:
            logger.warning("Username search node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_email_search(input_data: dict, config: dict) -> list:
        """Execute email search."""
        email = config.get("email") or input_data.get("email", "")
        if not email:
            return []
        try:
            from core.engine.search_engine import SearchEngine
            engine = SearchEngine()
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                results = loop.run_until_complete(engine.search_email(email))
            finally:
                loop.close()
            return results if isinstance(results, list) else []
        except Exception as e:
            logger.warning("Email search node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_domain_search(input_data: dict, config: dict) -> list:
        """Execute domain search."""
        domain = config.get("domain") or input_data.get("domain", "")
        if not domain:
            return []
        try:
            from core.engine.search_engine import SearchEngine
            engine = SearchEngine()
            results = engine.search_domain(domain)
            return results if isinstance(results, list) else []
        except Exception as e:
            logger.warning("Domain search node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_phone_search(input_data: dict, config: dict) -> list:
        """Execute phone number search."""
        phone = config.get("phone") or input_data.get("phone", "")
        if not phone:
            return []
        try:
            from core.engine.search_engine import SearchEngine
            engine = SearchEngine()
            results = engine.search_phone(phone)
            return results if isinstance(results, list) else []
        except Exception as e:
            logger.warning("Phone search node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_profile_analysis(input_data: dict, config: dict) -> dict:
        """Build aggregated profile from results."""
        try:
            from core.agents.agent_swarm import AgentSwarm
            swarm = AgentSwarm()
            results = input_data if isinstance(input_data, list) else input_data.get("results", [])
            profile = swarm.build_profile(results)
            return profile if isinstance(profile, dict) else {}
        except Exception as e:
            logger.warning("Profile analysis node failed: %s", e)
            return {"error": str(e)}

    @staticmethod
    def _exec_sentiment_analysis(input_data: dict, config: dict) -> dict:
        """Analyze sentiment using VADER."""
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            analyzer = SentimentIntensityAnalyzer()

            texts = []
            if isinstance(input_data, str):
                texts = [input_data]
            elif isinstance(input_data, dict):
                # Extract text from various fields
                for key in ["text", "description", "bio", "content"]:
                    if key in input_data:
                        texts.append(str(input_data[key]))

            if not texts:
                return {"sentiment": "neutral", "compound": 0.0}

            scores = [analyzer.polarity_scores(t) for t in texts if t.strip()]
            if scores:
                avg_compound = sum(s["compound"] for s in scores) / len(scores)
                return {
                    "compound": round(avg_compound, 4),
                    "sentiment": (
                        "positive" if avg_compound > 0.05
                        else "negative" if avg_compound < -0.05
                        else "neutral"
                    ),
                    "individual_scores": scores,
                    "text_count": len(texts),
                }
            return {"sentiment": "neutral", "compound": 0.0}
        except Exception as e:
            logger.warning("Sentiment analysis node failed: %s", e)
            return {"error": str(e)}

    @staticmethod
    def _exec_entity_extraction(input_data: dict, config: dict) -> list:
        """Extract named entities using spaCy."""
        text = ""
        if isinstance(input_data, str):
            text = input_data
        elif isinstance(input_data, dict):
            text = input_data.get("text", "") or input_data.get("content", "")

        if not text:
            return []

        try:
            import spacy
            try:
                nlp = spacy.load("en_core_web_sm")
            except OSError:
                return [{"warning": "spaCy model not installed"}]

            doc = nlp(text[:10000])  # Limit text length
            entities = []
            for ent in doc.ents:
                entities.append({
                    "text": ent.text,
                    "label": ent.label_,
                    "start": ent.start_char,
                    "end": ent.end_char,
                })
            return entities
        except Exception as e:
            logger.warning("Entity extraction node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_ocr(input_data: dict, config: dict) -> str:
        """Extract text from image using Tesseract."""
        filepath = config.get("filepath") or input_data.get("filepath", "")
        lang = config.get("language", "eng+ara")
        if not filepath:
            return ""
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(filepath)
            text = pytesseract.image_to_string(img, lang=lang)
            return text.strip()
        except Exception as e:
            logger.warning("OCR node failed: %s", e)
            return f"OCR Error: {e}"

    @staticmethod
    def _exec_media_verification(input_data: dict, config: dict) -> dict:
        """Verify media authenticity."""
        filepath = config.get("filepath") or input_data.get("filepath", "")
        if not filepath:
            return {"error": "No filepath provided"}
        try:
            from core.intelligence.truth_engine import TruthEngine
            engine = TruthEngine()
            return engine.verify_media(filepath)
        except Exception as e:
            logger.warning("Media verification node failed: %s", e)
            return {"error": str(e)}

    @staticmethod
    def _exec_geo_resolve(input_data: dict, config: dict) -> list:
        """Resolve locations to coordinates."""
        locations = []
        if isinstance(input_data, str):
            locations = [input_data]
        elif isinstance(input_data, dict):
            locations = input_data.get("locations", [])
            if not locations:
                loc = input_data.get("location", "")
                if loc:
                    locations = [loc]
        elif isinstance(input_data, list):
            locations = input_data

        if not locations:
            return []

        try:
            from core.geo.geo_resolver import GeoResolver
            resolver = GeoResolver()
            return resolver.resolve_batch(locations)
        except Exception as e:
            logger.warning("Geo resolve node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_contradiction_detection(input_data: dict, config: dict) -> list:
        """Detect contradictions across data."""
        try:
            from core.agents.contradiction_agent import ContradictionAgent
            agent = ContradictionAgent()
            results = input_data if isinstance(input_data, list) else input_data.get("results", [])
            contradictions = agent.analyze(results)
            return contradictions if isinstance(contradictions, list) else []
        except Exception as e:
            logger.warning("Contradiction detection node failed: %s", e)
            return [{"error": str(e)}]

    @staticmethod
    def _exec_timeline_correlation(input_data: dict, config: dict) -> dict:
        """Build and analyze timeline."""
        try:
            results = input_data if isinstance(input_data, list) else input_data.get("results", [])
            # Simple timeline builder
            events = []
            for r in results:
                if isinstance(r, dict):
                    ts = r.get("joined_date") or r.get("timestamp") or r.get("created_at", "")
                    if ts:
                        events.append({
                            "timestamp": ts,
                            "source": r.get("source", "unknown"),
                            "description": r.get("title", r.get("username", "")),
                        })
            events.sort(key=lambda e: e.get("timestamp", ""))
            return {
                "event_count": len(events),
                "events": events,
                "first_activity": events[0]["timestamp"] if events else "",
                "last_activity": events[-1]["timestamp"] if events else "",
            }
        except Exception as e:
            return {"error": str(e)}

    @staticmethod
    def _exec_behavioral_analysis(input_data: dict, config: dict) -> dict:
        """Analyze behavioral patterns."""
        try:
            from core.ai.behavioral_analyzer import BehavioralAnalyzer
            analyzer = BehavioralAnalyzer()
            results = input_data if isinstance(input_data, list) else input_data.get("results", [])
            return analyzer.analyze(results)
        except Exception as e:
            logger.warning("Behavioral analysis node failed: %s", e)
            return {"error": str(e)}

    @staticmethod
    def _exec_social_candidate_builder(input_data: dict, config: dict) -> list:
        """Build review-first social candidates."""
        query = config.get("query")
        if not query and isinstance(input_data, dict):
            query = input_data.get("query") or input_data.get("text")
        if not query and isinstance(input_data, str):
            query = input_data
        if not query:
            return []
        from core.engine.candidate_builder import SocialCandidateBuilder
        return SocialCandidateBuilder.build(query)

    @staticmethod
    def _exec_safe_visual_observer(input_data: dict, config: dict) -> dict:
        """Create safe media observations."""
        media_ref = config.get("media_ref")
        if not media_ref and isinstance(input_data, dict):
            media_ref = input_data.get("media_ref") or input_data.get("filepath") or input_data.get("url")
        if not media_ref and isinstance(input_data, str):
            media_ref = input_data
        from core.ai.safe_visual_observer import SafeVisualObserver
        return SafeVisualObserver().observe(media_ref or "")

    @staticmethod
    def _exec_place_extractor(input_data: dict, config: dict) -> list:
        """Extract places from Nota/search text."""
        text = config.get("text")
        if not text and isinstance(input_data, dict):
            text = " ".join(
                str(input_data.get(k, ""))
                for k in ("text", "description", "title", "content", "note")
            )
        if not text and isinstance(input_data, str):
            text = input_data
        from core.geo.place_extractor import PlaceExtractor
        return PlaceExtractor().extract_from_text(text or "")

    @staticmethod
    def _exec_report_generation(input_data: dict, config: dict) -> dict:
        """Generate investigation report."""
        try:
            report_format = config.get("format", "html")
            title = config.get("title", "Investigation Report")
            return {
                "title": title,
                "format": report_format,
                "data": input_data,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "status": "generated",
            }
        except Exception as e:
            return {"error": str(e)}
