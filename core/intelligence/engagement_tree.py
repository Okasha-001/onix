"""
ONIX — Engagement Closeness Tree (pure intelligence)
====================================================

Turns collected post engagement (commenters / likers / reposters from
``core.collectors.post_engagement``) — or a profile interaction bundle — into
a ranked **closeness tree**: every engager gets a 0–100 closeness percentage
to the target, a level (inner circle / close / familiar / peripheral) and the
evidence behind the number.

Scoring (deterministic, explainable — every weight is visible here):

  * a comment counts most (it costs effort and contains content),
  * a repost amplifies (public endorsement),
  * a like is the weakest signal,
  * deeper thread replies = an actual back-and-forth conversation → bonus,
  * engaging in multiple ways (commented AND liked) → multiplier,
  * **reciprocity** — the accuracy booster: if the *target* also engages with
    the peer on the peer's own turf (checked live by ``enrich_reciprocity``),
    the tie is mutual, not fan-ship → strong multiplier + explicit evidence.
  * an optional **face-match** confirmation (deep mode) is attached by
    ``core.intelligence.face_sweep`` and shown as corroboration.

Pure: no network in this module. ``enrich_reciprocity`` takes an injectable
``fetch_fn`` (defaults to the live keyless interaction collector).
"""
from __future__ import annotations

import datetime as _dt
import math
from collections import defaultdict
from typing import Callable

WEIGHTS = {"comment": 4.0, "reply": 4.0, "repost": 2.5, "like": 1.0,
           "mention": 2.0, "co_comment": 1.5, "follows": 1.0}
CONVERSATION_BONUS = 2.0        # per reply deeper than the first level
MULTI_KIND_MULTIPLIER = 1.25    # commented AND liked/reposted
RECIPROCAL_MULTIPLIER = 1.6     # the target engages back — a mutual tie
# Calibrates the absolute relationship curve: at a weighted score of REL_K the
# relationship reads ~63/100. ~3 comments + reciprocity → inner circle.
REL_K = 12.0
LEVELS = (("inner", 70), ("close", 40), ("familiar", 15), ("peripheral", 0))

_LEVEL_LABELS_AR = {"inner": "الدائرة المقرّبة", "close": "قريب",
                    "familiar": "معتاد", "peripheral": "هامشي"}


def _level_for(pct: float) -> str:
    for name, floor in LEVELS:
        if pct >= floor:
            return name
    return "peripheral"


def build_engagement_tree(engagement: dict, reciprocity: dict | None = None) -> dict:
    """Engagement data → ranked closeness tree. Pure and deterministic."""
    engagement = engagement or {}
    target = str(engagement.get("author") or engagement.get("target") or "")
    reciprocity = reciprocity or {}

    peers: dict[str, dict] = {}
    for ev in (engagement.get("engagers") or []):
        if not isinstance(ev, dict):
            continue
        handle = str(ev.get("handle") or "").strip().lstrip("@")
        if not handle or handle.lower() == target.lower():
            continue
        p = peers.setdefault(handle.lower(), {
            "handle": handle, "display": "", "avatar": "",
            "counts": defaultdict(int), "depth_extra": 0,
            "samples": [], "first": "", "last": "", "profile_url": "",
        })
        kind = str(ev.get("kind") or "comment")
        p["counts"][kind] += 1
        p["display"] = p["display"] or str(ev.get("display") or "")
        p["avatar"] = p["avatar"] or str(ev.get("avatar") or "")
        if kind in ("comment", "reply") and int(ev.get("depth") or 1) > 1:
            p["depth_extra"] += int(ev.get("depth") or 1) - 1
        text = str(ev.get("text") or "").strip()
        if text and len(p["samples"]) < 3:
            p["samples"].append(text[:160])
        when = str(ev.get("when") or "")
        if when:
            p["first"] = min(p["first"] or when, when)
            p["last"] = max(p["last"], when)
        if ev.get("url") and not p["profile_url"]:
            p["profile_url"] = str(ev["url"])

    ranked = []
    for key, p in peers.items():
        counts = dict(p["counts"])
        score = sum(WEIGHTS.get(k, 1.0) * n for k, n in counts.items())
        score += CONVERSATION_BONUS * p["depth_extra"]
        engaged_kinds = [k for k, n in counts.items() if n]
        if len(engaged_kinds) >= 2:
            score *= MULTI_KIND_MULTIPLIER
        recip = reciprocity.get(key) or reciprocity.get(p["handle"]) or {}
        reciprocal = bool(recip.get("reciprocal"))
        if reciprocal:
            score *= RECIPROCAL_MULTIPLIER

        # ── Relationship 0-100 (ABSOLUTE strength, saturating) ──────────────
        # Independent of how active other peers are — the old number was only
        # relative to the busiest peer, so one like could read "100%".
        relationship = round(100.0 * (1.0 - math.exp(-score / REL_K)), 1)

        # ── Confidence 0-100 (how much evidence stands behind that number) ──
        events = sum(counts.values())
        confidence_factors = {
            "evidence_volume": min(40, events * 8),
            "signal_diversity": min(30, len(engaged_kinds) * 12),
            "reciprocity_confirmed": 25 if reciprocal else 0,
            "conversation_depth": min(15, p["depth_extra"] * 5),
            "observed_over_time": 10 if (p["first"] and p["last"]
                                         and p["first"] != p["last"]) else 0,
        }
        confidence = min(100, sum(confidence_factors.values()))

        ranked.append({
            "handle": p["handle"], "display": p["display"], "avatar": p["avatar"],
            "profile_url": p["profile_url"], "score": round(score, 2),
            "relationship": relationship,
            "confidence": confidence,
            "confidence_factors": confidence_factors,
            "signals": {
                "comments": counts.get("comment", 0) + counts.get("reply", 0),
                "likes": counts.get("like", 0), "reposts": counts.get("repost", 0),
                "mentions": counts.get("mention", 0),
                "co_comments": counts.get("co_comment", 0),
                "follows": counts.get("follows", 0),
                "conversation_depth": p["depth_extra"],
                "kinds": sorted(engaged_kinds),
            },
            "reciprocal": reciprocal,
            "reciprocity_evidence": str(recip.get("evidence") or ""),
            "samples": p["samples"], "first_seen": p["first"], "last_seen": p["last"],
        })

    for r in ranked:
        # Level now reflects the ABSOLUTE relationship; pct kept as a back-compat
        # alias (the % bars in the report/graph now show real relationship).
        r["level"] = _level_for(r["relationship"])
        r["level_ar"] = _LEVEL_LABELS_AR[r["level"]]
        r["pct"] = r["relationship"]
    ranked.sort(key=lambda r: (-r["relationship"], -r["confidence"]))

    levels: dict[str, list] = {name: [] for name, _ in LEVELS}
    for r in ranked:
        levels[r["level"]].append(r["handle"])

    kinds_total: dict[str, int] = defaultdict(int)
    for ev in (engagement.get("engagers") or []):
        if isinstance(ev, dict):
            kinds_total[str(ev.get("kind") or "comment")] += 1

    return {
        "target": target,
        "platform": str(engagement.get("platform") or ""),
        "url": str(engagement.get("url") or ""),
        "post_text": str(engagement.get("post_text") or "")[:280],
        "when": str(engagement.get("when") or ""),
        "peers": ranked,
        "levels": levels,
        "counts": {"engagers": len(ranked), "events": sum(kinds_total.values()),
                   "by_kind": dict(kinds_total),
                   "reciprocal": sum(1 for r in ranked if r["reciprocal"])},
        "notes": list(engagement.get("notes") or []),
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat()[:19],
    }


