"""Real social deep-dive collectors with honest keyless limits.

The helpers here collect only public, unauthenticated data. They can parse
provided HTML in tests or perform bounded live requests in production. When a
platform keeps a field behind a login wall, the result says that explicitly.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import quote, urljoin

import httpx
from bs4 import BeautifulSoup

from core.opsec import IdentityRotator, IntelligentThrottler

_URL_RE = re.compile(r"https?://[^\s\"'<>]+")
_HASHTAG_RE = re.compile(r"(?<!\w)#([\w\u0600-\u06ff_]+)")
_MENTION_RE = re.compile(r"(?<!\w)@([\w.\-_]+)")


def _clean(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _abs(url: str, base: str = "https://mbasic.facebook.com") -> str:
    if not url:
        return ""
    return url if url.startswith("http") else urljoin(base, url)


def extract_facebook_post_id(url: str) -> str:
    """Best-effort extraction of a Facebook public post/story id."""
    raw = str(url or "")
    patterns = [
        r"[?&](?:story_fbid|fbid|ft_ent_identifier)=([A-Za-z0-9_.:-]+)",
        r"/posts/([A-Za-z0-9_.:-]+)",
        r"/videos/([A-Za-z0-9_.:-]+)",
        r"/permalink/([A-Za-z0-9_.:-]+)",
        r"/photos/[^/]+/([A-Za-z0-9_.:-]+)",
    ]
    for pat in patterns:
        m = re.search(pat, raw, re.I)
        if m:
            return m.group(1)
    return ""


def _fetch(url: str, platform: str) -> tuple[int, str]:
    throttler = IntelligentThrottler(platform)
    identity = IdentityRotator()
    throttler.wait()
    try:
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            resp = client.get(url, headers=identity.get_identity(platform))
            throttler.record_response(resp.status_code)
            return resp.status_code, resp.text
    except Exception as exc:
        return 0, str(exc)


def _wayback_html(url: str, platform: str = "facebook") -> str | None:
    """Layer-4 fallback: fetch the closest public Wayback Machine snapshot HTML.

    Keyless, public archive only. Best-effort: returns None on any failure so the
    caller can fall through to an honest 'login-walled' notice.
    """
    try:
        status, body = _fetch(
            f"https://archive.org/wayback/available?url={quote(url, safe='')}", platform)
        if status != 200:
            return None
        snap = (json.loads(body).get("archived_snapshots") or {}).get("closest") or {}
        snap_url = snap.get("url")
        if not snap_url:
            return None
        st, html = _fetch(snap_url, platform)
        return html if st == 200 and html else None
    except Exception:
        return None


def parse_facebook_reactions(html: str, base_url: str = "https://mbasic.facebook.com") -> list[dict]:
    """Parse visible public reaction rows from mbasic-like HTML."""
    soup = BeautifulSoup(html or "", "lxml")
    rows: list[dict] = []
    seen: set[str] = set()
    for a in soup.select("a[href]"):
        href = a.get("href") or ""
        text = _clean(a.get_text(" "))
        if not text or len(text) > 120:
            continue
        if not (
            "profile.php" in href
            or re.search(r"/[A-Za-z0-9_.-]+(?:\?|$)", href)
        ):
            continue
        if any(skip in href for skip in ("/ufi/", "/a/like.php", "/reactions/picker")):
            continue
        profile_url = _abs(href, base_url)
        key = profile_url.split("&")[0].split("?refid=")[0]
        if key in seen:
            continue
        seen.add(key)
        context = _clean(a.parent.get_text(" ") if a.parent else text)
        mutual = 0
        m = re.search(r"(\d+)\s+mutual", context, re.I)
        if m:
            mutual = int(m.group(1))
        rows.append({
            "name": text,
            "profile_url": profile_url,
            "mutual_friends": mutual,
            "source": "mbasic_public_html",
        })
    return rows


def parse_facebook_comments(html: str, base_url: str = "https://mbasic.facebook.com") -> list[dict]:
    """Parse visible public comments from a Facebook/mbasic page."""
    soup = BeautifulSoup(html or "", "lxml")
    blocks = soup.select('[data-sigil*="comment"], div.comment, div[id^="comment"]')
    if not blocks:
        blocks = [
            node for node in soup.find_all("div")
            if node.find("a", href=True) and len(_clean(node.get_text(" "))) > 20
        ][:80]
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for block in blocks:
        author_link = block.select_one('h3 a[href], a[href*="profile.php"], a[href^="/"]')
        if not author_link:
            continue
        author = _clean(author_link.get_text(" "))
        if not author or author.lower() in {"like", "reply", "share"}:
            continue
        text_node = block.select_one("p") or block
        text = _clean(text_node.get_text(" "))
        text = re.sub(r"\b(Like|Reply|Share|Edited)\b", " ", text, flags=re.I)
        text = _clean(text.replace(author, "", 1))
        if not text or len(text) < 2:
            continue
        key = (author.lower(), text[:80].lower())
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "author": author,
            "profile_url": _abs(author_link.get("href") or "", base_url),
            "text": text[:1000],
            "language_hint": _language_hint(text),
            "sentiment": _simple_sentiment(text),
            "replies_count": _reply_count(block),
            "interaction_score": _comment_score(text, _reply_count(block)),
        })
    return out


def collect_facebook_reactions(post_url: str, html: str | None = None) -> dict:
    post_id = extract_facebook_post_id(post_url)
    if html is None:
        if not post_id:
            return _platform_limited("facebook", post_url, "Could not extract a public post id.")
        url = (
            "https://mbasic.facebook.com/ufi/reaction/profile/browser/"
            f"?ft_ent_identifier={post_id}"
        )
        status, html = _fetch(url, "facebook")
        if status == 429:
            return {"platform": "facebook", "post_id": post_id, "status": "rate_limited",
                    "likes": [], "notes": ["Facebook returned HTTP 429; collection cooled off."]}
        if status in (401, 403) or "login" in (html or "").lower()[:2000]:
            archived = _wayback_html(post_url, "facebook")
            if archived and parse_facebook_reactions(archived):
                html = archived
            else:
                return _platform_limited(
                    "facebook", post_url,
                    "Visible reaction lists are behind a login wall for this post; "
                    "no public Wayback snapshot had them either.")
        elif status != 200:
            return {"platform": "facebook", "post_id": post_id, "status": "error",
                    "likes": [], "notes": [f"HTTP {status} while fetching reactions."]}
    likes = parse_facebook_reactions(html or "")
    return {
        "platform": "facebook",
        "post_id": post_id,
        "status": "found" if likes else "not_found",
        "likes": likes,
        "total_likes": len(likes),
        "confidence": 0.85 if likes else 0.0,
        "notes": [] if likes else ["No visible public reactions were parsed."],
    }


def collect_facebook_comments(post_url: str, html: str | None = None) -> dict:
    post_id = extract_facebook_post_id(post_url)
    if html is None:
        url = post_url.replace("www.facebook.com", "mbasic.facebook.com")
        status, html = _fetch(url, "facebook")
        if status == 429:
            return {"platform": "facebook", "post_id": post_id, "status": "rate_limited",
                    "comments": [], "notes": ["Facebook returned HTTP 429; collection cooled off."]}
        if status in (401, 403) or "login" in (html or "").lower()[:2000]:
            archived = _wayback_html(url, "facebook")
            if archived and parse_facebook_comments(archived):
                html = archived
            else:
                return _platform_limited(
                    "facebook", post_url,
                    "Visible comment threads are behind a login wall for this post; "
                    "no public Wayback snapshot had them either.")
        elif status != 200:
            return {"platform": "facebook", "post_id": post_id, "status": "error",
                    "comments": [], "notes": [f"HTTP {status} while fetching comments."]}
    comments = parse_facebook_comments(html or "")
    authors = Counter(c["author"] for c in comments)
    return {
        "platform": "facebook",
        "post_id": post_id,
        "status": "found" if comments else "not_found",
        "comments": comments,
        "top_commenters": authors.most_common(10),
        "conversation_threads": sum(1 for c in comments if c.get("replies_count", 0) > 0),
        "notes": [] if comments else ["No visible public comments were parsed."],
    }


def collect_instagram_posts(handle: str, limit: int = 12, posts: list[dict] | None = None) -> dict:
    if posts is not None:
        return summarize_instagram_posts(str(handle or ""), posts)
    try:
        import instaloader
    except Exception:
        return {"platform": "instagram", "target": handle, "status": "error",
                "posts": [], "notes": ["Install instaloader to collect public Instagram posts."]}
    target = str(handle or "").strip().lstrip("@")
    if not target:
        return {"platform": "instagram", "target": target, "status": "error",
                "posts": [], "notes": ["Empty Instagram handle."]}
    loader = instaloader.Instaloader(
        quiet=True, download_pictures=False, download_videos=False,
        save_metadata=False, compress_json=False,
    )
    rows: list[dict] = []
    try:
        profile = instaloader.Profile.from_username(loader.context, target)
        if profile.is_private:
            return {"platform": "instagram", "target": target, "status": "not_found",
                    "posts": [], "notes": ["Instagram profile is private."]}
        for i, post in enumerate(profile.get_posts()):
            if i >= limit:
                break
            rows.append({
                "shortcode": post.shortcode,
                "url": f"https://www.instagram.com/p/{post.shortcode}/",
                "caption": post.caption or "",
                "likes": post.likes,
                "comments": post.comments,
                "timestamp": post.date_utc.replace(tzinfo=timezone.utc).isoformat(),
                "is_video": bool(post.is_video),
                "location": getattr(post.location, "name", "") if post.location else "",
            })
    except Exception as exc:
        return {"platform": "instagram", "target": target, "status": "error",
                "posts": [], "notes": [str(exc)[:240]]}
    return summarize_instagram_posts(target, rows)


def summarize_instagram_posts(handle: str, posts: list[dict]) -> dict:
    tags: Counter = Counter()
    mentions: Counter = Counter()
    locations: Counter = Counter()
    hours: Counter = Counter()
    total_likes = total_comments = 0
    for p in posts:
        text = str(p.get("caption") or p.get("text") or "")
        tags.update(t.lower() for t in _HASHTAG_RE.findall(text))
        mentions.update(m.lower() for m in _MENTION_RE.findall(text))
        if p.get("location"):
            locations[str(p["location"])] += 1
        total_likes += int(p.get("likes") or 0)
        total_comments += int(p.get("comments") or 0)
        dt = _parse_time(p.get("timestamp") or p.get("date"))
        if dt:
            hours[dt.hour] += 1
    n = len(posts)
    return {
        "platform": "instagram",
        "target": handle,
        "status": "found" if posts else "not_found",
        "posts": posts,
        "post_count": n,
        "hashtags": tags.most_common(20),
        "mentions": mentions.most_common(20),
        "locations": locations.most_common(20),
        "posting_hours": dict(hours),
        "engagement": {
            "avg_likes": round(total_likes / n, 2) if n else 0,
            "avg_comments": round(total_comments / n, 2) if n else 0,
            "total_likes": total_likes,
            "total_comments": total_comments,
        },
    }


def collect_tiktok_videos(target: str, limit: int = 10, videos: list[dict] | None = None) -> dict:
    if videos is not None:
        return summarize_tiktok_videos(target, videos)
    try:
        import yt_dlp
    except Exception:
        return {"platform": "tiktok", "target": target, "status": "error",
                "videos": [], "notes": ["Install yt-dlp to collect public TikTok metadata."]}
    q = str(target or "").strip()
    if not q:
        return {"platform": "tiktok", "target": q, "status": "error",
                "videos": [], "notes": ["Empty TikTok target."]}
    source = q if q.startswith("http") else f"https://www.tiktok.com/@{q.lstrip('@')}"
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True,
            "skip_download": True, "playlistend": limit, "socket_timeout": 15}
    rows: list[dict] = []
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(source, download=False)
        entries = (info or {}).get("entries") or ([info] if info else [])
        for e in entries[:limit]:
            if not e:
                continue
            rows.append({
                "id": e.get("id") or "",
                "url": e.get("url") or e.get("webpage_url") or "",
                "title": e.get("title") or "",
                "timestamp": e.get("timestamp") or e.get("upload_date") or "",
                "duration": e.get("duration"),
                "view_count": e.get("view_count"),
                "uploader": e.get("uploader") or e.get("channel") or "",
            })
    except Exception as exc:
        return {"platform": "tiktok", "target": target, "status": "error",
                "videos": [], "notes": [str(exc)[:240]]}
    return summarize_tiktok_videos(target, rows)


def summarize_tiktok_videos(target: str, videos: list[dict]) -> dict:
    words: Counter = Counter()
    total_views = 0
    for v in videos:
        words.update(w.lower() for w in re.findall(r"[A-Za-z0-9\u0600-\u06ff]{3,}", str(v.get("title") or "")))
        total_views += int(v.get("view_count") or 0)
    return {
        "platform": "tiktok",
        "target": target,
        "status": "found" if videos else "not_found",
        "videos": videos,
        "video_count": len(videos),
        "top_terms": words.most_common(15),
        "total_views": total_views,
    }


def collect_twitter_x_posts(query: str, limit: int = 10, posts: list[dict] | None = None) -> dict:
    if posts is not None:
        return summarize_twitter_x_posts(query, posts)
    try:
        import snscrape.modules.twitter as sntwitter
    except Exception:
        return {"platform": "x", "target": query, "status": "error",
                "posts": [], "notes": ["Install snscrape to collect public X/Twitter posts."]}
    rows: list[dict] = []
    try:
        for i, item in enumerate(sntwitter.TwitterSearchScraper(str(query)).get_items()):
            if i >= limit:
                break
            rows.append({
                "id": str(getattr(item, "id", "")),
                "url": str(getattr(item, "url", "")),
                "text": str(getattr(item, "rawContent", "") or getattr(item, "content", "")),
                "timestamp": str(getattr(item, "date", "")),
                "reply_count": getattr(item, "replyCount", 0),
                "retweet_count": getattr(item, "retweetCount", 0),
                "like_count": getattr(item, "likeCount", 0),
            })
    except Exception as exc:
        return {"platform": "x", "target": query, "status": "error",
                "posts": [], "notes": [str(exc)[:240]]}
    return summarize_twitter_x_posts(query, rows)


def summarize_twitter_x_posts(query: str, posts: list[dict]) -> dict:
    tags = Counter()
    mentions = Counter()
    engagement = 0
    for p in posts:
        text = str(p.get("text") or "")
        tags.update(t.lower() for t in _HASHTAG_RE.findall(text))
        mentions.update(m.lower() for m in _MENTION_RE.findall(text))
        engagement += int(p.get("reply_count") or 0) + int(p.get("retweet_count") or 0) + int(p.get("like_count") or 0)
    return {
        "platform": "x",
        "target": query,
        "status": "found" if posts else "not_found",
        "posts": posts,
        "post_count": len(posts),
        "hashtags": tags.most_common(20),
        "mentions": mentions.most_common(20),
        "engagement_total": engagement,
    }


def _platform_limited(platform: str, url: str, reason: str) -> dict:
    return {
        "platform": platform,
        "url": url,
        "status": "not_found",
        "likes": [],
        "comments": [],
        "notes": [reason, "ONIX did not fabricate hidden engagement data."],
    }


def _language_hint(text: str) -> str:
    if re.search(r"[\u0600-\u06ff]", text or ""):
        return "ar"
    return "en" if re.search(r"[A-Za-z]", text or "") else "unknown"


def _simple_sentiment(text: str) -> str:
    s = (text or "").lower()
    pos = sum(1 for w in ("great", "congrats", "love", "thanks", "مبروك", "جميل") if w in s)
    neg = sum(1 for w in ("bad", "hate", "scam", "fake", "سيء", "وحش") if w in s)
    return "positive" if pos > neg else "negative" if neg > pos else "neutral"


def _reply_count(block) -> int:
    text = _clean(block.get_text(" ") if block else "")
    m = re.search(r"(\d+)\s+repl", text, re.I)
    return int(m.group(1)) if m else 0


def _comment_score(text: str, replies: int) -> float:
    length = min(len(text or "") / 240.0, 1.0)
    return round(min(1.0, 0.2 + length * 0.5 + min(replies, 5) * 0.06), 2)


def _parse_time(value) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        s = str(value)
        if re.fullmatch(r"\d{8}", s):
            return datetime.strptime(s, "%Y%m%d").replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def media_urls_from_posts(items: list[dict]) -> list[str]:
    urls: list[str] = []
    for item in items:
        for key in ("url", "image_url", "video_url", "display_url"):
            val = item.get(key)
            if isinstance(val, str) and val.startswith("http"):
                urls.append(val)
        for match in _URL_RE.findall(json.dumps(item, ensure_ascii=False)):
            if any(ext in match.lower() for ext in (".jpg", ".jpeg", ".png", ".webp", ".mp4")):
                urls.append(match)
    return list(dict.fromkeys(urls))
