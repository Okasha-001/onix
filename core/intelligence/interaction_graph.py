"""
ONIX — Interaction Closeness Graph (headless, pure)
===================================================

Turns a collected *interaction bundle* (real posts / comments / reply edges from
``core.collectors.social_interactions``) into the answer an investigator actually
wants: **how close is the target to each person they interact with** — derived
from how much they actually engage, who replies to whom, whether it is mutual
(reciprocal), how often, and how recently.

This is the per-post / per-comment "go into the threads" analysis: each reply,
mention, repost and co-comment is an edge; edges aggregate per peer into a
transparent ``closeness_score`` (reciprocal replies weigh most, then volume,
then recency). It also rolls the edges up into directed reply/mention networks,
per-thread participation, a comment breakdown, an interaction cadence and the
target's **inner circle** (the strong, mutual ties).

Pure function — no I/O, no network — so it is trivially testable and feeds the
interaction models, the CLI and (later) the UI graph. It is the interaction
analogue of ``core.intelligence.entity_graph``.
"""
from __future__ import annotations

import datetime as _dt
import re
from collections import Counter, defaultdict

_STOP = {
    "the", "and", "for", "are", "but", "not", "you", "all", "any", "can", "her",
    "was", "one", "our", "out", "his", "has", "had", "how", "who", "что", "this",
    "that", "with", "from", "have", "your", "they", "will", "would", "about",
    "just", "like", "what", "when", "them", "then", "there", "their", "http",
    "https", "www", "com",
}
_WORD = re.compile(r"[A-Za-z؀-ۿ][A-Za-z0-9؀-ۿ]{2,}")


def _parse_iso(value):
    if not value:
        return None
    s = str(value).replace("Z", "+00:00")
    try:
        return _dt.datetime.fromisoformat(s)
    except Exception:
        try:
            return _dt.datetime.fromisoformat(s[:19])
        except Exception:
            return None


def _top_terms(texts, n: int = 5):
    freq: Counter = Counter()
    for t in texts:
        for w in _WORD.findall(str(t or "").lower()):
            if w not in _STOP:
                freq[w] += 1
    return [w for w, _ in freq.most_common(n)]


def _closeness(score: int, reciprocal: bool) -> str:
    if reciprocal and score >= 10:
        return "strong"
    if score >= 5:
        return "medium"
    return "weak"


