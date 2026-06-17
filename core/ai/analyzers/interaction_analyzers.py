"""
ONIX — Interaction & Comment Intelligence Models
================================================

The model family that "goes into each post, its comments and its interactions"
and derives **how close the target is to the people they engage with** — exactly
the closeness ("قرابة") an investigator infers from who replies to whom, how
often, whether it is mutual, and how recently.

Unlike the pure ``entity_graph`` family (which correlates identifiers across
search-result rows), this family consumes a real **interaction bundle**
(posts / comments / reply edges) from ``core.collectors.social_interactions`` and
analyses it with ``core.intelligence.interaction_graph``. It is therefore
network-capable **by design**: each model accepts either

  * a ready bundle / posts payload  ``{"posts":..,"comments":..,"interactions":..}``
    (or a search-results list carrying ``raw_data.interaction_bundle``) — analysed
    with **no network**; or
  * a bare **username** string / ``{"username": ...}`` — for which it lazily
    collects the bundle live (keyless, bounded) before analysing.

Empty / ``"test"`` input returns a clean guidance result and never touches the
network, so the offline test-suite stays network-free.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from core.ai.analyzers import BaseAnalyzer

_PLACEHOLDERS = {"", "test", "example", "demo", "sample"}


def _gather_or_empty(handle: str) -> dict:
    handle = (handle or "").strip().lstrip("@")
    empty = {"target": handle, "posts": [], "comments": [], "interactions": [], "sources": []}
    if handle.lower() in _PLACEHOLDERS:
        return empty
    try:
        from core.collectors.social_interactions import gather_interactions
        return gather_interactions(handle)
    except Exception:
        return empty


def _resolve_bundle(payload):
    """Return ``(bundle, target)`` from any accepted payload shape.

    A dict already carrying interaction data (or a results row with an embedded
    ``interaction_bundle``) is used as-is (no network); a bare username triggers a
    live, bounded collection.
    """
    if isinstance(payload, dict):
        if any(k in payload for k in ("interactions", "posts", "comments")):
            return payload, str(payload.get("target") or payload.get("username") or "")
        if isinstance(payload.get("bundle"), dict):
            b = payload["bundle"]
            return b, str(b.get("target") or "")
        results = payload.get("results")
        if isinstance(results, list):
            for r in results:
                rd = (r or {}).get("raw_data") or {} if isinstance(r, dict) else {}
                if isinstance(rd.get("interaction_bundle"), dict):
                    b = rd["interaction_bundle"]
                    return b, str(b.get("target") or "")
        handle = str(payload.get("username") or payload.get("target") or payload.get("query") or "").strip()
        return _gather_or_empty(handle), handle
    if isinstance(payload, str):
        return _gather_or_empty(payload.strip()), payload.strip()
    return {"target": "", "posts": [], "comments": [], "interactions": [], "sources": []}, ""


def _sentiment(texts) -> dict:
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    except Exception:
        return {}
    sid = SentimentIntensityAnalyzer()
    pos = neg = neu = 0
    for t in texts:
        t = str(t or "").strip()
        if not t:
            continue
        c = sid.polarity_scores(t)["compound"]
        if c >= 0.05:
            pos += 1
        elif c <= -0.05:
            neg += 1
        else:
            neu += 1
    if not (pos or neg or neu):
        return {}
    verdict = "positive" if pos >= neg and pos >= neu else ("negative" if neg >= pos else "neutral")
    return {"positive": pos, "neutral": neu, "negative": neg, "verdict": verdict}


def _num(v):
    return v if isinstance(v, (int, float)) else 0


class InteractionAnalyzer(BaseAnalyzer):
    """Shared base: resolves the bundle, builds the graph, handles the no-data case."""
    task = "relationships"
    category = "relationships"

    def _graph(self, payload):
        bundle, target = _resolve_bundle(payload)
        from core.intelligence.interaction_graph import build_interaction_graph
        return build_interaction_graph(target, bundle), bundle

    def _no_data(self, bundle):
        # If the target points at a login-walled platform (FB/IG/X/TikTok/…),
        # say so plainly instead of a confusing "No data" — keyless OSINT truly
        # cannot read these, and ONIX never fabricates engagement to hide it.
        from core.collectors.platform_access import login_walled_platform, login_wall_message
        walled = login_walled_platform(bundle.get("target", ""))
        if walled:
            en, ar = login_wall_message(walled)
            return self._result(
                f"{walled} is login-walled — keyless analysis not possible",
                f"{en}\n\n{ar}",
                {"target": bundle.get("target", ""), "platform": walled,
                 "login_walled": True},
                status="unknown",
            )
        has = bool(bundle.get("interactions") or bundle.get("comments") or bundle.get("posts"))
        return self._result(
            "No interaction data collected",
            "Pass a username (Hacker News / Mastodon / Bluesky / Lemmy) or a collected "
            "{posts, comments, interactions} bundle.",
            {"target": bundle.get("target", ""), "sources": bundle.get("sources", [])},
            status="not_found" if has else "unknown",
        )


# --------------------------------------------------------------------------- #
# 1. Relationship closeness — the headline "قرابة من التفاعل"
# --------------------------------------------------------------------------- #
class RelationshipCloseness(InteractionAnalyzer):
    id = "relationship_closeness"
    name_en = "Relationship Closeness"
    name_ar = "قرب العلاقة من التفاعل"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        peers = g["peers"]
        if not peers:
            return self._no_data(bundle)
        st = g["stats"]
        top = ", ".join(
            f"{p['peer']} [{p['closeness']}·{p['closeness_score']}"
            + ("·mutual" if p["reciprocal"] else "") + "]"
            for p in peers[:6]
        )
        return self._result(
            f"{st['peers']} contact(s) · {st['reciprocal']} mutual · {st['strong_ties']} strong tie(s) "
            f"across {len(st['platforms'])} platform(s)",
            f"Closest: {top}",
            {"peers": peers[:50], "inner_circle": g["inner_circle"], "stats": st},
        )


# --------------------------------------------------------------------------- #
# 2. Comment analysis — "بيدخل على التعليقات"
# --------------------------------------------------------------------------- #
class CommentAnalysis(InteractionAnalyzer):
    id = "comment_analysis"
    task = "sentiment"
    name_en = "Comment Analysis"
    name_ar = "تحليل التعليقات"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        c = g["comments"]
        comments = bundle.get("comments") or []
        if not c["count"]:
            return self._no_data(bundle)
        sent = _sentiment(cm.get("text") for cm in comments)
        desc = (f"{c['count']} comment(s), {c['replies']} as replies, across "
                f"{c['threads_touched']} thread(s); avg {c['avg_length']} chars")
        if sent:
            desc += f"; sentiment {sent['positive']}+/{sent['neutral']}0/{sent['negative']}- ({sent.get('verdict')})"
        return self._result(
            f"Comment profile: {c['count']} comment(s), top terms: "
            + (", ".join(c["top_terms"][:6]) or "n/a"),
            desc,
            {"comments": c, "sentiment": sent, "samples": comments[:15]},
        )


# --------------------------------------------------------------------------- #
# 3. Reply network — directed who→whom
# --------------------------------------------------------------------------- #
class ReplyNetwork(InteractionAnalyzer):
    id = "reply_network"
    name_en = "Reply Network"
    name_ar = "شبكة الردود"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        edges = g["reply_network"]
        if not edges:
            if bundle.get("interactions"):
                return self._result("No reply edges in the collected interactions",
                                    "Interactions were collected but none were replies.",
                                    {"stats": g["stats"]}, status="not_found")
            return self._no_data(bundle)
        out = [e for e in edges if e["direction"] == "out"]
        inc = [e for e in edges if e["direction"] == "in"]
        return self._result(
            f"{len(edges)} reply edge(s): replies to {len(out)} peer(s), replied to by {len(inc)} peer(s)",
            "Replies to: " + (", ".join(f"{e['peer']}×{e['count']}" for e in out[:5]) or "n/a")
            + " | Replied by: " + (", ".join(f"{e['peer']}×{e['count']}" for e in inc[:5]) or "n/a"),
            {"replies_out": out, "replies_in": inc},
            status="found",
        )


# --------------------------------------------------------------------------- #
# 4. Reciprocity — mutual vs one-way
# --------------------------------------------------------------------------- #
class InteractionReciprocity(InteractionAnalyzer):
    id = "interaction_reciprocity"
    name_en = "Interaction Reciprocity"
    name_ar = "تبادلية التفاعل"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        peers = g["peers"]
        if not peers:
            return self._no_data(bundle)
        mutual = [p for p in peers if p["reciprocal"]]
        one_way = [p for p in peers if not p["reciprocal"]]
        ratio = round(len(mutual) / len(peers), 2)
        return self._result(
            f"Reciprocity {int(ratio * 100)}% — {len(mutual)} mutual vs {len(one_way)} one-way contact(s)",
            "Mutual: " + (", ".join(p["peer"] for p in mutual[:6]) or "none"),
            {"reciprocity_ratio": ratio,
             "mutual": [{"peer": p["peer"], "replies_out": p["replies_out"],
                         "replies_in": p["replies_in"], "score": p["closeness_score"]} for p in mutual[:30]],
             "one_way": [{"peer": p["peer"], "total": p["total"]} for p in one_way[:30]]},
        )


# --------------------------------------------------------------------------- #
# 5. Frequent contacts — highest raw interaction volume
# --------------------------------------------------------------------------- #
class FrequentContacts(InteractionAnalyzer):
    id = "frequent_contacts"
    name_en = "Frequent Contacts"
    name_ar = "جهات الاتصال الأكثر تكراراً"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        peers = sorted(g["peers"], key=lambda p: p["total"], reverse=True)
        if not peers:
            return self._no_data(bundle)
        return self._result(
            f"{len(peers)} contact(s); most frequent: {peers[0]['peer']} (×{peers[0]['total']})",
            ", ".join(f"{p['peer']}×{p['total']} [{'/'.join(p['platforms'])}]" for p in peers[:8]),
            {"contacts": [{"peer": p["peer"], "total": p["total"], "platforms": p["platforms"],
                           "last_seen": p["last_seen"]} for p in peers[:30]]},
        )


# --------------------------------------------------------------------------- #
# 6. Co-participation — people sharing the same threads
# --------------------------------------------------------------------------- #
class CoParticipation(InteractionAnalyzer):
    id = "co_participation"
    name_en = "Thread Co-participation"
    name_ar = "المشاركة في نفس المواضيع"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        shared = [t for t in g["threads"] if t["participant_count"] >= 2]
        pairs: Counter = Counter()
        for t in g["threads"]:
            parts = t["participants"]
            for i in range(len(parts)):
                for j in range(i + 1, len(parts)):
                    pairs[(parts[i], parts[j])] += 1
        if not g["threads"]:
            return self._no_data(bundle)
        top_pairs = [{"pair": list(k), "shared_threads": v} for k, v in pairs.most_common(15)]
        return self._result(
            f"{len(shared)} multi-participant thread(s); {len(top_pairs)} co-occurring peer pair(s)",
            "; ".join(f"{p['pair'][0]}↔{p['pair'][1]} (×{p['shared_threads']})" for p in top_pairs[:5])
            or "No shared threads with multiple peers.",
            {"shared_threads": shared[:20], "pairs": top_pairs},
            status="found",
        )


# --------------------------------------------------------------------------- #
# 7. Mention network
# --------------------------------------------------------------------------- #
class MentionNetwork(InteractionAnalyzer):
    id = "mention_network"
    name_en = "Mention Network"
    name_ar = "شبكة الإشارات"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        edges = g["mention_network"]
        if not edges:
            if bundle.get("interactions"):
                return self._result("No @-mention edges in the collected interactions",
                                    "Interactions were collected but none were @-mentions.",
                                    {"stats": g["stats"]}, status="not_found")
            return self._no_data(bundle)
        return self._result(
            f"{len(edges)} mention edge(s) to {len({e['peer'] for e in edges})} peer(s)",
            "Most mentioned: " + ", ".join(f"{e['peer']}×{e['count']}" for e in edges[:8]),
            {"mentions": edges},
            status="found",
        )


# --------------------------------------------------------------------------- #
# 8. Thread participation — per-post breakdown
# --------------------------------------------------------------------------- #
class ThreadParticipation(InteractionAnalyzer):
    id = "thread_participation"
    name_en = "Thread Participation"
    name_ar = "المشاركة في المواضيع"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        threads = g["threads"]
        if not threads:
            return self._no_data(bundle)
        return self._result(
            f"{len(threads)} thread(s) engaged; busiest has {threads[0]['interactions']} interaction(s)",
            "; ".join(f"[{t['platform']}] {t['interactions']} int / {t['participant_count']} peer(s)"
                      + (f" · {', '.join(t['top_terms'][:3])}" if t["top_terms"] else "")
                      for t in threads[:5]),
            {"threads": threads[:25]},
            status="found",
        )


# --------------------------------------------------------------------------- #
# 9. Interaction cadence — when engagement happens
# --------------------------------------------------------------------------- #
class InteractionCadence(InteractionAnalyzer):
    id = "interaction_cadence"
    task = "activity"
    name_en = "Interaction Cadence"
    name_ar = "إيقاع التفاعل"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        ch = g["cadence"]["by_hour"]
        cw = g["cadence"]["by_weekday"]
        if not ch:
            return self._no_data(bundle)
        peak_hour = max(ch, key=ch.get)
        peak_day = max(cw, key=cw.get) if cw else "?"
        return self._result(
            f"Most active interacting at {int(peak_hour):02d}:00 on {peak_day}",
            f"{sum(ch.values())} timestamped interaction(s) profiled by hour/weekday",
            {"by_hour": ch, "by_weekday": cw, "peak_hour": peak_hour, "peak_weekday": peak_day},
        )


# --------------------------------------------------------------------------- #
# 10. Inner circle — strongest mutual ties ("متفاعلين كتير مع بعض")
# --------------------------------------------------------------------------- #
class InnerCircle(InteractionAnalyzer):
    id = "inner_circle"
    name_en = "Inner Circle"
    name_ar = "الدائرة المقرّبة"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        circle = g["inner_circle"]
        if not circle:
            peers = g["peers"]
            if not peers:
                return self._no_data(bundle)
            return self._result(
                "No strong mutual ties detected",
                "Closest (non-reciprocal): " + ", ".join(p["peer"] for p in peers[:5]),
                {"inner_circle": [], "closest": peers[:10]}, status="not_found",
            )
        return self._result(
            f"Inner circle: {len(circle)} strong mutual tie(s)",
            ", ".join(f"{p['peer']} (score {p['closeness_score']}, "
                      f"{p['replies_out']}↔{p['replies_in']} replies)" for p in circle[:8]),
            {"inner_circle": circle[:25]},
        )


# --------------------------------------------------------------------------- #
# 11. Engagement affinity — reach blended with closeness
# --------------------------------------------------------------------------- #
class EngagementAffinity(InteractionAnalyzer):
    id = "engagement_affinity"
    task = "activity"
    name_en = "Engagement Affinity"
    name_ar = "تقارب التفاعل والوصول"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        posts = bundle.get("posts") or []
        st = g["stats"]
        if not posts and not g["peers"]:
            return self._no_data(bundle)
        scored = sorted(
            ((_num(p.get("likes")) + _num(p.get("comments")), p) for p in posts),
            key=lambda x: x[0], reverse=True,
        )
        total_eng = sum(e for e, _ in scored)
        index = total_eng + 5 * st["strong_ties"] + 2 * st["reciprocal"]
        top = scored[0][1] if scored else {}
        return self._result(
            f"Affinity index {index} — {total_eng} engagement on {len(posts)} post(s), "
            f"{st['strong_ties']} strong tie(s)",
            (f"Top post (×{scored[0][0]}): {str(top.get('text', ''))[:80]}" if scored
             else "No post-level engagement metrics; closeness-only index."),
            {"affinity_index": index, "total_engagement": total_eng,
             "strong_ties": st["strong_ties"], "reciprocal": st["reciprocal"],
             "top_posts": [{"text": str(p.get("text", ""))[:120], "engagement": e,
                            "url": p.get("url", "")} for e, p in scored[:8]]},
        )


# --------------------------------------------------------------------------- #
# 12. Interaction summary — one-glance rollup
# --------------------------------------------------------------------------- #
class InteractionSummary(InteractionAnalyzer):
    id = "interaction_summary"
    name_en = "Interaction Summary"
    name_ar = "ملخّص التفاعل"

    def analyze(self, payload) -> dict:
        g, bundle = self._graph(payload)
        st = g["stats"]
        if not st["interactions"] and not st["comments"]:
            return self._no_data(bundle)
        peers = g["peers"]
        return self._result(
            (f"Interaction network: {st['peers']} peer(s) · {st['interactions']} interaction(s) · "
             f"{st['reciprocal']} mutual · {st['strong_ties']} strong · {st['comments']} comment(s) · "
             f"{st['threads']} thread(s) across {', '.join(st['platforms']) or 'n/a'}"),
            "Top closest: " + (", ".join(f"{p['peer']} [{p['closeness']}]" for p in peers[:5]) or "n/a")
            + f" | sources: {', '.join(st['sources']) or 'n/a'}",
            {"stats": st, "top_closest": peers[:10], "inner_circle": g["inner_circle"][:10]},
        )


ANALYZERS = [
    RelationshipCloseness,
    CommentAnalysis,
    ReplyNetwork,
    InteractionReciprocity,
    FrequentContacts,
    CoParticipation,
    MentionNetwork,
    ThreadParticipation,
    InteractionCadence,
    InnerCircle,
    EngagementAffinity,
    InteractionSummary,
]
