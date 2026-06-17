"""
ONIX — Social Interaction Collector (keyless posts / comments / replies)
========================================================================

The *missing data layer*. ONIX already ships behaviour models that consume
collected posts/comments (``core/ai/analyzers/social_analyzers.py`` —
engagement / comment sentiment / co-occurrence / cadence) and the new
interaction-closeness family, but nothing fed them real data. This collector
does: given a username it fetches that person's recent public posts, comments
and — crucially — **who replied to whom**, from free, keyless sources, and
normalizes everything into one ``bundle`` the intelligence layer turns into a
closeness graph.

It is network-capable **by design** (collection, not a pure analyzer). It is
bounded (a small per-source request budget so it stays responsive even when run
inline) and best-effort (a failing or rate-limited source is skipped and never
blocks the others). Keyless only — no API keys, no leaked data; every edge is a
public author→author interaction.

Sources (each probed live):
  * **Hacker News** (Firebase): a user's submitted items → each item's
    ``by/parent/kids`` give real reply edges (target→parent author = *out*,
    target's item ``kids`` authors → target = *in*).
  * **Mastodon** (mastodon.social): an account's recent statuses →
    ``in_reply_to_account_id`` (resolved to a handle via ``mentions``) and
    ``mentions`` give reply / mention edges.
  * **Bluesky** (public AppView): ``getAuthorFeed`` → ``reply.parent.author``
    (reply edges) and reposts of others (amplification edges).
  * **Lemmy** (lemmy.world): a user's comments grouped by post → co-commenters
    on the same threads (co-occurrence edges).

``gather_interactions(username) -> bundle`` is the single entry point used by the
interaction models, the CLI ``interactions`` command and the pipeline action.
"""
from __future__ import annotations

import datetime as _dt
import logging
import re
from concurrent.futures import ThreadPoolExecutor

import httpx

logger = logging.getLogger(__name__)

_TIMEOUT = 12
_UA = {"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"}

# Per-source request budgets — keep the whole gather responsive (a few seconds)
# even when run inline on the UI thread.
_HN_MAX_ITEMS = 25        # most-recent submitted items inspected
_HN_MAX_KIDS = 16         # total replies-to-target fetched (in-edges)
_MASTODON_LIMIT = 40
_BLUESKY_LIMIT = 50
_BLUESKY_FOLLOW_LIMIT = 50   # follows + followers edges (social-graph depth)
_LEMMY_LIMIT = 20
_LEMMY_MAX_POSTS = 3      # threads expanded for co-commenters

_TAG = re.compile(r"<[^>]+>")
_HTML_ENT = {"&#x27;": "'", "&#x2F;": "/", "&quot;": '"', "&gt;": ">",
             "&lt;": "<", "&amp;": "&", "&nbsp;": " "}


def _strip_html(text) -> str:
    s = _TAG.sub(" ", str(text or ""))
    for k, v in _HTML_ENT.items():
        s = s.replace(k, v)
    return re.sub(r"\s+", " ", s).strip()


def _ts_iso(unix) -> str:
    try:
        return _dt.datetime.fromtimestamp(int(unix), _dt.timezone.utc).isoformat()
    except Exception:
        return ""


def _get_json(url: str, headers: dict | None = None):
    """Best-effort keyless GET → parsed JSON or None (never raises)."""
    try:
        r = httpx.get(url, timeout=_TIMEOUT, headers=headers or _UA)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception as exc:
        logger.debug("interaction_get_failed url=%s err=%s", url, exc)
        return None


def _event(platform, actor, peer, kind, direction, *, post_id="", when="",
           context="", url="") -> dict:
    """One normalized interaction edge (actor —kind→ peer)."""
    return {
        "platform": platform, "actor": actor, "peer": peer, "kind": kind,
        "direction": direction, "post_id": str(post_id or ""), "when": when or "",
        "context": _strip_html(context)[:160], "url": url or "",
    }


# --------------------------------------------------------------------------- #
# Hacker News (Firebase) — richest real author↔author reply edges, keyless
# --------------------------------------------------------------------------- #
def _hn_items(ids: list) -> dict:
    """Fetch HN items by id concurrently (bounded); dead/missing ones dropped."""
    uniq = [i for i in dict.fromkeys(ids) if i is not None]
    out: dict = {}
    if not uniq:
        return out

    def _one(i):
        return i, _get_json(f"https://hacker-news.firebaseio.com/v0/item/{i}.json")

    with ThreadPoolExecutor(max_workers=min(8, len(uniq))) as ex:
        for i, item in ex.map(_one, uniq):
            if isinstance(item, dict):
                out[i] = item
    return out


