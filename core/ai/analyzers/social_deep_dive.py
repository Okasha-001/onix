"""Social deep-dive analyzers backed by real public collectors."""
from __future__ import annotations

from core.ai.analyzers import BaseAnalyzer
from core.collectors.social_deep_dive import (
    collect_facebook_comments,
    collect_facebook_reactions,
    collect_instagram_posts,
    collect_tiktok_videos,
    collect_twitter_x_posts,
)


def _target(payload) -> str:
    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, dict):
        return str(
            payload.get("url")
            or payload.get("post_url")
            or payload.get("username")
            or payload.get("handle")
            or payload.get("query")
            or payload.get("target")
            or ""
        ).strip()
    return ""


def _html(payload) -> str | None:
    return payload.get("html") if isinstance(payload, dict) and "html" in payload else None


class FacebookLikesCollector(BaseAnalyzer):
    id = "facebook_likes_collector"
    task = "social_collection"
    name_en = "Facebook Public Likes Collector"
    name_ar = "Facebook Public Likes Collector"
    category = "social"

    def analyze(self, payload) -> dict:
        url = _target(payload)
        if not url:
            return self._result("No Facebook post URL", "Provide a public Facebook post URL.",
                                status="unknown")
        data = collect_facebook_reactions(url, html=_html(payload))
        likes = data.get("likes") or []
        status = _model_status(data)
        return self._result(
            f"{len(likes)} visible public reaction(s) parsed",
            "; ".join(data.get("notes") or []) or "Parsed from public HTML only.",
            data,
            status=status,
        )


class FacebookCommentsCollector(BaseAnalyzer):
    id = "facebook_comments_collector"
    task = "social_collection"
    name_en = "Facebook Public Comments Collector"
    name_ar = "Facebook Public Comments Collector"
    category = "social"

    def analyze(self, payload) -> dict:
        url = _target(payload)
        if not url:
            return self._result("No Facebook post URL", "Provide a public Facebook post URL.",
                                status="unknown")
        data = collect_facebook_comments(url, html=_html(payload))
        comments = data.get("comments") or []
        top = ", ".join(name for name, _count in data.get("top_commenters", [])[:5])
        return self._result(
            f"{len(comments)} visible public comment(s) parsed",
            (f"Top commenters: {top}" if top else "; ".join(data.get("notes") or [])),
            data,
            status=_model_status(data),
        )


class InstagramPostsAnalyzer(BaseAnalyzer):
    id = "instagram_posts_analyzer"
    task = "social_collection"
    name_en = "Instagram Public Posts Analyzer"
    name_ar = "Instagram Public Posts Analyzer"
    category = "social"

    def analyze(self, payload) -> dict:
        handle = _target(payload)
        posts = payload.get("posts") if isinstance(payload, dict) else None
        data = collect_instagram_posts(handle, posts=posts)
        tags = ", ".join(tag for tag, _count in data.get("hashtags", [])[:6])
        eng = data.get("engagement") or {}
        return self._result(
            f"{data.get('post_count', 0)} Instagram post(s) analyzed",
            f"Avg likes {eng.get('avg_likes', 0)}; hashtags: {tags or 'none'}",
            data,
            status=_model_status(data),
        )


class TikTokVideosCollector(BaseAnalyzer):
    id = "tiktok_videos_collector"
    task = "social_collection"
    name_en = "TikTok Public Videos Collector"
    name_ar = "TikTok Public Videos Collector"
    category = "social"

    def analyze(self, payload) -> dict:
        target = _target(payload)
        videos = payload.get("videos") if isinstance(payload, dict) else None
        data = collect_tiktok_videos(target, videos=videos)
        terms = ", ".join(term for term, _count in data.get("top_terms", [])[:6])
        return self._result(
            f"{data.get('video_count', 0)} TikTok video metadata row(s)",
            f"Top terms: {terms or 'none'}",
            data,
            status=_model_status(data),
        )


class TwitterXDeepCollector(BaseAnalyzer):
    id = "twitter_x_deep_collector"
    task = "social_collection"
    name_en = "X/Twitter Public Posts Collector"
    name_ar = "X/Twitter Public Posts Collector"
    category = "social"

    def analyze(self, payload) -> dict:
        query = _target(payload)
        posts = payload.get("posts") if isinstance(payload, dict) else None
        data = collect_twitter_x_posts(query, posts=posts)
        tags = ", ".join(tag for tag, _count in data.get("hashtags", [])[:6])
        return self._result(
            f"{data.get('post_count', 0)} X/Twitter public post(s) analyzed",
            f"Engagement total {data.get('engagement_total', 0)}; hashtags: {tags or 'none'}",
            data,
            status=_model_status(data),
        )


def _model_status(data: dict) -> str:
    status = str((data or {}).get("status") or "unknown")
    if status == "rate_limited":
        return "unknown"
    if status in {"found", "not_found", "error", "unknown"}:
        return status
    return "found" if status == "ok" else "unknown"


ANALYZERS = [
    FacebookLikesCollector,
    FacebookCommentsCollector,
    InstagramPostsAnalyzer,
    TikTokVideosCollector,
    TwitterXDeepCollector,
]