def build_interaction_graph(target: str | None, bundle: dict | None) -> dict:
    """Build the interaction-closeness graph from a collected bundle. Pure."""
    bundle = bundle if isinstance(bundle, dict) else {}
    target = (target or bundle.get("target") or "").strip().lstrip("@")
    tnorm = target.lower()
    interactions = [i for i in (bundle.get("interactions") or []) if isinstance(i, dict)]
    comments = [c for c in (bundle.get("comments") or []) if isinstance(c, dict)]
    posts = [p for p in (bundle.get("posts") or []) if isinstance(p, dict)]

    # --- dataset-relative recency (pure: depends only on the data) ----------- #
    whens = [_parse_iso(i.get("when")) for i in interactions]
    whens = [w for w in whens if w]
    newest = max(whens) if whens else None

    def _recency_bonus(last_seen: str) -> int:
        dt = _parse_iso(last_seen)
        if not dt or not newest:
            return 0
        days = (newest - dt).days
        if days <= 7:
            return 3
        if days <= 30:
            return 2
        if days <= 180:
            return 1
        return 0

    # --- per-peer aggregation ------------------------------------------------ #
    peers: dict[str, dict] = {}
    edges: dict[tuple, int] = defaultdict(int)        # (peer, kind, direction) -> count
    platforms_seen: set[str] = set()

    def _peer(name: str) -> dict:
        return peers.setdefault(name.lower(), {
            "peer": name, "platforms": set(), "replies_out": 0, "replies_in": 0,
            "mentions_out": 0, "mentions_in": 0, "reposts": 0, "co_comments": 0,
            "total": 0, "first_seen": "", "last_seen": "",
        })

    for ev in interactions:
        name = (ev.get("peer") or "").strip()
        if not name or name.lower() == tnorm:
            continue
        p = _peer(name)
        plat = ev.get("platform", "") or ""
        if plat:
            p["platforms"].add(plat)
            platforms_seen.add(plat)
        kind = ev.get("kind") or ""
        direction = ev.get("direction") or "out"
        if kind == "reply":
            p["replies_in" if direction == "in" else "replies_out"] += 1
        elif kind == "mention":
            p["mentions_in" if direction == "in" else "mentions_out"] += 1
        elif kind == "repost":
            p["reposts"] += 1
        elif kind == "co_comment":
            p["co_comments"] += 1
        p["total"] += 1
        when = ev.get("when") or ""
        if when:
            if not p["first_seen"] or when < p["first_seen"]:
                p["first_seen"] = when
            if when > p["last_seen"]:
                p["last_seen"] = when
        edges[(name, kind, direction)] += 1

    # --- closeness scoring --------------------------------------------------- #
    peer_list = []
    for p in peers.values():
        recip_replies = min(p["replies_out"], p["replies_in"])
        reciprocal = p["replies_out"] > 0 and p["replies_in"] > 0
        score = (3 * recip_replies
                 + (p["replies_out"] + p["replies_in"])
                 + (p["mentions_out"] + p["mentions_in"])
                 + p["co_comments"] + p["reposts"]
                 + _recency_bonus(p["last_seen"]))
        out = {
            **{k: v for k, v in p.items() if k != "platforms"},
            "platforms": sorted(p["platforms"]),
            "reciprocal": reciprocal,
            "closeness_score": score,
            "closeness": _closeness(score, reciprocal),
        }
        peer_list.append(out)
    peer_list.sort(key=lambda x: (x["closeness_score"], x["reciprocal"], x["total"]), reverse=True)

    inner_circle = [p for p in peer_list if p["reciprocal"] and p["closeness_score"] >= 5]

    # --- directed reply / mention networks ----------------------------------- #
    def _net(kind: str):
        rows = [{"peer": peer, "direction": d, "count": c}
                for (peer, k, d), c in edges.items() if k == kind]
        return sorted(rows, key=lambda r: r["count"], reverse=True)

    reply_edges = _net("reply")
    mention_edges = _net("mention")

    # --- per-thread participation -------------------------------------------- #
    threads: dict[str, dict] = {}
    for ev in interactions:
        pid = ev.get("post_id") or ""
        if not pid:
            continue
        t = threads.setdefault(pid, {
            "post_id": pid, "platform": ev.get("platform", ""), "participants": set(),
            "interactions": 0, "last": "", "_ctx": [],
        })
        if ev.get("peer"):
            t["participants"].add(ev["peer"])
        t["interactions"] += 1
        if (ev.get("when") or "") > t["last"]:
            t["last"] = ev.get("when") or ""
        if ev.get("context"):
            t["_ctx"].append(ev["context"])
    thread_list = []
    for t in threads.values():
        thread_list.append({
            "post_id": t["post_id"], "platform": t["platform"],
            "participants": sorted(t["participants"]), "participant_count": len(t["participants"]),
            "interactions": t["interactions"], "last": t["last"],
            "top_terms": _top_terms(t["_ctx"], 5),
        })
    thread_list.sort(key=lambda x: (x["interactions"], x["participant_count"]), reverse=True)

    # --- comment breakdown --------------------------------------------------- #
    by_author = Counter((c.get("author") or "") for c in comments if c.get("author"))
    comment_replies = sum(1 for c in comments if c.get("parent_author"))
    comment_threads = len({c.get("post_id") for c in comments if c.get("post_id")})
    lengths = [len(str(c.get("text") or "")) for c in comments]
    comment_stats = {
        "count": len(comments),
        "replies": comment_replies,
        "threads_touched": comment_threads,
        "avg_length": round(sum(lengths) / len(lengths), 1) if lengths else 0,
        "by_author": dict(by_author.most_common(20)),
        "top_terms": _top_terms((c.get("text") for c in comments), 10),
    }

    # --- interaction cadence (when the engagement happens) ------------------- #
    by_hour: Counter = Counter()
    by_weekday: Counter = Counter()
    for ev in interactions:
        dt = _parse_iso(ev.get("when"))
        if dt:
            by_hour[dt.hour] += 1
            by_weekday[dt.strftime("%A")] += 1

    return {
        "target": target,
        "peers": peer_list,
        "inner_circle": inner_circle,
        "reply_network": reply_edges,
        "mention_network": mention_edges,
        "threads": thread_list,
        "comments": comment_stats,
        "cadence": {"by_hour": dict(by_hour), "by_weekday": dict(by_weekday)},
        "stats": {
            "peers": len(peer_list),
            "reciprocal": sum(1 for p in peer_list if p["reciprocal"]),
            "strong_ties": sum(1 for p in peer_list if p["closeness"] == "strong"),
            "interactions": len(interactions),
            "platforms": sorted(platforms_seen),
            "comments": len(comments),
            "posts": len(posts),
            "threads": len(thread_list),
            "inner_circle": len(inner_circle),
            "sources": list(bundle.get("sources") or []),
        },
    }
