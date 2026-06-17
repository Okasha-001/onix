"""
ONIX — Live Social Watch ("في بوست جديد ولا لأ؟")
=================================================

Paste a profile/channel link → ONIX checks it for NEW posts and fires an
alert the moment something appears. Keyless platforms that genuinely expose
public post feeds:

  * **Bluesky** (public AppView feed)      * **Mastodon** (public statuses)
  * **Hacker News** (user submissions)     * **Lemmy** (user posts)
  * **Telegram channels** (public t.me/s preview)
  * **YouTube channels** (official RSS)    * **Reddit** (user/subreddit RSS)
  * any **RSS/Atom** feed URL

Facebook / Instagram / X / TikTok are login-walled — ``parse_watch_link``
says so honestly instead of pretending (same policy as the closeness tree).

State lives in ``~/.onix/watchlist.json``: per watch the set of already-seen
post ids, so ``check()`` returns exactly the NEW posts. All network calls are
injectable for tests.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from core.collectors.social_interactions import _get_json, _strip_html

WATCHLIST_FILE = Path.home() / ".onix" / "watchlist.json"

WALLED = {"facebook.com": "Facebook", "instagram.com": "Instagram",
          "x.com": "X/Twitter", "twitter.com": "X/Twitter",
          "tiktok.com": "TikTok"}

_WALLED_NOTE = ("{site} keeps its feed behind a login wall — keyless live "
                "monitoring is not possible, and ONIX won't fake it. "
                "Watchable now: Bluesky, Mastodon, Telegram channels, "
                "YouTube, Hacker News, Lemmy, Reddit, any RSS feed.")


def _get_text(url: str) -> str:
    import httpx
    try:
        r = httpx.get(url, timeout=15, follow_redirects=True,
                      headers={"User-Agent": "ONIX-OSINT/2.0"})
        return r.text if r.status_code == 200 else ""
    except Exception:
        return ""


# ── link recognition ────────────────────────────────────────────────────────
def parse_watch_link(link: str) -> dict:
    raw = (link or "").strip()
    if not raw:
        return {"platform": "unknown"}
    if "://" not in raw:
        raw = "https://" + raw
    try:
        p = urlparse(raw)
    except Exception:
        return {"platform": "unknown"}
    host = (p.netloc or "").lower().split(":")[0].removeprefix("www.")
    path = (p.path or "").strip("/")

    for w, site in WALLED.items():
        if host == w or host.endswith("." + w):
            return {"platform": "walled", "site": site,
                    "note": _WALLED_NOTE.format(site=site)}

    if host == "bsky.app" and path.startswith("profile/"):
        return {"platform": "bluesky", "handle": path.split("/")[1], "url": raw}
    if host == "news.ycombinator.com" and "id=" in (p.query or ""):
        user = re.search(r"id=([^&]+)", p.query).group(1)
        return {"platform": "hackernews", "handle": user, "url": raw}
    if host in ("t.me", "telegram.me"):
        parts = [x for x in path.split("/") if x]
        if parts and parts[0] == "s" and len(parts) > 1:
            channel = parts[1]          # t.me/s/<channel> preview form
        else:
            channel = parts[0] if parts else ""
        return {"platform": "telegram", "handle": channel or path, "url": raw}
    if host.endswith("youtube.com") or host == "youtu.be":
        if "channel/" in path:
            return {"platform": "youtube",
                    "channel_id": path.split("channel/")[1].split("/")[0],
                    "url": raw}
        m = re.search(r"@([\w.\-]+)", path)
        if m:
            return {"platform": "youtube", "handle": "@" + m.group(1), "url": raw}
        return {"platform": "unknown"}
    if host.endswith("reddit.com"):
        m = re.match(r"(user|u|r)/([^/]+)", path)
        if m:
            kind = "user" if m.group(1) in ("user", "u") else "r"
            return {"platform": "reddit", "kind": kind,
                    "handle": m.group(2), "url": raw}
        return {"platform": "unknown"}
    if path.startswith("@") and "/" not in path:
        return {"platform": "mastodon", "instance": host,
                "handle": path.lstrip("@"), "url": raw}
    if re.match(r"^u/[^/]+$", path):
        return {"platform": "lemmy", "instance": host,
                "handle": path.split("/")[1], "url": raw}
    if path.endswith((".rss", ".xml", "/feed", "/rss", "atom.xml")) \
            or "feed" in path:
        return {"platform": "rss", "url": raw}
    return {"platform": "unknown"}


# ── per-platform fetchers → [{id, text, when, url}] newest-first ────────────
def _fetch_bluesky(w):
    data = _get_json("https://public.api.bsky.app/xrpc/app.bsky.feed."
                     f"getAuthorFeed?actor={w['handle']}&limit=20")
    out = []
    for fi in (data or {}).get("feed", []):
        post = (fi or {}).get("post") or {}
        rec = post.get("record") or {}
        uri = post.get("uri", "")
        rkey = uri.split("/")[-1]
        handle = (post.get("author") or {}).get("handle", w["handle"])
        out.append({"id": uri, "text": str(rec.get("text", ""))[:200],
                    "when": str(rec.get("createdAt", ""))[:19],
                    "url": f"https://bsky.app/profile/{handle}/post/{rkey}"})
    return out


def _fetch_hackernews(w):
    user = _get_json("https://hacker-news.firebaseio.com/v0/user/"
                     f"{w['handle']}.json")
    out = []
    for iid in (user or {}).get("submitted", [])[:15]:
        out.append({"id": str(iid), "text": "", "when": "",
                    "url": f"https://news.ycombinator.com/item?id={iid}"})
    return out


def _fetch_mastodon(w):
    base = f"https://{w['instance']}/api/v1"
    acc = _get_json(f"{base}/accounts/lookup?acct={w['handle']}")
    if not acc or not acc.get("id"):
        return []
    statuses = _get_json(f"{base}/accounts/{acc['id']}/statuses?limit=20")
    return [{"id": str(s.get("id")), "text": _strip_html(s.get("content", ""))[:200],
             "when": str(s.get("created_at", ""))[:19], "url": s.get("url", "")}
            for s in (statuses or []) if isinstance(s, dict)]


def _fetch_lemmy(w):
    data = _get_json(f"https://{w['instance']}/api/v3/user?username="
                     f"{w['handle']}&limit=20&sort=New")
    out = []
    for p in (data or {}).get("posts", []):
        post = p.get("post") or {}
        out.append({"id": str(post.get("id")), "text": str(post.get("name", ""))[:200],
                    "when": str(post.get("published", ""))[:19],
                    "url": post.get("ap_id", "")})
    return out


def _fetch_telegram(w):
    """Public channel preview page (t.me/s/<channel>) — keyless."""
    html = _get_text(f"https://t.me/s/{w['handle']}")
    out = []
    for m in re.finditer(
            r'data-post="([^"]+)"[\s\S]{0,1200}?'
            r'(?:class="tgme_widget_message_text[^>]*>([\s\S]*?)</div>)?', html):
        post_id = m.group(1)
        text = _strip_html(m.group(2) or "")[:200]
        out.append({"id": post_id, "text": text, "when": "",
                    "url": f"https://t.me/{post_id}"})
    out.reverse()                      # page is oldest-first; newest-first out
    return out


def _resolve_youtube_channel(handle: str) -> str:
    html = _get_text(f"https://www.youtube.com/{handle}")
    m = re.search(r'"channelId":"(UC[\w-]{20,})"', html)
    return m.group(1) if m else ""


def _fetch_youtube(w):
    cid = w.get("channel_id") or _resolve_youtube_channel(w.get("handle", ""))
    if not cid:
        return []
    xml = _get_text(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
    out = []
    for m in re.finditer(r"<entry>([\s\S]*?)</entry>", xml):
        block = m.group(1)
        vid = re.search(r"<yt:videoId>([^<]+)", block)
        title = re.search(r"<title>([^<]*)", block)
        when = re.search(r"<published>([^<]+)", block)
        if vid:
            out.append({"id": vid.group(1), "text": (title.group(1) if title else "")[:200],
                        "when": (when.group(1) if when else "")[:19],
                        "url": f"https://www.youtube.com/watch?v={vid.group(1)}"})
    return out


def _fetch_reddit(w):
    kind = "user" if w.get("kind") == "user" else "r"
    xml = _get_text(f"https://www.reddit.com/{kind}/{w['handle']}/.rss")
    out = []
    for m in re.finditer(r"<entry>([\s\S]*?)</entry>", xml):
        block = m.group(1)
        link = re.search(r'<link href="([^"]+)"', block)
        title = re.search(r"<title>([^<]*)", block)
        when = re.search(r"<updated>([^<]+)", block)
        if link:
            out.append({"id": link.group(1), "text": (title.group(1) if title else "")[:200],
                        "when": (when.group(1) if when else "")[:19],
                        "url": link.group(1)})
    return out


def _fetch_rss(w):
    xml = _get_text(w["url"])
    out = []
    for m in re.finditer(r"<(?:item|entry)>([\s\S]*?)</(?:item|entry)>", xml):
        block = m.group(1)
        link = (re.search(r'<link[^>]*href="([^"]+)"', block)
                or re.search(r"<link>([^<]+)</link>", block))
        title = re.search(r"<title[^>]*>([\s\S]*?)</title>", block)
        guid = re.search(r"<guid[^>]*>([^<]+)", block)
        url = link.group(1).strip() if link else ""
        out.append({"id": (guid.group(1) if guid else url) or _strip_html(
                        title.group(1) if title else "")[:60],
                    "text": _strip_html(title.group(1) if title else "")[:200],
                    "when": "", "url": url})
    return out


_FETCHERS = {"bluesky": _fetch_bluesky, "hackernews": _fetch_hackernews,
             "mastodon": _fetch_mastodon, "lemmy": _fetch_lemmy,
             "telegram": _fetch_telegram, "youtube": _fetch_youtube,
             "reddit": _fetch_reddit, "rss": _fetch_rss}


def fetch_posts(watch: dict) -> list[dict]:
    fn = _FETCHERS.get(watch.get("platform"))
    try:
        return fn(watch) if fn else []
    except Exception:
        return []


# ── the store + diffing ─────────────────────────────────────────────────────
class WatchStore:
    """Persistent watchlist with seen-ids per watch (new-post diffing)."""

    def __init__(self, path: Path | None = None):
        self.path = path or WATCHLIST_FILE
        self.watches: list[dict] = []
        self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.watches = data if isinstance(data, list) else []
        except Exception:
            self.watches = []

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.watches, ensure_ascii=False,
                                            indent=1, default=str),
                                 encoding="utf-8")
        except Exception:
            pass

    def add(self, link: str) -> dict:
        """Returns the watch dict, or {'error': ...} for walled/unknown links."""
        parsed = parse_watch_link(link)
        platform = parsed.get("platform")
        if platform == "walled":
            return {"error": parsed["note"]}
        if platform == "unknown":
            return {"error": "Unrecognized link. Watchable: Bluesky/Mastodon/"
                             "Telegram/YouTube/HN/Lemmy/Reddit profile or any "
                             "RSS feed URL."}
        watch = dict(parsed)
        watch.update({"link": link, "added": datetime.now().isoformat(timespec="seconds"),
                      "seen_ids": [], "label": parsed.get("handle")
                      or parsed.get("channel_id") or link})
        # baseline: current posts are "seen" — alerts fire only for NEW ones
        current = fetch_posts(watch)
        watch["seen_ids"] = [p["id"] for p in current][:200]
        watch["last_checked"] = datetime.now().isoformat(timespec="seconds")
        self.watches.append(watch)
        self.save()
        return watch

    def remove(self, index: int):
        if 0 <= index < len(self.watches):
            self.watches.pop(index)
            self.save()

    def check(self, watch: dict, fetch_fn=None) -> list[dict]:
        """Fetch the watch now; return only the NEW posts (and remember them)."""
        posts = (fetch_fn or fetch_posts)(watch)
        seen = set(watch.get("seen_ids") or [])
        new = [p for p in posts if p["id"] not in seen]
        if new:
            watch["seen_ids"] = ([p["id"] for p in posts][:200]
                                 + list(seen))[:400]
        watch["last_checked"] = datetime.now().isoformat(timespec="seconds")
        self.save()
        return new

    def check_all(self, fetch_fn=None) -> list[dict]:
        """[{watch, posts}] for every watch with news."""
        alerts = []
        for w in self.watches:
            new = self.check(w, fetch_fn=fetch_fn)
            if new:
                alerts.append({"watch": w, "posts": new})
        return alerts