def collect_hackernews(username: str):
    posts, comments, interactions = [], [], []
    user = _get_json(f"https://hacker-news.firebaseio.com/v0/user/{username}.json")
    if not user or not user.get("id"):
        return posts, comments, interactions

    submitted = (user.get("submitted") or [])[:_HN_MAX_ITEMS]
    items = _hn_items(submitted)

    parents = _hn_items([it.get("parent") for it in items.values() if it.get("parent")])

    kid_ids: list = []
    for it in items.values():
        for k in (it.get("kids") or []):
            kid_ids.append(k)
        if len(kid_ids) >= _HN_MAX_KIDS:
            break
    kids = _hn_items(kid_ids[:_HN_MAX_KIDS])

    for iid, it in items.items():
        when = _ts_iso(it.get("time"))
        text = _strip_html(it.get("text") or it.get("title") or "")
        url = f"https://news.ycombinator.com/item?id={iid}"
        if it.get("type") == "comment":
            parent = parents.get(it.get("parent")) or {}
            peer = parent.get("by")
            comments.append({
                "platform": "hackernews", "id": str(iid), "author": username,
                "text": text, "parent_author": peer or "", "post_id": str(it.get("parent") or iid),
                "timestamp": when, "mentions": [], "score": None, "url": url,
            })
            if peer and peer != username:
                interactions.append(_event("hackernews", username, peer, "reply", "out",
                                           post_id=it.get("parent"), when=when, context=text, url=url))
        else:  # story / poll authored by the target
            posts.append({
                "platform": "hackernews", "id": str(iid), "author": username, "text": text,
                "mentions": [], "timestamp": when, "likes": it.get("score"),
                "comments": len(it.get("kids") or []), "url": url,
            })
        # replies *to* this item (in-edges) — whoever responded to the target
        for k in (it.get("kids") or []):
            kid = kids.get(k)
            if not kid:
                continue
            peer = kid.get("by")
            if peer and peer != username:
                interactions.append(_event("hackernews", username, peer, "reply", "in",
                                           post_id=iid, when=_ts_iso(kid.get("time")),
                                           context=kid.get("text") or "", url=url))
    return posts, comments, interactions


# --------------------------------------------------------------------------- #
# Mastodon — statuses carry reply target + mentions, keyless
# --------------------------------------------------------------------------- #
def collect_mastodon(username: str):
    posts, comments, interactions = [], [], []
    acc = _get_json(f"https://mastodon.social/api/v1/accounts/lookup?acct={username}")
    if not acc or not acc.get("id"):
        return posts, comments, interactions
    handle = acc.get("acct") or username
    statuses = _get_json(
        f"https://mastodon.social/api/v1/accounts/{acc['id']}/statuses?limit={_MASTODON_LIMIT}"
    )
    if not isinstance(statuses, list):
        return posts, comments, interactions

    for s in statuses:
        if not isinstance(s, dict):
            continue
        when = str(s.get("created_at") or "")[:19]
        text = _strip_html(s.get("content") or "")
        url = s.get("url") or ""
        sid = s.get("id")
        ment = [(m.get("acct") or "") for m in (s.get("mentions") or []) if m.get("acct")]
        posts.append({
            "platform": "mastodon", "id": str(sid), "author": handle, "text": text,
            "mentions": ment, "timestamp": when, "likes": s.get("favourites_count"),
            "comments": s.get("replies_count"), "url": url,
        })
        reply_peer = ""
        rid = s.get("in_reply_to_account_id")
        if rid:
            for m in (s.get("mentions") or []):
                if str(m.get("id")) == str(rid):
                    reply_peer = m.get("acct") or ""
                    break
            reply_peer = reply_peer or "(mastodon user)"
            if reply_peer and reply_peer != handle:
                interactions.append(_event("mastodon", handle, reply_peer, "reply", "out",
                                           post_id=sid, when=when, context=text, url=url))
        for m in ment:  # mention edges (skip the reply target, already counted)
            if m and m != handle and m != reply_peer:
                interactions.append(_event("mastodon", handle, m, "mention", "out",
                                           post_id=sid, when=when, context=text, url=url))
    return posts, comments, interactions


# --------------------------------------------------------------------------- #
# Bluesky — public AppView getAuthorFeed, keyless
# --------------------------------------------------------------------------- #
def collect_bluesky(username: str):
    posts, comments, interactions = [], [], []
    handle = username.lstrip("@")
    data = _get_json(
        "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
        f"?actor={handle}&limit={_BLUESKY_LIMIT}"
    )
    feed = (data or {}).get("feed") or []
    # (no early return on an empty feed — follow/follower edges below still count)
    for fi in feed:
        post = (fi or {}).get("post") or {}
        author = (post.get("author") or {}).get("handle") or ""
        rec = post.get("record") or {}
        when = str(rec.get("createdAt") or "")[:19]
        text = str(rec.get("text") or "")
        uri = post.get("uri") or ""
        if author and author != handle:
            # a post by someone else in the target's feed = the target reposted it
            interactions.append(_event("bluesky", handle, author, "repost", "out",
                                       post_id=uri, when=when, context=text, url=uri))
            continue
        posts.append({
            "platform": "bluesky", "id": uri, "author": handle, "text": text, "mentions": [],
            "timestamp": when, "likes": post.get("likeCount"),
            "comments": post.get("replyCount"), "url": uri,
        })
        reply = (fi or {}).get("reply") or {}
        parent_author = ((reply.get("parent") or {}).get("author") or {}).get("handle")
        if parent_author and parent_author != handle:
            interactions.append(_event("bluesky", handle, parent_author, "reply", "out",
                                       post_id=uri, when=when, context=text, url=uri))

    # Social-graph depth (probed live, keyless): who the target follows and who
    # follows them — explicit relationship edges, not just engagement.
    follows = _get_json(
        "https://public.api.bsky.app/xrpc/app.bsky.graph.getFollows"
        f"?actor={handle}&limit={_BLUESKY_FOLLOW_LIMIT}"
    )
    for f in ((follows or {}).get("follows") or [])[:_BLUESKY_FOLLOW_LIMIT]:
        peer = f.get("handle")
        if peer and peer != handle:
            interactions.append(_event(
                "bluesky", handle, peer, "follows", "out",
                context=str(f.get("displayName") or "")[:80],
                url=f"https://bsky.app/profile/{peer}"))
    followers = _get_json(
        "https://public.api.bsky.app/xrpc/app.bsky.graph.getFollowers"
        f"?actor={handle}&limit={_BLUESKY_FOLLOW_LIMIT}"
    )
    for f in ((followers or {}).get("followers") or [])[:_BLUESKY_FOLLOW_LIMIT]:
        peer = f.get("handle")
        if peer and peer != handle:
            interactions.append(_event(
                "bluesky", peer, handle, "follows", "in",
                context=str(f.get("displayName") or "")[:80],
                url=f"https://bsky.app/profile/{peer}"))
    return posts, comments, interactions


