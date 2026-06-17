"""
ONIX — Relationship Intelligence Models (MK-2 Tier 3)
=====================================================

Analyzer wrappers over the pure ``core.intelligence.relationship_tree`` engine.
They turn collected engagement (comments / likes / photos / mutual friends /
interaction edges) into a weighted relationship tree, the target's behavioural
interaction patterns, and a depth-2 expansion plan.

All pure (no network), free/keyless, and plug into the same AnalyzerRegistry /
pipelines / CLI as every other model. A bare username is accepted too: the model
self-collects a keyless interaction bundle (HN/Mastodon/Bluesky/Lemmy) and scores
that — so it "just works" from the Models page.
"""
from __future__ import annotations

from core.ai.analyzers import BaseAnalyzer
from core.intelligence.relationship_tree import (
    analyze_interaction_patterns,
    build_relationship_tree,
    explore_depth_two,
)


def _as_bundle(payload):
    """Return (target, bundle). Accept a ready bundle dict or a bare username."""
    if isinstance(payload, dict):
        target = str(payload.get("target") or payload.get("username")
                     or payload.get("query") or "").strip()
        # already a relationship/interaction bundle
        if any(k in payload for k in
               ("comments", "likes", "reactions", "photos", "tagged",
                "mutual_friends", "interactions", "posts")):
            return target, payload
        # bare {"username": "..."} → self-collect keyless
        if target:
            return target, _gather(target)
        return target, {}
    if isinstance(payload, str):
        q = payload.strip()
        if not q or q.lower() == "test":
            return q, {}
        return q, _gather(q)
    return "", {}


def _gather(username: str) -> dict:
    try:
        from core.collectors.social_interactions import gather_interactions
        return gather_interactions(username)
    except Exception:
        return {"target": username}


class RelationshipTreeBuilder(BaseAnalyzer):
    id = "relationship_tree_builder"
    task = "relationship_intel"
    name_en = "Relationship Strength Tree"
    name_ar = "شجرة قوة العلاقات"
    category = "relationship"

    def analyze(self, payload) -> dict:
        target, bundle = _as_bundle(payload)
        tree = build_relationship_tree(target, bundle)
        rels = tree["relationships"]
        if not rels:
            return self._result(
                "No relationships scored",
                "No engagement (comments/likes/photos/interactions) was available "
                "to score. Provide a collected bundle or a username with public "
                "keyless activity.",
                tree, status="not_found")
        top = rels[0]
        strong = tree["strong_ties"]
        desc = (f"Top tie: {top['person']} ({top['strength']:.2f}, {top['type']}). "
                f"{len(strong)} strong / {tree['total_people']} people scored.")
        return self._result(
            f"Relationship tree: {tree['total_people']} people, "
            f"{len(strong)} close",
            desc, tree, status="found")


class InteractionPatternAnalyzer(BaseAnalyzer):
    id = "interaction_pattern_analyzer"
    task = "relationship_intel"
    name_en = "Interaction Pattern Analyzer"
    name_ar = "محلل أنماط التفاعل"
    category = "relationship"

    def analyze(self, payload) -> dict:
        target, bundle = _as_bundle(payload)
        pat = analyze_interaction_patterns(target, bundle)
        if not pat["conversations_observed"] and not any(pat["by_month"].values()):
            return self._result(
                "No interaction patterns",
                "No dated interactions/comments to derive patterns from.",
                pat, status="not_found")
        return self._result(
            f"Interaction style: {pat['initiation_style']}",
            (f"{pat['conversations_observed']} conversations; target initiates "
             f"{int(pat['initiation_ratio'] * 100)}% of the time; peak hour "
             f"{pat['peak_hour_utc']} UTC."),
            pat, status="found")


class DeepRelationshipExplorer(BaseAnalyzer):
    id = "deep_relationship_explorer"
    task = "relationship_intel"
    name_en = "Deep Relationship Explorer (Depth-2)"
    name_ar = "مستكشف العلاقات العميق (المستوى الثاني)"
    category = "relationship"

    def analyze(self, payload) -> dict:
        target, bundle = _as_bundle(payload)
        tree = build_relationship_tree(target, bundle)
        deep = explore_depth_two(target, tree, bundle)
        if not deep["expandable_nodes"]:
            return self._result(
                "No tier-1 nodes to expand",
                "No close/friend tier-1 ties were found to expand into depth-2.",
                deep, status="not_found")
        return self._result(
            f"Depth-2 plan: {deep['tier1_count']} expandable, "
            f"{len(deep['likely_bridges'])} bridges",
            (f"Expandable: {', '.join(deep['expandable_nodes'][:5])}. "
             f"Likely bridges: {', '.join(deep['likely_bridges']) or 'none yet'}."),
            deep, status="found")


ANALYZERS = [
    RelationshipTreeBuilder,
    InteractionPatternAnalyzer,
    DeepRelationshipExplorer,
]
