"""
ONIX — Investigation Pipeline Engine
Reusable automated investigation workflows.
Example: Email → Breach Lookup → Username Extraction → Social Discovery → Graph Linking → AI Summary

Pipelines run as background tasks and feed results into the InvestigationWorkspace.
"""
import time
import logging
from typing import Callable, Optional

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════
# Pre-built Investigation Pipelines
# ═══════════════════════════════════════════

# Analyzer-backed pipeline actions that accept a plain text/path query and so
# work directly inside a linear pipeline. (Structured social analyzers such as
# engagement/cadence/relationships run from the Models page where they receive
# collected posts, not a single carry string.)
_ACTION_TO_ANALYZER = {
    "analyze_arabic": "arabic_dialect",
    "analyze_topics": "topic_keywords",
    "analyze_tone": "emoji_tone",
    "analyze_language": "language_detect",
    "analyze_image_content": "clip_image_tags",
    "analyze_faces": "face_count",
    "analyze_image_meta": "image_exif",
    "transcribe_media": "whisper_transcribe",
    "analyze_stylometry": "stylometry",
    "analyze_username": "username_profile",
    "analyze_crypto": "crypto_addresses",
    "analyze_url": "url_reputation",
    "analyze_sentiment": "sentiment",
    "analyze_trackers": "tracking_ids",
    "analyze_cidr": "cidr_expand",
    "analyze_secrets": "secret_finder",
    "analyze_jwt": "jwt_decode",
    "analyze_hash_type": "hash_type",
    "analyze_base64": "base64_decode",
    "analyze_egypt_id": "egypt_national_id",
    "analyze_coordinates": "coordinates",
    "analyze_typosquat": "typosquat",
    "analyze_handle": "handle_expand",
    "analyze_user_agent": "user_agent",
    "analyze_decode": "multi_decode",
    "analyze_dates": "date_extract",
    "analyze_ip_class": "ip_classify",
    "analyze_egypt_phone": "egypt_phone",
    "analyze_breach_meta": "breach_metadata",
    "analyze_default_creds": "default_creds",
    "analyze_password": "common_password",
    # MK-2: social deep-dive collectors (query = public post URL / handle / query)
    "collect_facebook_likes": "facebook_likes_collector",
    "collect_facebook_comments": "facebook_comments_collector",
    "collect_instagram_posts": "instagram_posts_analyzer",
    "collect_tiktok_videos": "tiktok_videos_collector",
    "collect_x_posts": "twitter_x_deep_collector",
    # MK-2: relationship intelligence (query = username; self-collects keyless)
    "build_relationship_tree": "relationship_tree_builder",
    "analyze_interaction_patterns": "interaction_pattern_analyzer",
    "explore_deep_relationships": "deep_relationship_explorer",
    # MK-2: media intelligence (query = image path)
    "analyze_image_content_pro": "image_content_analyzer_pro",
    "extract_image_location": "location_intelligence_extractor",
}


# Every action the pipeline engine can execute. Presets and the composer must
# only reference actions in this set (guarded by tests).
IMPLEMENTED_ACTIONS = frozenset({
    "search_email", "search_person", "search_username", "search_phone",
    "search_domain", "search_datasets", "auto_detect_search", "extract_username",
    "guess_email", "score_threat", "build_social_candidates",
    "discover_platform_search", "facebook_profile_triage", "tiktok_profile_triage",
    "media_safe_observations", "extract_locations", "collect_tiktok",
    "collect_facebook", "collect_instagram", "collect_youtube", "collect_github",
    "dataset_index_search", "image_psych_analyze", "post_nlp_analyze",
    "video_segment_analyze", "build_dossier", "egypt_phone_intel",
    "cross_case_check", "final_report_pack",
    # added with today's engines
    "wikidata_entity", "sanctions_screen", "breach_index_check", "free_sources",
    "deep_search",
    # keyless social-interaction collection + closeness analysis
    "collect_interactions", "analyze_interactions",
    # local AI narrative brief over everything found so far
    "ai_brief",
    # analyzer-model actions
    *_ACTION_TO_ANALYZER.keys(),
})


