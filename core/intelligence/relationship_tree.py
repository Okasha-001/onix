"""
ONIX — Relationship Strength Tree (headless, pure)
==================================================

The MK-2 blueprint's flagship: turn *real* engagement around a target (comments
on their posts, who reacts/likes, who appears in photos with them, mutual
friends, reciprocal interaction edges) into a weighted **relationship tree** —
who the target is genuinely close to, how strong each tie is, what the evidence
is, and at which depth level.

It implements the documented scoring directly and transparently::

    strength_raw =   comments_between * 2          # two-way conversation
                   + likes_from       * 1          # one-way attention
                   + photos_together  * 10         # strongest real-world signal
                   + consistency      * 3          # active across many periods
                   + mutual_friends   * 0.5        # shared social context
    reciprocity ×1.6 when the target engages back

``strength`` is a saturating 0..1 normalisation of the raw score so it stays
interpretable (a handful of co-photos or a long comment history → a strong tie).

Pure: no I/O, no network. It accepts the flexible bundle the social deep-dive
collectors produce, and also degrades onto an interaction bundle (the shape
``core.intelligence.interaction_graph`` consumes) so it works with data ONIX can
already collect keyless today. Missing signals simply score 0 — never fabricated.
"""
from __future__ import annotations

import datetime as _dt
import math
import re
from collections import defaultdict

# scoring weights (documented, transparent)
W_COMMENT = 2.0
W_LIKE = 1.0
W_PHOTO = 10.0
W_CONSISTENCY = 3.0
W_MUTUAL = 0.5
RECIPROCITY_BOOST = 1.6
_NORM_SCALE = 28.0   # raw≈28 → ~0.63 strength, ≈84 → ~0.95 (saturating)

_HANDLE = re.compile(r"@([\w.\-]+)")