def tree_from_bundle(bundle: dict) -> dict:
    """Profile mode: an interaction bundle (posts/comments/reply edges from
    ``gather_interactions``) → the same closeness-tree shape."""
    bundle = bundle or {}
    target = str(bundle.get("target") or "")
    engagers = []
    for ev in (bundle.get("interactions") or []):
        if not isinstance(ev, dict):
            continue
        peer = str(ev.get("peer") or "")
        if not peer or peer.lower() == target.lower():
            continue
        kind = str(ev.get("kind") or "reply")
        engagers.append({
            "handle": peer, "kind": "comment" if kind == "reply" else kind,
            "text": ev.get("context") or "", "when": ev.get("when") or "",
            "depth": 2 if ev.get("direction") == "out" else 1,   # out-reply = the
            "url": ev.get("url") or "",                          # target engages them
        })
    synthetic = {"author": target, "platform": "+".join(bundle.get("sources") or []),
                 "url": "", "post_text": f"profile interactions of @{target}",
                 "engagers": engagers, "notes": []}
    return build_engagement_tree(synthetic)


# --------------------------------------------------------------------------- #
# Reciprocity boost — "بيرد عليهم هو كمان؟" (network, injectable)
# --------------------------------------------------------------------------- #
def _default_fetch(handle: str, platform: str) -> dict:
    from core.collectors.social_interactions import gather_interactions, _COLLECTORS
    sources = [platform] if platform in _COLLECTORS else None
    return gather_interactions(handle, sources=sources)


def enrich_reciprocity(engagement: dict, top_n: int = 6,
                       fetch_fn: Callable[[str, str], dict] | None = None) -> dict:
    """For the strongest engagers, look at *their* public activity and check
    whether the target engages them back. Returns
    ``{handle_lower: {"reciprocal": bool, "evidence": str}}``.

    This is the accuracy booster: one-way fans stay low; mutual ties rise.
    """
    fetch = fetch_fn or _default_fetch
    target = str(engagement.get("author") or "").strip().lstrip("@").lower()
    platform = str(engagement.get("platform") or "")
    if not target:
        return {}

    # rank candidates by raw engagement volume (comments first)
    volume: dict[str, int] = defaultdict(int)
    handles: dict[str, str] = {}
    for ev in (engagement.get("engagers") or []):
        h = str(ev.get("handle") or "").strip().lstrip("@")
        if not h:
            continue
        volume[h.lower()] += 3 if ev.get("kind") in ("comment", "reply") else 1
        handles[h.lower()] = h
    candidates = sorted(volume, key=lambda h: -volume[h])[:max(0, top_n)]

    out: dict[str, dict] = {}
    for key in candidates:
        try:
            bundle = fetch(handles[key], platform) or {}
        except Exception:
            continue
        hits = []
        for ev in (bundle.get("interactions") or []):
            peer = str(ev.get("peer") or "").strip().lstrip("@").lower()
            actor = str(ev.get("actor") or "").strip().lstrip("@").lower()
            # the target appears in the peer's own interaction graph
            if target in (peer, actor):
                hits.append(str(ev.get("kind") or "interaction"))
        if hits:
            kinds = ", ".join(sorted(set(hits)))
            out[key] = {"reciprocal": True,
                        "evidence": (f"@{target} appears {len(hits)}x in "
                                     f"@{handles[key]}'s own activity ({kinds})")}
        else:
            out[key] = {"reciprocal": False, "evidence": ""}
    return out
