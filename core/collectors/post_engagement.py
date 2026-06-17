"""
ONIX — Post Engagement Collector (paste a link → who engaged with it)
=====================================================================

The data layer of the **closeness tree**: given a social *post URL* it collects
every visible engager — commenters (with their actual comment text and thread
depth), likers and reposters — keyless, from platforms whose engagement is
genuinely public:

  * **Bluesky** — the flagship: the public AppView exposes the full thread
    (``getPostThread``), the **complete likers list** (``getLikes``) and
    reposters (``getRepostedBy``), all with display names and avatars.
  * **Hacker News** — the full comment tree via the Firebase API.
  * **Mastodon** — replies via ``/context`` plus public ``favourited_by`` /
    ``reblogged_by`` on instances that expose them.
  * **Lemmy** — the post's comment list.

**Honesty note (Facebook / Instagram / X / TikTok):** these sit behind login
walls; their commenter/liker lists are *not* reachable keylessly. ONIX tells
the operator that straight instead of returning fake data — see
``WALLED_PLATFORMS``. The adapter design means a platform can be added the day
a lawful, keyless path exists.

Every engager row is normalized to::

    {"handle", "display", "avatar", "kind": comment|like|repost,
     "text", "when", "depth", "url"}

``collect_post_engagement(url)`` is the single entry point; profile URLs (or
bare usernames) fall back to the existing interaction collector so *any* paste
produces a closeness tree.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urlparse, parse_qs

from core.collectors.social_interactions import _get_json, _strip_html, _ts_iso

logger = logging.getLogger(__name__)

_BSKY_APP = "https://public.api.bsky.app/xrpc"
_HN_API = "https://hacker-news.firebaseio.com/v0"

_HN_MAX_COMMENTS = 80          # total comment nodes walked in the tree
_BSKY_THREAD_DEPTH = 8
_BSKY_LIKE_PAGES = 2           # x100 likers
_MASTODON_FAV_PAGES = 1        # x80

WALLED_PLATFORMS = {
    "facebook.com": "Facebook", "m.facebook.com": "Facebook",
    "instagram.com": "Instagram", "www.instagram.com": "Instagram",
    "twitter.com": "X/Twitter", "x.com": "X/Twitter",
    "tiktok.com": "TikTok", "www.tiktok.com": "TikTok",
}

_WALLED_NOTE = (
    "{site} keeps commenter/liker lists behind a login wall — there is no "
    "keyless, ToS-compliant way to collect them, so ONIX won't pretend to. "
    "Paste a Bluesky / Hacker News / Mastodon / Lemmy post URL for a full "
    "engagement tree, or run a profile closeness analysis on a handle "
    "(works live on HN / Mastodon / Bluesky / Lemmy)."
)


def _engager(handle, kind, *, display="", avatar="", text="", when="",
             depth=1, url="") -> dict:
    return {"handle": str(handle or "").lstrip("@"), "display": display or "",
            "avatar": avatar or "", "kind": kind, "text": _strip_html(text)[:240],
            "when": when or "", "depth": int(depth), "url": url or ""}


# --------------------------------------------------------------------------- #
# URL recognition
# --------------------------------------------------------------------------- #
def parse_social_url(url: str) -> dict:
    """Classify a pasted link. Returns ``{"platform": ..., ...}`` — platform is
    ``walled``/``unknown`` when no keyless engagement path exists."""
    raw = (url or "").strip()
    if not raw:
        return {"platform": "unknown"}
    if "://" not in raw:
        if "/" not in raw and " " not in raw:
            return {"platform": "profile", "handle": raw.lstrip("@")}
        raw = "https://" + raw
    try:
        p = urlparse(raw)
    except Exception:
        return {"platform": "unknown"}
    host = (p.netloc or "").lower().split(":")[0]
    path = p.path or ""

    for walled, site in WALLED_PLATFORMS.items():
        if host == walled or host.endswith("." + walled):
            return {"platform": "walled", "site": site, "url": raw}

    if host in ("bsky.app", "www.bsky.app", "main.bsky.dev"):
        m = re.match(r"^/profile/([^/]+)/post/([^/]+)/?$", path)
        if m:
            return {"platform": "bluesky", "actor": m.group(1), "rkey": m.group(2),
                    "url": raw}
        m = re.match(r"^/profile/([^/]+)/?$", path)
        if m:
            return {"platform": "profile", "handle": m.group(1), "source": "bluesky"}
        return {"platform": "unknown"}

    if host == "news.ycombinator.com":
        q = parse_qs(p.query or "")
        if path.startswith("/item") and q.get("id"):
            return {"platform": "hackernews", "item_id": q["id"][0], "url": raw}
        if path.startswith("/user") and q.get("id"):
            return {"platform": "profile", "handle": q["id"][0], "source": "hackernews"}
        return {"platform": "unknown"}

    if "/post/" in path and re.match(r"^/post/\d+/?$", path):
        return {"platform": "lemmy", "instance": host,
                "post_id": path.strip("/").split("/")[-1], "url": raw}

    # Mastodon-style: /@user/123456789  or  /@user@otherhost/123…
    m = re.match(r"^/@([^/]+)/(\d+)/?$", path)
    if m:
        return {"platform": "mastodon", "instance": host, "acct": m.group(1),
                "status_id": m.group(2), "url": raw}
    m = re.match(r"^/@([^/]+)/?$", path)
    if m:
        return {"platform": "profile", "handle": m.group(1), "source": "mastodon"}

    return {"platform": "unknown"}


# --------------------------------------------------------------------------- #
# Bluesky — thread + FULL likers list + reposters (all public, keyless)
# --------------------------------------------------------------------------- #
def _bsky_resolve_did(actor: str) -> str:
    if actor.startswith("did:"):
        return actor
    data = _get_json(f"{_BSKY_APP}/com.atproto.identity.resolveHandle?handle={actor}")
    return (data or {}).get("did") or ""


def _bsky_walk_replies(node: dict, author: str, out: list, depth: int = 1) -> None:
    for child in (node.get("replies") or []):
        post = (child or {}).get("post") or {}
        who = (post.get("author") or {})
        handle = who.get("handle") or ""
        rec = post.get("record") or {}
        if handle and handle != author:
            out.append(_engager(
                handle, "comment", display=who.get("displayName") or "",
                avatar=who.get("avatar") or "", text=rec.get("text") or "",
                when=str(rec.get("createdAt") or "")[:19], depth=depth,
                url=post.get("uri") or ""))
        _bsky_walk_replies(child, author, out, depth + 1)


def collect_bluesky_post(actor: str, rkey: str, url: str = "") -> dict:
    did = _bsky_resolve_did(actor)
    if not did:
        return {"platform": "bluesky", "url": url, "author": actor, "engagers": [],
                "notes": [f"Could not resolve Bluesky handle '{actor}'."]}
    uri = f"at://{did}/app.bsky.feed.post/{rkey}"

    engagers: list[dict] = []
    author_handle, post_text, when, avatar = actor.lstrip("@"), "", "", ""

    thread = _get_json(f"{_BSKY_APP}/app.bsky.feed.getPostThread"
                       f"?uri={uri}&depth={_BSKY_THREAD_DEPTH}")
    root = ((thread or {}).get("thread") or {})
    root_post = root.get("post") or {}
    if root_post:
        who = root_post.get("author") or {}
        author_handle = who.get("handle") or author_handle
        avatar = who.get("avatar") or ""
        rec = root_post.get("record") or {}
        post_text = str(rec.get("text") or "")
        when = str(rec.get("createdAt") or "")[:19]
    _bsky_walk_replies(root, author_handle, engagers)

    cursor = ""
    for _ in range(_BSKY_LIKE_PAGES):
        likes = _get_json(f"{_BSKY_APP}/app.bsky.feed.getLikes?uri={uri}&limit=100"
                          + (f"&cursor={cursor}" if cursor else ""))
        for like in ((likes or {}).get("likes") or []):
            who = (like or {}).get("actor") or {}
            if who.get("handle") and who["handle"] != author_handle:
                engagers.append(_engager(
                    who["handle"], "like", display=who.get("displayName") or "",
                    avatar=who.get("avatar") or "",
                    when=str(like.get("createdAt") or "")[:19],
                    url=f"https://bsky.app/profile/{who['handle']}"))
        cursor = (likes or {}).get("cursor") or ""
        if not cursor:
            break

    reposts = _get_json(f"{_BSKY_APP}/app.bsky.feed.getRepostedBy?uri={uri}&limit=100")
    for who in ((reposts or {}).get("repostedBy") or []):
        if who.get("handle") and who["handle"] != author_handle:
            engagers.append(_engager(
                who["handle"], "repost", display=who.get("displayName") or "",
                avatar=who.get("avatar") or "",
                url=f"https://bsky.app/profile/{who['handle']}"))

    return {"platform": "bluesky", "url": url or f"https://bsky.app/profile/{actor}/post/{rkey}",
            "author": author_handle, "author_avatar": avatar,
            "post_text": post_text, "when": when, "engagers": engagers, "notes": []}


# --------------------------------------------------------------------------- #
# Hacker News — the full comment tree
# --------------------------------------------------------------------------- #
def collect_hackernews_post(item_id: str, url: str = "") -> dict:
    root = _get_json(f"{_HN_API}/item/{item_id}.json")
    if not root:
        return {"platform": "hackernews", "url": url, "author": "", "engagers": [],
                "notes": [f"HN item {item_id} not found."]}
    author = root.get("by") or ""
    engagers: list[dict] = []
    budget = [_HN_MAX_COMMENTS]

    def walk(item: dict, depth: int) -> None:
        for kid_id in (item.get("kids") or []):
            if budget[0] <= 0:
                return
            budget[0] -= 1
            kid = _get_json(f"{_HN_API}/item/{kid_id}.json")
            if not kid or kid.get("deleted") or kid.get("dead"):
                continue
            who = kid.get("by") or ""
            if who and who != author:
                engagers.append(_engager(
                    who, "comment", text=kid.get("text") or "",
                    when=_ts_iso(kid.get("time")), depth=depth,
                    url=f"https://news.ycombinator.com/item?id={kid_id}"))
            walk(kid, depth + 1)

    walk(root, 1)
    return {"platform": "hackernews",
            "url": url or f"https://news.ycombinator.com/item?id={item_id}",
            "author": author, "post_text": _strip_html(root.get("title")
                                                       or root.get("text") or ""),
            "when": _ts_iso(root.get("time")), "engagers": engagers,
            "notes": [] if engagers else ["No public engagement on this item yet."]}


# --------------------------------------------------------------------------- #
# Mastodon — replies + public favourites/boosts
# --------------------------------------------------------------------------- #
def collect_mastodon_post(instance: str, status_id: str, url: str = "") -> dict:
    base = f"https://{instance}/api/v1/statuses/{status_id}"
    status = _get_json(base)
    if not status:
        return {"platform": "mastodon", "url": url, "author": "", "engagers": [],
                "notes": [f"Status {status_id} not found on {instance}."]}
    acct = (status.get("account") or {})
    author = acct.get("acct") or ""
    engagers: list[dict] = []

    ctx = _get_json(f"{base}/context")
    for s in ((ctx or {}).get("descendants") or []):
        who = (s or {}).get("account") or {}
        handle = who.get("acct") or ""
        if handle and handle != author:
            engagers.append(_engager(
                handle, "comment", display=who.get("display_name") or "",
                avatar=who.get("avatar") or "", text=s.get("content") or "",
                when=str(s.get("created_at") or "")[:19],
                depth=1 + (0 if str(s.get("in_reply_to_id")) == str(status_id) else 1),
                url=s.get("url") or ""))

    notes = []
    favs = _get_json(f"{base}/favourited_by?limit=80")
    if isinstance(favs, list):
        for who in favs:
            handle = (who or {}).get("acct") or ""
            if handle and handle != author:
                engagers.append(_engager(
                    handle, "like", display=who.get("display_name") or "",
                    avatar=who.get("avatar") or "", url=who.get("url") or ""))
    else:
        notes.append(f"{instance} does not expose the favourites list publicly.")
    boosts = _get_json(f"{base}/reblogged_by?limit=80")
    if isinstance(boosts, list):
        for who in boosts:
            handle = (who or {}).get("acct") or ""
            if handle and handle != author:
                engagers.append(_engager(
                    handle, "repost", display=who.get("display_name") or "",
                    avatar=who.get("avatar") or "", url=who.get("url") or ""))

    return {"platform": "mastodon", "url": url or status.get("url") or "",
            "author": author, "author_avatar": acct.get("avatar") or "",
            "post_text": _strip_html(status.get("content") or ""),
            "when": str(status.get("created_at") or "")[:19],
            "engagers": engagers, "notes": notes}


# --------------------------------------------------------------------------- #
# Lemmy — the post's comment list
# --------------------------------------------------------------------------- #
def collect_lemmy_post(instance: str, post_id: str, url: str = "") -> dict:
    post = _get_json(f"https://{instance}/api/v3/post?id={post_id}")
    pv = ((post or {}).get("post_view") or {})
    author = ((pv.get("creator") or {}).get("name")) or ""
    listing = _get_json(f"https://{instance}/api/v3/comment/list"
                        f"?post_id={post_id}&limit=80&sort=Top&type_=All")
    engagers: list[dict] = []
    for cc in ((listing or {}).get("comments") or []):
        who = (cc.get("creator") or {})
        cm = cc.get("comment") or {}
        handle = who.get("name") or ""
        if handle and handle != author:
            depth = max(1, len(str(cm.get("path") or "0").split(".")) - 2)
            engagers.append(_engager(
                handle, "comment", display=who.get("display_name") or "",
                avatar=who.get("avatar") or "", text=cm.get("content") or "",
                when=str(cm.get("published") or "")[:19], depth=depth,
                url=cm.get("ap_id") or ""))
    return {"platform": "lemmy", "url": url or ((pv.get("post") or {}).get("ap_id") or ""),
            "author": author,
            "post_text": ((pv.get("post") or {}).get("name") or "")[:240],
            "when": str(((pv.get("post") or {}).get("published") or ""))[:19],
            "engagers": engagers,
            "notes": [] if engagers else ["No comments on this post yet."]}


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def collect_post_engagement(url: str) -> dict:
    """Paste anything → engagement data (or an honest explanation).

    Post URLs collect that post's engagers. Profile URLs / bare handles return
    ``{"platform": "profile", ...}`` so the caller can run the profile-level
    closeness flow (``gather_interactions``).
    """
    parsed = parse_social_url(url)
    platform = parsed.get("platform")
    if platform == "bluesky":
        return collect_bluesky_post(parsed["actor"], parsed["rkey"], parsed.get("url", ""))
    if platform == "hackernews":
        return collect_hackernews_post(parsed["item_id"], parsed.get("url", ""))
    if platform == "mastodon":
        return collect_mastodon_post(parsed["instance"], parsed["status_id"],
                                     parsed.get("url", ""))
    if platform == "lemmy":
        return collect_lemmy_post(parsed["instance"], parsed["post_id"],
                                  parsed.get("url", ""))
    if platform == "profile":
        return {"platform": "profile", "handle": parsed.get("handle", ""),
                "source": parsed.get("source", ""), "engagers": [], "notes": []}
    if platform == "walled":
        return {"platform": "walled", "url": url, "author": "", "engagers": [],
                "notes": [_WALLED_NOTE.format(site=parsed.get("site", "This platform"))]}
    return {"platform": "unknown", "url": url, "author": "", "engagers": [],
            "notes": ["Unrecognized link. Supported: Bluesky / Hacker News / "
                      "Mastodon / Lemmy post or profile URLs, or a bare handle."]}
