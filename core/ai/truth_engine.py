# 📁 FILE: core/ai/truth_engine.py
"""
ONIX — Truth Engine (Confidence Scoring + Semantic Contradiction Detection)
Commandment 3: AI Honesty — evaluate_claim() returns a full provenance dict.
Commandment 13: Observability — structured logging at every decision point.
Commandment 14: Deterministic — THRESHOLDS and model versions documented.
"""
import time
import logging

import networkx as nx

from core.standards.ai_provenance import build_provenance

logger = logging.getLogger(__name__)

try:
    import torch
except ImportError:
    torch = None

try:
    from transformers import pipeline as hf_pipeline
except ImportError:
    hf_pipeline = None


class TruthEngine:
    """
    Confidence Scoring Engine using source trust weights, cross-validation,
    and optional Semantic NLP contradiction analysis.

    When the NLP model is unavailable the engine falls back to rule-based
    contradiction detection and records the fallback in the provenance dict.
    """

    MODEL_NAME = "roberta-large-mnli"
    MODEL_VERSION = "v1.0.0"

    THRESHOLDS = {
        "verification_confidence": 0.75,   # minimum score to mark a claim as verified
        "base_trust_weight": 0.6,          # weight for source trust in final score
        "cross_val_weight": 0.4,           # weight for cross-validation score
        "semantic_penalty_max": 1.0,       # ceiling for contradiction penalty
        "corroboration_boost": 0.2,        # score boost per corroborating edge
        "high_confidence_edge": 0.8,       # edge confidence threshold for rule-based penalty
        "rule_penalty": 0.3,               # rule-based contradiction penalty
        "semantic_penalty_scale": 0.4,     # scaling factor for NLP contradiction score
    }

    SOURCE_TRUST_WEIGHTS: dict[str, float] = {
        "haveibeenpwned": 0.95,
        "hunter.io": 0.85,
        "shodan": 0.90,
        "twitter_api": 0.60,
        "telegram_scraping": 0.40,
        "darkweb_dump": 0.70,
    }

    def __init__(self):
        self._nlp_model = None
        self._nlp_loaded = False

    def _load_nlp_model(self):
        """Lazy-load the NLP model (Commandment 11 — no eager loading)."""
        if self._nlp_loaded:
            return

        self._nlp_loaded = True  # set before attempt to avoid retry loops
        if hf_pipeline is None:
            logger.warning("truth_engine_nlp_unavailable reason=transformers_not_installed")
            return

        # local_files_only=True on both tokenizer and model means we NEVER block
        # on a ~1.4GB download. If the model is not already cached locally, this
        # raises immediately and the engine falls back to the rule-based scorer —
        # keeping the tool free and responsive with no surprise network downloads.
        try:
            from transformers import (
                AutoModelForSequenceClassification,
                AutoTokenizer,
            )
            device = 0 if torch is not None and torch.cuda.is_available() else -1
            tokenizer = AutoTokenizer.from_pretrained(self.MODEL_NAME, local_files_only=True)
            model = AutoModelForSequenceClassification.from_pretrained(
                self.MODEL_NAME, local_files_only=True
            )
            self._nlp_model = hf_pipeline(
                "text-classification", model=model, tokenizer=tokenizer, device=device
            )
            logger.info("truth_engine_nlp_loaded model=%s device=%d", self.MODEL_NAME, device)
        except Exception as exc:
            logger.info(
                "truth_engine_nlp_not_cached model=%s — using rule-based fallback (%s)",
                self.MODEL_NAME, type(exc).__name__,
            )

    def evaluate_claim(self, claim: dict, existing_knowledge_graph: nx.Graph) -> dict:
        """
        Evaluate the veracity of a claim against an existing knowledge graph.

        Args:
            claim: Dict with keys 'subject', 'predicate', 'object', 'source'
            existing_knowledge_graph: NetworkX DiGraph of known facts

        Returns:
            Provenance dict (Commandment 3) with 'result' containing detailed metrics
        """
        start = time.time()
        logger.info(
            "truth_engine_evaluate_started subject=%s predicate=%s",
            claim.get("subject"),
            claim.get("predicate"),
        )

        self._load_nlp_model()
        fallback_reason = "" if self._nlp_model else "nlp_model_unavailable_using_rule_based"

        base_trust = self._get_base_trust(claim.get("source", "unknown"))
        cross_val_score = self._cross_validate(claim, existing_knowledge_graph)
        combined = (
            base_trust * self.THRESHOLDS["base_trust_weight"]
            + cross_val_score * self.THRESHOLDS["cross_val_weight"]
        )

        contradiction_penalty = self._check_semantic_contradictions(claim, existing_knowledge_graph)
        final_confidence = max(0.0, combined - contradiction_penalty)

        result_payload = {
            "claim": claim,
            "is_verified": final_confidence > self.THRESHOLDS["verification_confidence"],
            "metrics": {
                "base_trust": round(base_trust, 4),
                "cross_validation": round(cross_val_score, 4),
                "combined_confidence": round(combined, 4),
                "contradiction_penalty": round(contradiction_penalty, 4),
            },
        }

        provenance = build_provenance(
            result=result_payload,
            inference_source="local_model" if self._nlp_model else "heuristic",
            model_name=self.MODEL_NAME if self._nlp_model else "rule-based-trust-graph",
            confidence_score=final_confidence,
            thresholds_used=self.THRESHOLDS,
            model_version=self.MODEL_VERSION,
            fallback_reason=fallback_reason,
            execution_start=start,
        )

        logger.info(
            "truth_engine_evaluate_completed subject=%s confidence=%.4f verified=%s exec_ms=%.1f",
            claim.get("subject"),
            final_confidence,
            result_payload["is_verified"],
            provenance["execution_time_ms"],
        )
        return provenance

    def _get_base_trust(self, source: str) -> float:
        return self.SOURCE_TRUST_WEIGHTS.get(source.lower(), 0.5)

    def _cross_validate(self, claim: dict, graph: nx.Graph) -> float:
        if not graph.has_node(claim.get("subject")):
            return 0.5
        corroborations = sum(
            1
            for u, v, data in graph.edges(data=True)
            if (
                u == claim["subject"]
                and data.get("predicate") == claim.get("predicate")
                and v == claim.get("object")
            )
        )
        return min(1.0, 0.5 + corroborations * self.THRESHOLDS["corroboration_boost"])

    def _check_semantic_contradictions(self, claim: dict, graph: nx.Graph) -> float:
        penalty = 0.0
        subject = claim.get("subject")
        predicate = claim.get("predicate")
        obj = claim.get("object")

        if not graph.has_node(subject):
            return penalty

        for u, v, data in graph.edges(data=True):
            if u != subject or data.get("predicate") != predicate or v == obj:
                continue

            if self._nlp_model and isinstance(v, str) and isinstance(obj, str):
                premise = f"{subject} is located at {v}"
                hypothesis = f"{subject} is located at {obj}"
                try:
                    nlp_result = self._nlp_model(f"{premise} </s></s> {hypothesis}")[0]
                    if nlp_result["label"] == "CONTRADICTION":
                        penalty += self.THRESHOLDS["semantic_penalty_scale"] * nlp_result["score"]
                except Exception as exc:
                    logger.warning("truth_engine_nlp_inference_failed error=%s", exc)
            else:
                if data.get("confidence", 0) > self.THRESHOLDS["high_confidence_edge"]:
                    penalty += self.THRESHOLDS["rule_penalty"]

        return min(self.THRESHOLDS["semantic_penalty_max"], penalty)