# --------------------------------------------------------------------------- #
# Lemmy — a user's comments → co-commenters on the same threads, keyless
# --------------------------------------------------------------------------- #
def collect_lemmy(username: str):
    posts, comments, interactions = [], [], []
    data = _get_json(
        f"https://lemmy.world/api/v3/user?username={username}&limit={_LEMMY_LIMIT}&sort=New"
    )
    if not data:
        return posts, comments, interactions

    for p in (data.get("posts") or [])[:10]:
        post = p.get("post") or {}
        counts = p.get("counts") or {}
        posts.append({
            "platform": "lemmy", "id": str(post.get("id")), "author": username,
            "text": (post.get("name") or "")[:200], "mentions": [],
            "timestamp": str(post.get("published") or "")[:19], "likes": counts.get("score"),
            "comments": counts.get("comments"), "url": post.get("ap_id") or "",
        })

    post_ids: list = []
    for c in (data.get("comments") or []):
        cm = c.get("comment") or {}
        pid = cm.get("post_id")
        comments.append({
            "platform": "lemmy", "id": str(cm.get("id")), "author": username,
            "text": _strip_html(cm.get("content") or ""), "parent_author": "",
            "post_id": str(pid), "timestamp": str(cm.get("published") or "")[:19],
            "mentions": [], "score": (c.get("counts") or {}).get("score"),
            "url": cm.get("ap_id") or "",
        })
        if pid is not None and pid not in post_ids:
            post_ids.append(pid)

    for pid in post_ids[:_LEMMY_MAX_POSTS]:
        listing = _get_json(
            f"https://lemmy.world/api/v3/comment/list?post_id={pid}&limit=30&sort=Top&type_=All"
        )
        for cc in (listing or {}).get("comments", []) or []:
            creator = (cc.get("creator") or {}).get("name") or ""
            cm = cc.get("comment") or {}
            if creator and creator != username:
                interactions.append(_event("lemmy", username, creator, "co_comment", "out",
                                           post_id=pid, when=str(cm.get("published") or "")[:19],
                                           context=cm.get("content") or "", url=cm.get("ap_id") or ""))
    return posts, comments, interactions


# --------------------------------------------------------------------------- #
# Orchestrator
# --------------------------------------------------------------------------- #
_COLLECTORS = {
    "hackernews": collect_hackernews,
    "mastodon": collect_mastodon,
    "bluesky": collect_bluesky,
    "lemmy": collect_lemmy,
}


def _safe_collect(name: str, username: str):
    try:
        return _COLLECTORS[name](username)
    except Exception as exc:
        logger.debug("interaction_source_failed source=%s err=%s", name, exc)
        return [], [], []


def gather_interactions(username: str, sources: list | None = None) -> dict:
    """Collect real posts/comments/interactions for ``username`` (keyless).

    Returns the normalized bundle ``{target, posts, comments, interactions,
    sources}``. Sources run concurrently; each is best-effort. Pure of side
    effects beyond the HTTP reads.
    """
    username = (username or "").strip().lstrip("@")
    bundle = {"target": username, "posts": [], "comments": [], "interactions": [], "sources": []}
    if not username:
        return bundle
    use = [s for s in (sources or list(_COLLECTORS)) if s in _COLLECTORS]
    if not use:
        return bundle

    results: dict = {}
    with ThreadPoolExecutor(max_workers=len(use)) as ex:
        futs = {ex.submit(_safe_collect, name, username): name for name in use}
        for fut in futs:
            results[futs[fut]] = fut.result()

    for name in use:
        posts, comments, interactions = results.get(name, ([], [], []))
        if posts or comments or interactions:
            bundle["sources"].append(name)
        bundle["posts"].extend(posts)
        bundle["comments"].extend(comments)
        bundle["interactions"].extend(interactions)
    return bundle