PIPELINES = {
    # ── MK-2 blueprint pipelines (keyless, real data) ─────────────────────
    "social_deep_dive": {
        "name": "Social Deep Dive (MK-2)",
        "description": ("Username → keyless interaction collection → weighted "
                        "relationship tree → interaction patterns → locations → "
                        "topics → intelligence report. The blueprint's flagship "
                        "social pipeline; degrades honestly on login-walled sites."),
        "steps": [
            {"action": "auto_detect_search", "label": "1 · Profile Discovery"},
            {"action": "collect_interactions", "label": "2 · Keyless Post/Reply Collection"},
            {"action": "build_relationship_tree", "label": "3 · Relationship Strength Tree"},
            {"action": "analyze_interaction_patterns", "label": "4 · Interaction Patterns"},
            {"action": "extract_locations", "label": "5 · Location Extraction"},
            {"action": "analyze_topics", "label": "6 · Topics & Interests"},
            {"action": "final_report_pack", "label": "7 · Intelligence Report"},
        ],
    },
    "relationship_intelligence": {
        "name": "Relationship Intelligence (MK-2)",
        "description": ("Target → collect interactions → tier-1 relationship "
                        "tree with evidence → depth-2 expansion plan → "
                        "behavioural interaction patterns → report."),
        "steps": [
            {"action": "collect_interactions", "label": "1 · Collect Interactions (keyless)"},
            {"action": "build_relationship_tree", "label": "2 · Tier-1 Relationship Tree"},
            {"action": "explore_deep_relationships", "label": "3 · Depth-2 Expansion Plan"},
            {"action": "analyze_interaction_patterns", "label": "4 · Interaction Patterns"},
            {"action": "final_report_pack", "label": "5 · Report Pack"},
        ],
    },
    "media_intelligence": {
        "name": "Media Intelligence (MK-2)",
        "description": ("Image path → CLIP content (scene/car/person/brand) → "
                        "EXIF GPS location → face signals → place extraction → "
                        "priority score. Real CV; object detection upgrades with "
                        "ultralytics."),
        "steps": [
            {"action": "analyze_image_content_pro", "label": "1 · CLIP Content Analysis"},
            {"action": "extract_image_location", "label": "2 · EXIF GPS Location"},
            {"action": "analyze_faces", "label": "3 · Face Signals"},
            {"action": "extract_locations", "label": "4 · Places → Map"},
            {"action": "score_threat", "label": "5 · Priority Scoring"},
        ],
    },
    "target_social_intel": {
        "name": "Target Social Intelligence (10-stage)",
        "description": ("Profile discovery -> account discovery -> post/reply "
                        "collection -> relationship & closeness -> location "
                        "extraction -> topics -> authorship -> sentiment -> face "
                        "signals -> intelligence report. Keyless social-graph "
                        "path; media/face stages no-op gracefully on a bare handle."),
        "steps": [
            {"action": "auto_detect_search", "label": "1 · Profile Discovery"},
            {"action": "build_social_candidates", "label": "2 · Account Discovery"},
            {"action": "collect_interactions", "label": "3 · Post & Reply Collection"},
            {"action": "analyze_interactions", "label": "4 · Relationship & Closeness"},
            {"action": "extract_locations", "label": "5 · Location Extraction"},
            {"action": "analyze_topics", "label": "6 · Topic & Interest Extraction"},
            {"action": "analyze_stylometry", "label": "7 · Authorship Fingerprint"},
            {"action": "analyze_sentiment", "label": "8 · Sentiment Read"},
            {"action": "analyze_faces", "label": "9 · Face Signals"},
            {"action": "final_report_pack", "label": "10 · Intelligence Report"},
        ],
    },
    "email_full": {
        "name": "Full Email Investigation",
        "description": "Email → Breach → Username → Social → Datasets → Summary",
        "steps": [
            {"action": "search_email", "label": "Email Intelligence"},
            {"action": "extract_username", "label": "Username Extraction"},
            {"action": "search_username", "label": "Social Discovery"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
        ],
    },
    "person_full": {
        "name": "Full Person Investigation",
        "description": "Name → Transliterate → Social → Username Gen → Datasets → Graph",
        "steps": [
            {"action": "search_person", "label": "Person Search"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
        ],
    },
    "username_recon": {
        "name": "Username Reconnaissance",
        "description": "Username → Platform Check → Email Guess → Breach → Graph",
        "steps": [
            {"action": "search_username", "label": "Platform Check"},
            {"action": "guess_email", "label": "Email Guessing"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
        ],
    },
    "deep_ai_investigation": {
        "name": "Deep AI Investigation",
        "description": "Auto-detect → deep search → datasets → threat score → AI intelligence brief",
        "steps": [
            {"action": "auto_detect_search", "label": "Deep Search"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
            {"action": "ai_brief", "label": "AI Intelligence Brief"},
        ],
    },
    "social_interactions": {
        "name": "Social Interaction & Closeness",
        "description": "Username → collect keyless posts/comments/replies → who they're "
                       "closest to (reciprocal/frequent), comment analysis, inner circle",
        "steps": [
            {"action": "collect_interactions", "label": "Collect Interactions (keyless)"},
            {"action": "analyze_interactions", "label": "Closeness & Comment Analysis"},
        ],
    },
    "phone_trace": {
        "name": "Phone Number Trace",
        "description": "Phone → Carrier → Social → Datasets → Timeline",
        "steps": [
            {"action": "search_phone", "label": "Phone Intelligence"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
        ],
    },
    "domain_recon": {
        "name": "Domain Reconnaissance",
        "description": "Domain → DNS → Subdomains → WHOIS → Threat Check",
        "steps": [
            {"action": "search_domain", "label": "Domain Analysis"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
        ],
    },
    "quick_osint": {
        "name": "Quick OSINT Scan",
        "description": "Auto-detect → Search → Datasets → Score",
        "steps": [
            {"action": "auto_detect_search", "label": "Auto-Detect & Search"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Threat Scoring"},
        ],
    },
    "social_candidate_triage": {
        "name": "Social Candidate Triage",
        "description": "Name/username -> candidate accounts -> investigator pinning -> score",
        "steps": [
            {"action": "build_social_candidates", "label": "Candidate Account Builder"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "facebook_profile_pipeline": {
        "name": "Facebook Profile Pipeline",
        "description": "Facebook URL/name -> UID hints -> posts/media cues -> dossier summary",
        "steps": [
            {"action": "facebook_profile_triage", "label": "Facebook Profile Triage"},
            {"action": "extract_locations", "label": "Location Extraction"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "tiktok_profile_pipeline": {
        "name": "TikTok Profile Pipeline",
        "description": "TikTok handle/link -> candidate review -> video/media hooks -> summary",
        "steps": [
            {"action": "tiktok_profile_triage", "label": "TikTok Profile Triage"},
            {"action": "build_social_candidates", "label": "Related Candidate Handles"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "media_forensics_pipeline": {
        "name": "Image/Video/Voice Forensics",
        "description": "Media path/link -> OCR/metadata/keyframes/voice hooks -> safe observations",
        "steps": [
            {"action": "media_safe_observations", "label": "Safe Visual Observations"},
            {"action": "extract_locations", "label": "Location Extraction"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "geo_from_nota": {
        "name": "Nota to Geospatial Map",
        "description": "Pinned notes/evidence -> locations -> heatmap/path-ready outputs",
        "steps": [
            {"action": "extract_locations", "label": "Extract Places"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "final_dossier": {
        "name": "Grand Master Final Dossier",
        "description": "All prior findings -> consolidated profile -> report-ready pack",
        "steps": [
            {"action": "auto_detect_search", "label": "Collect Current Evidence"},
            {"action": "search_datasets", "label": "Dataset Cross-Reference"},
            {"action": "score_threat", "label": "Priority Scoring"},
            {"action": "final_report_pack", "label": "Final Report Pack"},
        ],
    },

    # ── Platform deep-dive blocks ─────────────────────────────────────────
    "facebook_deep": {
        "name": "Facebook Deep Profile",
        "description": "FB link/name -> triage -> collect -> text NLP -> visual cues -> places -> dossier",
        "steps": [
            {"action": "facebook_profile_triage", "label": "Profile Triage"},
            {"action": "collect_facebook", "label": "Collect Profile -> Case Lake"},
            {"action": "post_nlp_analyze", "label": "Post / Text NLP"},
            {"action": "media_safe_observations", "label": "Safe Visual Observations"},
            {"action": "extract_locations", "label": "Places -> Map"},
            {"action": "score_threat", "label": "Priority Scoring"},
            {"action": "build_dossier", "label": "Build Dossier"},
        ],
    },
    "instagram_deep": {
        "name": "Instagram Deep Profile",
        "description": "IG handle -> discovery -> collect -> image psych -> visual cues -> places -> score",
        "steps": [
            {"action": "discover_platform_search", "label": "Platform Discovery"},
            {"action": "collect_instagram", "label": "Collect Profile -> Case Lake"},
            {"action": "image_psych_analyze", "label": "Image Behavioural Profiler"},
            {"action": "media_safe_observations", "label": "Safe Visual Observations"},
            {"action": "extract_locations", "label": "Places -> Map"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "youtube_creator": {
        "name": "YouTube Creator Profile",
        "description": "Channel -> collect -> video segments -> text NLP -> score",
        "steps": [
            {"action": "collect_youtube", "label": "Collect Channel -> Case Lake"},
            {"action": "video_segment_analyze", "label": "Video Segment Analyzer"},
            {"action": "post_nlp_analyze", "label": "Description / Text NLP"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "github_developer": {
        "name": "GitHub Developer Profile",
        "description": "Handle -> collect activity -> platform check -> free sources -> entity -> score",
        "steps": [
            {"action": "collect_github", "label": "Collect GitHub Activity"},
            {"action": "search_username", "label": "Cross-Platform Username Check"},
            {"action": "free_sources", "label": "Free Keyless Sources Sweep"},
            {"action": "wikidata_entity", "label": "Wikidata Entity Intel"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },

    # ── Media forensics blocks ────────────────────────────────────────────
    "image_forensics_deep": {
        "name": "Image Forensics Deep",
        "description": "Image path -> safe observations -> psych profiler -> places -> score",
        "steps": [
            {"action": "media_safe_observations", "label": "Safe Visual Observations"},
            {"action": "image_psych_analyze", "label": "Image Behavioural Profiler"},
            {"action": "extract_locations", "label": "Places -> Map"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "video_intel_deep": {
        "name": "Video Intelligence Deep",
        "description": "Video path -> segment analysis -> places -> score -> dossier",
        "steps": [
            {"action": "video_segment_analyze", "label": "Video Segment Analyzer"},
            {"action": "extract_locations", "label": "Places -> Map"},
            {"action": "score_threat", "label": "Priority Scoring"},
            {"action": "build_dossier", "label": "Build Dossier"},
        ],
    },

    # ── Identity / due-diligence blocks ───────────────────────────────────
    "email_to_identity": {
        "name": "Email -> Identity",
        "description": "Email -> breach index -> username -> social -> free sources -> entity -> score",
        "steps": [
            {"action": "search_email", "label": "Email Intelligence"},
            {"action": "breach_index_check", "label": "Local Breach Index"},
            {"action": "extract_username", "label": "Username Extraction"},
            {"action": "search_username", "label": "Social Discovery"},
            {"action": "free_sources", "label": "Free Keyless Sources Sweep"},
            {"action": "wikidata_entity", "label": "Wikidata Entity Intel"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "username_to_person": {
        "name": "Username -> Person",
        "description": "Username -> platforms -> email guess -> email intel -> entity -> score",
        "steps": [
            {"action": "search_username", "label": "Platform Check"},
            {"action": "guess_email", "label": "Email Guessing"},
            {"action": "search_email", "label": "Email Intelligence"},
            {"action": "wikidata_entity", "label": "Wikidata Entity Intel"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "person_due_diligence": {
        "name": "Person Due Diligence",
        "description": "Name -> web -> entity -> sanctions/PEP -> free sources -> datasets -> dossier",
        "steps": [
            {"action": "search_person", "label": "Person Web Search"},
            {"action": "wikidata_entity", "label": "Wikidata Entity Intel"},
            {"action": "sanctions_screen", "label": "Sanctions / PEP Screening"},
            {"action": "free_sources", "label": "Free Keyless Sources Sweep"},
            {"action": "search_datasets", "label": "Authorized Datasets"},
            {"action": "score_threat", "label": "Priority Scoring"},
            {"action": "build_dossier", "label": "Build Dossier"},
        ],
    },
    "sanctions_pep_screening": {
        "name": "Sanctions / PEP Screening",
        "description": "Name -> entity (PEP flag) -> local sanctions screen -> score",
        "steps": [
            {"action": "wikidata_entity", "label": "Wikidata Entity (PEP flag)"},
            {"action": "sanctions_screen", "label": "Local Sanctions / PEP Screen"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },

    # ── Infrastructure / exposure blocks ──────────────────────────────────
    "domain_infrastructure": {
        "name": "Domain Infrastructure",
        "description": "Domain -> analysis -> free sources (CT/DNS/Wayback/HackerTarget) -> datasets -> score",
        "steps": [
            {"action": "search_domain", "label": "Domain Analysis"},
            {"action": "free_sources", "label": "Free Keyless Sources Sweep"},
            {"action": "search_datasets", "label": "Authorized Datasets"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "breach_exposure": {
        "name": "Breach Exposure Check",
        "description": "Email/username -> local breach index -> email intel -> datasets -> score",
        "steps": [
            {"action": "breach_index_check", "label": "Local Breach Index"},
            {"action": "search_email", "label": "Email / Exposure Intelligence"},
            {"action": "search_datasets", "label": "Authorized Datasets"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },
    "phone_egypt_deep": {
        "name": "Egypt Phone Deep",
        "description": "Phone -> intelligence -> Egypt intel -> datasets -> score",
        "steps": [
            {"action": "search_phone", "label": "Phone Intelligence"},
            {"action": "egypt_phone_intel", "label": "Egypt Phone Intelligence"},
            {"action": "search_datasets", "label": "Authorized Datasets"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },

    # ── Model-driven analysis blocks ──────────────────────────────────────
    "arabic_text_triage": {
        "name": "Arabic Text Triage",
        "description": "Text -> language -> dialect -> tone -> topics -> contacts",
        "steps": [
            {"action": "analyze_language", "label": "Language Detect"},
            {"action": "analyze_arabic", "label": "Arabic Dialect"},
            {"action": "analyze_tone", "label": "Emoji / Tone"},
            {"action": "analyze_topics", "label": "Topic Keywords"},
        ],
    },
    "image_content_triage": {
        "name": "Image Content Triage",
        "description": "Image path -> CLIP content tags -> faces -> EXIF/GPS -> places",
        "steps": [
            {"action": "analyze_image_content", "label": "CLIP Content Tags"},
            {"action": "analyze_faces", "label": "Face Presence"},
            {"action": "analyze_image_meta", "label": "EXIF / GPS"},
            {"action": "extract_locations", "label": "Places -> Map"},
        ],
    },
    "media_transcribe_analyze": {
        "name": "Media Transcribe & Analyze",
        "description": "Audio/video -> transcript -> language -> topics -> score",
        "steps": [
            {"action": "transcribe_media", "label": "Whisper Transcribe"},
            {"action": "analyze_language", "label": "Language Detect"},
            {"action": "analyze_topics", "label": "Topic Keywords"},
            {"action": "score_threat", "label": "Priority Scoring"},
        ],
    },

    # ── Grand fusion ──────────────────────────────────────────────────────
    "grandmaster_fusion": {
        "name": "Grandmaster Fusion",
        "description": "Auto-detect -> free sources -> entity -> sanctions -> datasets -> cross-case -> report",
        "steps": [
            {"action": "auto_detect_search", "label": "Auto-Detect & Search"},
            {"action": "free_sources", "label": "Free Keyless Sources Sweep"},
            {"action": "wikidata_entity", "label": "Wikidata Entity Intel"},
            {"action": "sanctions_screen", "label": "Sanctions / PEP Screening"},
            {"action": "search_datasets", "label": "Authorized Datasets"},
            {"action": "cross_case_check", "label": "Cross-Case Memory"},
            {"action": "score_threat", "label": "Priority Scoring"},
            {"action": "final_report_pack", "label": "Final Report Pack"},
        ],
    },
}


def instantiate_template(pipeline_id: str, new_name: str | None = None) -> dict:
    """Copy a built-in template into the editable custom pipeline store so the
    investigator can run it as-is or tweak its steps in the Composer."""
    preset = PIPELINES.get(pipeline_id)
    if not preset:
        raise KeyError(f"Unknown template: {pipeline_id}")
    from core.pipeline.custom_pipeline_store import save_pipeline
    steps = [
        {"action": s["action"], "label": s.get("label", s["action"]),
         "input": s.get("input", "query" if i == 0 else "previous")}
        for i, s in enumerate(preset["steps"])
    ]
    return save_pipeline(new_name or preset["name"], steps)


class PipelineExecutor:
    """
    Executes investigation pipelines step by step.
    Each step produces results that feed into the next.
    """

    def __init__(self, workspace=None):
        self._workspace = workspace
        self._results = []
        self._current_step = 0
        self._total_steps = 0

    def execute_pipeline(self, pipeline_id: str, query: str,
                         progress_callback: Callable = None,
                         result_callback: Callable = None,
                         case_id: int = 1,
                         stage_callback: Callable = None) -> list:
        """Execute a named pipeline.

        ``stage_callback(stage_report)`` (optional) is invoked as each stage
        finishes with a structured record — status / runtime / output count /
        confidence / logs — so the UI can show real per-stage telemetry instead
        of just a progress bar. The full list is also kept on ``stage_reports``.
        """
        self._case_id = case_id
        pipeline = PIPELINES.get(pipeline_id)
        if not pipeline:
            return [{"source": "Pipeline", "status": "error",
                      "title": f"Unknown pipeline: {pipeline_id}"}]

        steps = pipeline["steps"]
        self._total_steps = len(steps)
        self._current_step = 0
        all_results = []
        self.stage_reports: list[dict] = []
        # Expose results live so later steps (threat scoring, AI brief, report
        # pack) can synthesize everything found so far, not just the final state.
        self._results = all_results

        for step in steps:
            self._current_step += 1
            if progress_callback:
                progress_callback(step["label"], self._current_step, self._total_steps)

            started = time.monotonic()
            status, error = "ok", ""
            step_results = []
            try:
                step_results = self._execute_step(step["action"], query) or []
                all_results.extend(step_results)

                if result_callback:
                    for r in step_results:
                        result_callback(r)

                # Feed into workspace
                if self._workspace:
                    self._workspace.add_search_results_as_evidence(
                        query, step["action"], step_results
                    )
                status = "ok" if step_results else "empty"

            except Exception as e:
                logger.error(f"Pipeline step {step['label']} failed: {e}")
                status, error = "error", str(e)
                all_results.append({
                    "source": f"Pipeline: {step['label']}",
                    "status": "error",
                    "title": f"Step failed: {step['label']}",
                    "description": str(e),
                })

            # ── structured per-stage telemetry (Phase 5) ──────────────────
            runtime = round(time.monotonic() - started, 3)
            found = [r for r in step_results if r.get("status") == "found"]
            confs = [r["confidence"] for r in step_results
                     if isinstance(r.get("confidence"), (int, float))]
            report = {
                "step": self._current_step,
                "total": self._total_steps,
                "label": step["label"],
                "action": step["action"],
                "status": status,
                "runtime_s": runtime,
                "output_count": len(step_results),
                "found_count": len(found),
                "confidence": round(sum(confs) / len(confs), 1) if confs else None,
                "logs": [f"{step['action']} → {len(step_results)} result(s) "
                         f"({len(found)} found) in {runtime}s"
                         + (f"  ERROR: {error}" if error else "")],
            }
            self.stage_reports.append(report)
            if stage_callback:
                stage_callback(report)

        self._results = all_results
        return all_results

    def _execute_step(self, action: str, query: str) -> list:
        """Execute a single pipeline step."""

        if action == "search_email":
            from core.engine.email_enricher import EmailEnricher
            return EmailEnricher().analyze(query)

        elif action == "search_person":
            from core.engine.person_search import PersonSearchEngine
            return PersonSearchEngine().search(query)

        elif action == "search_username":
            from core.engine.username_checker import UsernameChecker
            checker = UsernameChecker(timeout=8, max_concurrent=15)
            return checker.check_all(query)

        elif action == "search_phone":
            from core.engine.phone_engine import PhoneEngine
            return PhoneEngine().analyze(query)

        elif action == "search_domain":
            from core.engine.domain_analyzer import DomainAnalyzer
            return DomainAnalyzer().analyze(query)

        elif action == "search_datasets":
            from core.engine.local_dataset_engine import LocalDatasetEngine
            return LocalDatasetEngine().search_all(query)

        elif action == "auto_detect_search":
            return self._auto_detect_and_search(query)

        elif action == "extract_username":
            # Extract username from email
            if "@" in query:
                username = query.split("@")[0]
                return [{
                    "source": "Username Extraction",
                    "status": "found",
                    "title": f"Extracted username: {username}",
                    "description": f"Username '{username}' extracted from email '{query}'",
                    "extra": {"username": username},
                }]
            return []

        elif action == "guess_email":
            # Guess common email addresses from username
            results = []
            for domain in ["gmail.com", "yahoo.com", "outlook.com", "protonmail.com"]:
                results.append({
                    "source": "Email Guessing",
                    "status": "unknown",
                    "title": f"Possible email: {query}@{domain}",
                    "description": f"Generated from username '{query}'",
                    "verification": "candidate_only",
                })
            return results

        elif action == "score_threat":
            from core.intelligence.threat_scorer import ThreatScorer
            scorer = ThreatScorer()
            score = scorer.score_results(query, self._results)
            return [{
                "source": "Threat Scoring",
                "status": "found",
                "title": f"Threat Score: {score['priority'].upper()}",
                "description": score.get("summary", ""),
                "extra": score,
            }]

        elif action == "build_social_candidates":
            from core.engine.candidate_builder import SocialCandidateBuilder
            return SocialCandidateBuilder.build(query)

        elif action == "discover_platform_search":
            from core.engine.platform_discovery import PlatformDiscoveryEngine
            from core.security.proxy_manager import ProxyManager
            pm = ProxyManager()
            cards = []
            engine = PlatformDiscoveryEngine(proxy_manager=pm, timeout=12)
            engine.discover_with_callback(query, emit=cards.append, max_per_platform=8)
            return cards

        elif action == "facebook_profile_triage":
            return [{
                "source": "Facebook Profile Pipeline",
                "status": "candidate",
                "verification": "candidate_review",
                "category": "facebook_profile",
                "title": f"Facebook profile triage: {query}",
                "url": query if "facebook.com" in query else f"https://www.facebook.com/search/people/?q={query}",
                "description": "Review and pin the correct Facebook account before deeper agent execution.",
            }]

        elif action == "tiktok_profile_triage":
            handle = query.strip().lstrip("@")
            return [{
                "source": "TikTok Profile Pipeline",
                "status": "candidate",
                "verification": "candidate_review",
                "category": "tiktok_profile",
                "title": f"TikTok profile triage: {handle}",
                "url": query if "tiktok.com" in query else f"https://www.tiktok.com/@{handle}",
                "description": "Review and pin the correct TikTok account before video/media agents run.",
            }]

        elif action == "media_safe_observations":
            from core.ai.safe_visual_observer import SafeVisualObserver
            return [SafeVisualObserver().observe(query)]

        elif action == "extract_locations":
            from core.geo.place_extractor import PlaceExtractor
            return PlaceExtractor().extract_from_text(query)

        elif action in ("collect_tiktok", "collect_facebook", "collect_instagram", "collect_youtube", "collect_github"):
            from core.collectors import COLLECTOR_MAP
            key = action.replace("collect_", "")
            cls = COLLECTOR_MAP.get(key)
            if not cls:
                return []
            case_id = getattr(self, "_case_id", 1)
            payload = cls(case_id=case_id).run(query)
            return cls(case_id=case_id).to_search_results(payload)

        elif action == "dataset_index_search":
            from core.datasets.dataset_indexer import DatasetIndexer
            return DatasetIndexer().search(query)

        elif action == "image_psych_analyze":
            from core.media.image_psych_profiler import ImagePsychProfiler
            report = ImagePsychProfiler().analyze(query)
            return [{
                "source": "Image Psych Profiler",
                "status": "found",
                "title": "Image behavioral analysis",
                "description": "; ".join(report.get("observations", [])[:3]),
                "raw_data": report,
            }]

        elif action == "post_nlp_analyze":
            from core.intelligence.post_nlp_profiler import PostNlpProfiler
            report = PostNlpProfiler().analyze_text(query)
            return [{
                "source": "Post NLP",
                "status": "found",
                "title": "Text NLP analysis",
                "description": f"Keywords: {len(report.get('keywords', []))}",
                "raw_data": report,
            }]

        elif action == "video_segment_analyze":
            from core.media.video_segment_analyzer import VideoSegmentAnalyzer
            return VideoSegmentAnalyzer().analyze(query)

        elif action == "build_dossier":
            from core.reports.dossier_composer import DossierComposer
            case_id = getattr(self, "_case_id", 1)
            result = DossierComposer(case_id).build(query=query)
            return [{
                "source": "Dossier Composer",
                "status": "found",
                "category": "final_dossier",
                "title": "Investigation dossier generated",
                "description": result.get("html_path", ""),
                "raw_data": result,
            }]

        elif action == "egypt_phone_intel":
            from core.intelligence.egypt_intel import EgyptIntelEngine
            report = EgyptIntelEngine().analyze_phone(query)
            return [{
                "source": "Egypt Intel",
                "status": "found",
                "title": "Egypt phone intelligence",
                "raw_data": report,
            }]

        elif action == "cross_case_check":
            from core.intelligence.cross_case_memory import CrossCaseMemory
            overlaps = CrossCaseMemory(getattr(self, "_case_id", 1)).find_overlaps(query)
            if not overlaps:
                return [{
                    "source": "Cross-Case Memory",
                    "status": "not_found",
                    "title": "No cross-case overlaps",
                }]
            return [{
                "source": "Cross-Case Memory",
                "status": "found",
                "title": f"Overlap: {o.get('msg', '')[:80]}",
                "raw_data": o,
            } for o in overlaps]

        elif action == "final_report_pack":
            return [{
                "source": "Grand Master Fusion",
                "status": "found",
                "category": "final_dossier",
                "title": "Final dossier pack ready",
                "description": "Collected findings are ready for the Reports page and structured report composer.",
                "extra": {"results_count": len(self._results), "query": query},
            }]

        elif action == "wikidata_entity":
            from core.collectors.wikidata_collector import WikidataCollector
            return WikidataCollector().search(query)

        elif action == "sanctions_screen":
            from core.engine.sanctions_index import SanctionsIndex
            return SanctionsIndex().screen(query)

        elif action == "breach_index_check":
            from core.engine.breach_index import LocalBreachIndex
            hit = LocalBreachIndex().as_result(query)
            return [hit] if hit else [{
                "source": "Local Breach Index",
                "status": "not_found",
                "title": "No local breach-index match",
                "description": "Identifier not present in the operator's local hash index.",
            }]

        elif action == "free_sources":
            from core.collectors.free_source_aggregator import FreeSourceAggregator
            return FreeSourceAggregator().collect(self._detect_type(query), query)

        elif action == "deep_search":
            from core.engine.search_orchestrator import SearchOrchestrator
            outcome = SearchOrchestrator().run(self._detect_type(query), query, max_depth=1)
            return list(outcome.get("results", [])) + list(outcome.get("summary", []))

        elif action == "collect_interactions":
            from core.collectors.social_interactions import gather_interactions
            bundle = gather_interactions(query)
            self._interaction_bundle = bundle
            n_int, n_cm = len(bundle["interactions"]), len(bundle["comments"])
            return [{
                "source": "Social Interactions",
                "status": "found" if (n_int or n_cm) else "not_found",
                "category": "interaction",
                "title": f"Collected interactions for {query}",
                "description": (f"{len(bundle['posts'])} posts, {n_cm} comments, {n_int} interactions "
                                f"from {', '.join(bundle['sources']) or 'no keyless source'}"),
                "raw_data": {"interaction_bundle": bundle},
            }]

        elif action == "ai_brief":
            from core.intelligence.ai_analyst import AIAnalyst
            res = [r for r in (getattr(self, "_results", []) or []) if isinstance(r, dict)]
            out = AIAnalyst().narrative(res, target=query, use_llm=True)
            return [{
                "source": f"AI Analyst ({out['engine']})",
                "status": "found",
                "category": "ai_brief",
                "title": f"AI intelligence brief ({out['engine']})",
                "description": (out["text"] or "")[:500],
                "raw_data": {"engine": out["engine"], "narrative": out["text"],
                             "brief": out["brief"]},
            }]

        elif action == "analyze_interactions":
            from core.ai.analyzers import AnalyzerRegistry
            bundle = getattr(self, "_interaction_bundle", None)
            if not isinstance(bundle, dict):
                from core.collectors.social_interactions import gather_interactions
                bundle = gather_interactions(query)
            return [AnalyzerRegistry.run(mid, bundle) for mid in (
                "relationship_closeness", "comment_analysis", "inner_circle",
                "interaction_reciprocity", "reply_network", "frequent_contacts",
                "interaction_summary", "coordinated_behavior", "authenticity_summary")]

        elif action in _ACTION_TO_ANALYZER:
            from core.ai.analyzers import AnalyzerRegistry
            return [AnalyzerRegistry.run(_ACTION_TO_ANALYZER[action], query)]

        return [{
            "source": "Pipeline",
            "status": "error",
            "title": f"Unknown pipeline action: {action}",
            "description": "This action is not implemented in the pipeline engine.",
        }]

    @staticmethod
    def _detect_type(query: str) -> str:
        """Best-effort query-type detection for free-source routing."""
        q = (query or "").strip()
        if "@" in q and "." in q.split("@")[-1]:
            return "keyword"  # aggregator has no email route; keyword is safe
        if q.startswith("http") or ("." in q and " " not in q):
            return "domain"
        if " " in q:
            return "person"
        return "username"

    def _auto_detect_and_search(self, query: str) -> list:
        """Auto-detect query type and run appropriate search."""
        import re
        if re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', query):
            from core.engine.email_enricher import EmailEnricher
            return EmailEnricher().analyze(query)
        elif re.match(r'^\+?\d[\d\s().-]{6,}\d$', query):
            from core.engine.phone_engine import PhoneEngine
            return PhoneEngine().analyze(query)
        elif " " in query:
            from core.engine.person_search import PersonSearchEngine
            return PersonSearchEngine().search(query)
        else:
            from core.engine.username_checker import UsernameChecker
            return UsernameChecker(timeout=8).check_all(query)

    def list_templates(self) -> list[dict]:
        """Built-in ready-made templates the user can run or instantiate."""
        return [
            {"id": pid, "name": p["name"], "description": p["description"],
             "steps": len(p["steps"])}
            for pid, p in PIPELINES.items()
        ]

    def get_available_pipelines(self) -> list[dict]:
        """List built-in presets and user-wired pipelines."""
        out = [
            {
                "id": pid,
                "name": p["name"],
                "description": p["description"],
                "steps": len(p["steps"]),
                "manual_only": False,
            }
            for pid, p in PIPELINES.items()
        ]
        try:
            from core.pipeline.custom_pipeline_store import list_pipelines
            for doc in list_pipelines():
                out.append({
                    "id": doc["id"],
                    "name": f"★ {doc.get('name', doc['id'])}",
                    "description": doc.get("description", "User-wired pipeline"),
                    "steps": len(doc.get("steps", [])),
                    "manual_only": True,
                })
        except Exception:
            pass
        return out
