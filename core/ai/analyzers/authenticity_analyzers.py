"""
ONIX — Authenticity & Coordination Models (sockpuppet / disinfo)
================================================================

Surfaces the keyless inauthentic-behaviour signals from
``core.intelligence.authenticity_analyzer`` as standard analyzer models. They
consume the same interaction bundle as the interaction family (a bundle, or a
bare username they self-gather), so they "just work" from the Models page / CLI.
"""
from __future__ import annotations

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.interaction_analyzers import _resolve_bundle
from core.intelligence.authenticity_analyzer import analyze_authenticity


class _AuthBase(BaseAnalyzer):
    task = "risk"
    category = "risk"

    def _assess(self, payload):
        bundle, _ = _resolve_bundle(payload)
        return analyze_authenticity(bundle), bundle

    def _has_data(self, bundle) -> bool:
        return bool(bundle.get("interactions") or bundle.get("comments") or bundle.get("posts"))

    def _no_data(self, bundle):
        return self._result(
            "No interaction data to assess",
            "Pass a username (Hacker News / Mastodon / Bluesky / Lemmy) or a collected bundle.",
            {"target": bundle.get("target", "")},
            status="not_found" if self._has_data(bundle) else "unknown",
        )


class BotLikelihood(_AuthBase):
    id = "bot_likelihood"
    name_en = "Bot Likelihood"
    name_ar = "احتمالية الأتمتة"

    def analyze(self, payload) -> dict:
        rep, bundle = self._assess(payload)
        if not self._has_data(bundle):
            return self._no_data(bundle)
        b = rep["bot"]
        return self._result(
            f"Bot likelihood: {b['score']}/100 ({b['verdict']})",
            "; ".join(b["flags"]) or "No strong automation signals (duplication, cadence, saturation).",
            {"bot": b, "target": rep["target"]},
        )


class CoordinatedBehavior(_AuthBase):
    id = "coordinated_behavior"
    name_en = "Coordinated Behavior"
    name_ar = "سلوك منسّق"

    def analyze(self, payload) -> dict:
        rep, bundle = self._assess(payload)
        if not bundle.get("interactions"):
            return self._no_data(bundle)
        c = rep["coordination"]
        return self._result(
            f"Coordination: {c['score']}/100 ({c['verdict']}) across "
            f"{rep['overall']['peers_examined']} account(s)",
            "; ".join(c["flags"]) or "No coordination signals among interacting accounts.",
            {"coordination": c, "target": rep["target"]},
        )


class AuthenticitySummary(_AuthBase):
    id = "authenticity_summary"
    name_en = "Authenticity Summary"
    name_ar = "ملخّص الأصالة"

    def analyze(self, payload) -> dict:
        rep, bundle = self._assess(payload)
        if not self._has_data(bundle):
            return self._no_data(bundle)
        o = rep["overall"]
        return self._result(
            f"Authenticity risk: {o['verdict']} (suspicion {o['suspicion']}/100)",
            f"Bot {rep['bot']['score']} ({rep['bot']['verdict']}) · "
            f"Coordination {rep['coordination']['score']} ({rep['coordination']['verdict']})",
            {"authenticity": rep},
        )


ANALYZERS = [
    BotLikelihood,
    CoordinatedBehavior,
    AuthenticitySummary,
]
