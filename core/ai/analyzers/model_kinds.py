"""
ONIX — Honest model taxonomy ("what *kind* of model is this really?")
=====================================================================

ONIX exposes ~117 analyzers behind one uniform interface, but they are NOT all
"AI models" in the trained-model sense. Conflating them is dishonest. This
module is the single source of truth that classifies every analyzer by its real
nature, so the CLI / UI / reports can state an accurate count instead of an
inflated one.

Kinds
-----
* ``ml``         — loads a genuinely trained model: neural net / transformer,
                   classical CV cascade, statistical/lexicon NLP model, or
                   embedding model. These are the real "AI models".
* ``extractor``  — regex / format parsing / decoding / validation. No learning.
* ``heuristic``  — rule-based scoring or inference (hand-written thresholds).
* ``graph``      — graph algorithm over the entity/interaction graph
                   (BFS, union-find clusters, degree/centrality). Real
                   algorithms, not learned models.
* ``aggregator`` — summary / rollup wrapper that composes other analyzers'
                   output; produces no new signal of its own.

Adding a model? Add its id here (a test enforces every registered analyzer is
classified). Real ML models may instead set ``kind = "ml"`` on the class — the
registry honours an explicit class attribute over this map.
"""
from __future__ import annotations

KIND_LABELS: dict[str, dict[str, str]] = {
    "ml": {"en": "Real AI / ML model", "ar": "موديل ذكاء اصطناعي حقيقي"},
    "extractor": {"en": "Extractor / parser (regex, decode, validate)",
                  "ar": "استخراج/تحليل صيغة"},
    "heuristic": {"en": "Rule-based heuristic / scorer", "ar": "قواعد/حسابات يدوية"},
    "graph": {"en": "Graph algorithm (no learning)", "ar": "خوارزمية رسم بياني"},
    "aggregator": {"en": "Summary / rollup wrapper", "ar": "تجميع/ملخّص"},
}

VALID_KINDS = frozenset(KIND_LABELS)
DEFAULT_KIND = "heuristic"