def _norm_name(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _key(value) -> str:
    return _norm_name(value).lower().lstrip("@")


def _parse_iso(value):
    if not value:
        return None
    s = str(value).replace("Z", "+00:00")
    for cut in (s, s[:19], s[:10]):
        try:
            return _dt.datetime.fromisoformat(cut)
        except Exception:
            continue
    return None


def _saturate(raw: float) -> float:
    """Map a non-negative raw score to 0..1 with diminishing returns."""
    if raw <= 0:
        return 0.0
    return round(1.0 - math.exp(-raw / _NORM_SCALE), 3)


def _tier(strength: float) -> str:
    if strength >= 0.75:
        return "close_friend"
    if strength >= 0.45:
        return "friend"
    if strength >= 0.20:
        return "acquaintance"
    return "peripheral"


def _iter(seq):
    return [x for x in (seq or []) if isinstance(x, dict)]


def _author_of(item: dict) -> str:
    return _norm_name(item.get("author") or item.get("name")
                      or item.get("from") or item.get("user") or "")


def build_relationship_tree(target, bundle: dict | None) -> dict:
    """Score every person around ``target`` into a weighted relationship tree.

    ``bundle`` keys are all optional:
      * ``comments``  — comments on the target's content ([{author,text,date}])
      * ``likes`` / ``reactions`` — engagers ([{name|author}])
      * ``photos`` / ``tagged`` — co-appearance ([{people:[...]}] or [{name}])
      * ``mutual_friends`` — {person: count} (or [{name,mutual_friends}])
      * ``interactions`` — directed edges (the interaction-graph shape) for
        reciprocity + consistency
    """
    bundle = bundle if isinstance(bundle, dict) else {}
    target = _norm_name(target or bundle.get("target") or "")
    tnorm = _key(target)

    people: dict[str, dict] = {}

    def _row(name: str) -> dict | None:
        nm = _norm_name(name)
        k = _key(nm)
        if not k or k == tnorm:
            return None
        row = people.get(k)
        if row is None:
            row = people[k] = {
                "person": nm, "comments": 0, "likes": 0, "photos": 0,
                "mutual_friends": 0, "in": 0, "out": 0, "_months": set(),
            }
        # keep the most descriptive display name
        if len(nm) > len(row["person"]):
            row["person"] = nm
        return row

    # comments on the target's posts → two-way conversation signal
    for c in _iter(bundle.get("comments")):
        row = _row(_author_of(c))
        if row is None:
            continue
        row["comments"] += 1
        dt = _parse_iso(c.get("date") or c.get("when") or c.get("timestamp"))
        if dt:
            row["_months"].add((dt.year, dt.month))

    # reactions / likes on the target's content → one-way attention
    for like in _iter(bundle.get("likes")) + _iter(bundle.get("reactions")):
        row = _row(_author_of(like))
        if row is not None:
            row["likes"] += 1

    # photos together (tagged co-appearance) → strongest real-world tie
    for photo in _iter(bundle.get("photos")) + _iter(bundle.get("tagged")):
        names = photo.get("people") or photo.get("tagged") or photo.get("with")
        if isinstance(names, str):
            names = [names]
        if not names:
            single = _author_of(photo) or photo.get("person")
            names = [single] if single else []
        for nm in names:
            row = _row(nm)
            if row is not None:
                row["photos"] += 1

    # mutual friends count (shared social context)
    mutual = bundle.get("mutual_friends")
    if isinstance(mutual, dict):
        for nm, count in mutual.items():
            row = _row(nm)
            if row is not None:
                row["mutual_friends"] = max(row["mutual_friends"], int(count or 0))
    elif isinstance(mutual, list):
        for item in _iter(mutual):
            row = _row(item.get("name") or item.get("person"))
            if row is not None:
                row["mutual_friends"] = max(
                    row["mutual_friends"], int(item.get("mutual_friends") or item.get("count") or 0))

    # interaction edges → reciprocity + temporal consistency
    for edge in _iter(bundle.get("interactions")):
        row = _row(edge.get("peer") or edge.get("name"))
        if row is None:
            continue
        direction = str(edge.get("direction") or "").lower()
        if direction == "in":
            row["in"] += 1
        elif direction == "out":
            row["out"] += 1
        else:                       # undirected edge counts both ways lightly
            row["in"] += 1
            row["out"] += 1
        dt = _parse_iso(edge.get("when") or edge.get("date"))
        if dt:
            row["_months"].add((dt.year, dt.month))

    relationships = []
    for row in people.values():
        consistency = len(row["_months"])          # distinct active months
        raw = (row["comments"] * W_COMMENT
               + row["likes"] * W_LIKE
               + row["photos"] * W_PHOTO
               + consistency * W_CONSISTENCY
               + row["mutual_friends"] * W_MUTUAL)
        reciprocal = row["in"] > 0 and row["out"] > 0
        if reciprocal:
            raw *= RECIPROCITY_BOOST
        strength = _saturate(raw)
        evidence = {
            "comments_exchanged": row["comments"],
            "likes_given": row["likes"],
            "photos_together": row["photos"],
            "mutual_friends": row["mutual_friends"],
            "active_months": consistency,
            "reciprocal": reciprocal,
        }
        relationships.append({
            "person": row["person"],
            "strength": strength,
            "raw_score": round(raw, 2),
            "type": _tier(strength),
            "evidence": evidence,
            "depth_level": 1,
        })

    relationships.sort(key=lambda r: r["strength"], reverse=True)
    tiers = defaultdict(int)
    for r in relationships:
        tiers[r["type"]] += 1

    return {
        "target": target,
        "total_people": len(relationships),
        "relationships": relationships,
        "tier_counts": dict(tiers),
        "strong_ties": [r["person"] for r in relationships if r["type"] == "close_friend"],
        "weights": {
            "comment": W_COMMENT, "like": W_LIKE, "photo": W_PHOTO,
            "consistency": W_CONSISTENCY, "mutual_friend": W_MUTUAL,
            "reciprocity_boost": RECIPROCITY_BOOST,
        },
    }


def analyze_interaction_patterns(target, bundle: dict | None) -> dict:
    """Behavioural patterns: who starts conversations, cadence, seasonality.

    Pure. Uses the directed interaction edges and dated comments/posts.
    """
    bundle = bundle if isinstance(bundle, dict) else {}
    target = _norm_name(target or bundle.get("target") or "")

    edges = _iter(bundle.get("interactions"))
    initiated_by_target = 0      # target replies/mentions outward first
    initiated_by_peer = 0
    per_peer_first: dict[str, str] = {}
    months: defaultdict = defaultdict(int)
    hours: defaultdict = defaultdict(int)

    timeline = sorted(
        ((_parse_iso(e.get("when") or e.get("date")), e) for e in edges),
        key=lambda x: (x[0] is None, x[0] or _dt.datetime.min),
    )
    for dt, edge in timeline:
        peer = _key(edge.get("peer") or edge.get("name"))
        direction = str(edge.get("direction") or "").lower()
        if peer and peer not in per_peer_first:
            per_peer_first[peer] = direction
            if direction == "out":
                initiated_by_target += 1
            elif direction == "in":
                initiated_by_peer += 1
        if dt:
            months[dt.month] += 1
            hours[dt.hour] += 1

    # dated comments/posts feed the seasonal view too
    for item in _iter(bundle.get("comments")) + _iter(bundle.get("posts")):
        dt = _parse_iso(item.get("date") or item.get("when") or item.get("timestamp"))
        if dt:
            months[dt.month] += 1
            hours[dt.hour] += 1

    total_first = initiated_by_target + initiated_by_peer
    initiation_ratio = round(initiated_by_target / total_first, 3) if total_first else 0.0
    # seasonal context windows (Northern-hemisphere / Egypt-relevant cues)
    seasons = {
        "ramadan_window(mar-may)": sum(months.get(m, 0) for m in (3, 4, 5)),
        "summer(jun-aug)": sum(months.get(m, 0) for m in (6, 7, 8)),
        "autumn(sep-nov)": sum(months.get(m, 0) for m in (9, 10, 11)),
        "winter(dec-feb)": sum(months.get(m, 0) for m in (12, 1, 2)),
    }
    peak_hour = max(hours, key=hours.get) if hours else None
    if initiation_ratio >= 0.6:
        style = "target_usually_initiates"
    elif initiation_ratio <= 0.4 and total_first:
        style = "peers_usually_initiate"
    else:
        style = "balanced" if total_first else "unknown"

    return {
        "target": target,
        "conversations_observed": total_first,
        "initiated_by_target": initiated_by_target,
        "initiated_by_peer": initiated_by_peer,
        "initiation_ratio": initiation_ratio,
        "initiation_style": style,
        "by_month": {str(m): months[m] for m in sorted(months)},
        "seasonal": seasons,
        "peak_hour_utc": peak_hour,
    }


def explore_depth_two(target, tree: dict, bundle: dict | None) -> dict:
    """Depth-2 view: from the strong tier-1 ties, surface shared connections and
    bridge people, honestly noting that full depth-2 needs each peer collected.
    """
    bundle = bundle if isinstance(bundle, dict) else {}
    relationships = tree.get("relationships") if isinstance(tree, dict) else None
    if relationships is None:
        relationships = build_relationship_tree(target, bundle)["relationships"]

    tier1 = [r for r in relationships if r["type"] in ("close_friend", "friend")]
    # mutual-friend overlap = shared second-degree context we can see now
    shared = [
        {"person": r["person"], "shared_connections": r["evidence"]["mutual_friends"]}
        for r in tier1 if r["evidence"]["mutual_friends"] > 0
    ]
    shared.sort(key=lambda d: d["shared_connections"], reverse=True)
    bridges = [s["person"] for s in shared[:5]]
    return {
        "target": _norm_name(target or bundle.get("target") or ""),
        "tier1_count": len(tier1),
        "expandable_nodes": [r["person"] for r in tier1],
        "shared_connection_leads": shared,
        "likely_bridges": bridges,
        "note": ("Depth-2 mapping uses visible mutual-friend overlap. Full second "
                 "degree requires collecting each tier-1 person's own public "
                 "engagement — run the collectors on the expandable nodes."),
    }