# id -> kind. Classified by reading each analyzer's implementation.
MODEL_KINDS: dict[str, str] = {
    # ── Real AI / ML (load a trained model) ───────────────────────────────
    "clip_image_tags": "ml",        # CLIP ViT zero-shot image tagging
    "image_content_analyzer_pro": "ml",  # CLIP zero-shot scene/car/person/brand classification
    "whisper_transcribe": "ml",     # Whisper speech-to-text
    "camel_arabic_nlp": "ml",       # CAMeL Arabic NLP
    "spacy_ner": "ml",              # spaCy named-entity recognition
    "sentiment": "ml",              # VADER lexicon sentiment model
    "comment_sentiment": "ml",      # VADER lexicon sentiment model

    # ── Extractors / parsers (regex, decode, validate) ────────────────────
    "contact_miner": "extractor",
    "crypto_addresses": "extractor",
    "hashtag_mention": "extractor",
    "base64_decode": "extractor",
    "hash_type": "extractor",
    "multi_decode": "extractor",
    "user_agent": "extractor",
    "coordinates": "extractor",
    "geo_coordinates": "extractor",
    "location_mentions": "extractor",
    "tracking_ids": "extractor",
    "cidr_expand": "extractor",
    "ip_classify": "extractor",
    "credit_cards": "extractor",
    "egypt_national_id": "extractor",
    "iban": "extractor",
    "egypt_phone": "extractor",
    "phone_intel": "extractor",
    "jwt_decode": "extractor",
    "secret_finder": "extractor",
    "date_extract": "extractor",
    "common_password": "extractor",
    "default_creds": "extractor",
    "crypto_inventory": "extractor",
    "image_phash": "extractor",     # perceptual hash — algorithmic, not learned
    "image_exif": "extractor",
    "location_intelligence_extractor": "extractor",  # EXIF GPS → coordinates/place
    # ── Social deep-dive collectors (parse public HTML / metadata) ────────
    "facebook_likes_collector": "extractor",
    "facebook_comments_collector": "extractor",
    "instagram_posts_analyzer": "extractor",
    "tiktok_videos_collector": "extractor",
    "twitter_x_deep_collector": "extractor",

    # ── Rule-based heuristics / scorers ───────────────────────────────────
    "engagement": "heuristic",
    "interaction_cadence": "heuristic",
    "posting_cadence": "heuristic",
    "arabic_dialect": "heuristic",
    "readability": "heuristic",
    "stylometry": "heuristic",
    "email_validity": "heuristic",
    "crypto_activity": "heuristic",
    "crypto_chain_presence": "heuristic",
    "country_affiliation": "heuristic",
    "geo_cluster": "heuristic",
    "geo_clusters": "heuristic",
    "travel_timeline": "heuristic",
    "handle_expand": "heuristic",
    "username_profile": "heuristic",
    "asn_profile": "heuristic",
    "cdn_detection": "heuristic",
    "homograph_domain": "heuristic",
    "hosting_provider": "heuristic",
    "mail_infrastructure": "heuristic",
    "nameserver_analysis": "heuristic",
    "open_services": "heuristic",
    "typosquat": "heuristic",
    "language_detect": "heuristic",
    "data_completeness": "heuristic",
    "footprint_breadth": "heuristic",
    "location_profile": "heuristic",
    "org_affiliations": "heuristic",
    "source_diversity": "heuristic",
    "pivot_recommender": "heuristic",
    "anomaly_detector": "heuristic",
    "bot_likelihood": "heuristic",
    "coordinated_behavior": "heuristic",
    "pii_exposure": "heuristic",
    "risk_relationships": "heuristic",
    "target_risk_score": "heuristic",
    "comment_analysis": "heuristic",
    "temporal_footprint": "heuristic",
    "timeline_correlation": "heuristic",
    "timeline_pattern": "heuristic",
    "timezone_inference": "heuristic",
    "emoji_tone": "heuristic",
    "topic_keywords": "heuristic",
    "email_permutations": "heuristic",
    "name_variants": "heuristic",
    "username_permutations": "heuristic",
    "url_reputation": "heuristic",
    "contradiction_detector": "heuristic",  # cross-source claim conflicts
    "interaction_pattern_analyzer": "heuristic",  # initiation/cadence/seasonality
    "face_count": "heuristic",      # OpenCV Haar cascade — pretrained but a fixed detector

    # ── Graph algorithms over the entity / interaction graph ──────────────
    "engagement_affinity": "graph",
    "alias_correlation": "graph",
    "co_occurrence": "graph",
    "co_participation": "graph",
    "comm_channels": "graph",
    "connection_strength": "graph",
    "correlation_linker": "graph",
    "cross_platform_identity": "graph",
    "domain_affiliation": "graph",
    "entity_clusters": "graph",
    "frequent_contacts": "graph",
    "identity_confidence": "graph",
    "influence_rank": "graph",
    "inner_circle": "graph",
    "interaction_reciprocity": "graph",
    "mention_network": "graph",
    "relationship_closeness": "graph",
    "relationship_cooccurrence": "graph",
    "relationship_map": "graph",
    "reply_network": "graph",
    "shared_attributes": "graph",
    "social_circle": "graph",
    "thread_participation": "graph",
    "persona_comparison": "graph",   # A-vs-B shared accounts/relations overlap
    "relationship_tree_builder": "graph",   # weighted relationship-strength tree
    "deep_relationship_explorer": "graph",  # depth-2 mutual-connection expansion
    "writing_fingerprint": "heuristic",     # stylometry + Arabic error signature
    "authorship_closest": "ml",             # MiniLM embeddings + stylometry blend
    "landmark_recognizer": "ml",            # CLIP zero-shot landmark/scene + geo

    # ── Aggregators / summaries (compose other analyzers' output) ─────────
    "breach_metadata": "aggregator",
    "crypto_flow_summary": "aggregator",
    "crypto_summary": "aggregator",
    "geo_summary": "aggregator",
    "infra_summary": "aggregator",
    "activity_summary": "aggregator",
    "confidence_summary": "aggregator",
    "identifier_inventory": "aggregator",
    "persona_dossier": "aggregator",
    "interaction_summary": "aggregator",
    "network_summary": "aggregator",
    "authenticity_summary": "aggregator",
    "summarize": "aggregator",
    "investigation_checklist": "aggregator",
}


def kind_for(model_id: str) -> str:
    """Honest kind for an analyzer id (defaults to ``heuristic`` if unknown)."""
    return MODEL_KINDS.get(model_id, DEFAULT_KIND)


def census(models: list[dict]) -> dict:
    """Summarise a ``list_models()`` output into honest per-kind counts.

    ``models`` items must carry a ``kind`` key (the registry fills it).
    Returns counts per kind plus ``real_ai`` (== ml count) and ``total``.
    """
    counts: dict[str, int] = {k: 0 for k in KIND_LABELS}
    for m in models:
        k = m.get("kind") or DEFAULT_KIND
        counts[k] = counts.get(k, 0) + 1
    return {
        "total": len(models),
        "real_ai": counts.get("ml", 0),
        "by_kind": counts,
    }
