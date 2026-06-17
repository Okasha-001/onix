"""Social-media behaviour analyzers operating on collected posts/comments.

These take structured input (lists of posts/comments) and derive behaviour —
the kind of per-model output the user wants chained inside a profile pipeline.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone

from core.ai.analyzers import BaseAnalyzer

_MENTION_RE = re.compile(r"@\w+")


def _as_posts(payload) -> list[dict]:
    """Normalize payload to a list of post dicts."""
    if isinstance(payload, dict):
        for k in ("posts", "items", "comments", "data"):
            if isinstance(payload.get(k), list):
                return [p if isinstance(p, dict) else {"text": str(p)} for p in payload[k]]
        return [payload]
    if isinstance(payload, list):
        return [p if isinstance(p, dict) else {"text": str(p)} for p in payload]
    return [{"text": str(payload or "")}]


def _parse_ts(value):
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


class PostingCadenceAnalyzer(BaseAnalyzer):
    id = "posting_cadence"
    task = "activity"
    name_en = "Posting Cadence Analyzer"
    name_ar = "محلل إيقاع النشر"

    def analyze(self, payload) -> dict:
        posts = _as_posts(payload)
        times = [
            _parse_ts(p.get("timestamp") or p.get("created_at") or p.get("time") or p.get("date"))
            for p in posts
        ]
        times = [t for t in times if t]
        if not times:
            return self._result("No timestamps to analyze", "Provide posts with timestamps.",
                                {"count": len(posts)}, status="unknown")
        hours = Counter(t.hour for t in times)
        weekdays = Counter(t.strftime("%A") for t in times)
        peak_hour = hours.most_common(1)[0][0]
        peak_day = weekdays.most_common(1)[0][0]
        span_days = max(1, (max(times) - min(times)).days)
        per_day = round(len(times) / span_days, 2)
        return self._result(
            f"Most active at {peak_hour:02d}:00 on {peak_day}",
            f"{len(times)} timestamped posts over ~{span_days}d ({per_day}/day)",
            {"peak_hour": peak_hour, "peak_weekday": peak_day, "posts_per_day": per_day,
             "by_hour": dict(hours), "by_weekday": dict(weekdays)},
        )


class EngagementAnalyzer(BaseAnalyzer):
    id = "engagement"
    task = "activity"
    name_en = "Engagement Analyzer"
    name_ar = "محلل التفاعل"

    def analyze(self, payload) -> dict:
        posts = _as_posts(payload)

        def num(p, *keys):
            for k in keys:
                v = p.get(k)
                if isinstance(v, (int, float)):
                    return v
                if isinstance(v, str) and v.isdigit():
                    return int(v)
            return 0

        likes = [num(p, "likes", "like_count", "reactions") for p in posts]
        comments = [num(p, "comments", "comment_count", "replies") for p in posts]
        if not any(likes) and not any(comments):
            return self._result("No engagement metrics found",
                                "Provide posts with likes/comments counts.",
                                {"count": len(posts)}, status="unknown")
        avg_likes = round(sum(likes) / max(1, len(likes)), 1)
        avg_comments = round(sum(comments) / max(1, len(comments)), 1)
        top_idx = max(range(len(posts)), key=lambda i: likes[i] + comments[i]) if posts else -1
        return self._result(
            f"Avg {avg_likes} likes / {avg_comments} comments per post",
            f"Peak post: {likes[top_idx]} likes, {comments[top_idx]} comments" if top_idx >= 0 else "",
            {"avg_likes": avg_likes, "avg_comments": avg_comments,
             "max_likes": max(likes or [0]), "max_comments": max(comments or [0]),
             "top_post_index": top_idx},
        )


class CommentSentimentAnalyzer(BaseAnalyzer):
    id = "comment_sentiment"
    task = "sentiment"
    name_en = "Comment Sentiment Aggregator"
    name_ar = "تجميع مشاعر التعليقات"
    requires = ("vaderSentiment",)

    def analyze(self, payload) -> dict:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

        sid = SentimentIntensityAnalyzer()
        posts = _as_posts(payload)
        texts = [str(p.get("text") or p.get("content") or p.get("comment") or "") for p in posts]
        texts = [t for t in texts if t.strip()]
        if not texts:
            return self._result("No comment text", "Provide comment texts.", status="unknown")
        pos = neg = neu = 0
        for t in texts:
            c = sid.polarity_scores(t)["compound"]
            if c >= 0.05:
                pos += 1
            elif c <= -0.05:
                neg += 1
            else:
                neu += 1
        verdict = "positive" if pos >= neg and pos >= neu else ("negative" if neg >= pos else "neutral")
        return self._result(
            f"Overall sentiment: {verdict}",
            f"{pos} positive / {neu} neutral / {neg} negative ({len(texts)} comments)",
            {"positive": pos, "neutral": neu, "negative": neg, "verdict": verdict},
        )


class RelationshipCooccurrenceAnalyzer(BaseAnalyzer):
    id = "relationship_cooccurrence"
    task = "relationships"
    name_en = "Relationship Co-occurrence"
    name_ar = "تحليل علاقات التكرار المشترك"

    def analyze(self, payload) -> dict:
        posts = _as_posts(payload)
        mention_counts: Counter = Counter()
        pair_counts: Counter = Counter()
        for p in posts:
            text = str(p.get("text") or p.get("content") or "")
            mentions = sorted(set(p.get("mentions") or _MENTION_RE.findall(text)))
            for m in mentions:
                mention_counts[m] += 1
            for i in range(len(mentions)):
                for j in range(i + 1, len(mentions)):
                    pair_counts[(mentions[i], mentions[j])] += 1
        if not mention_counts:
            return self._result("No relationships found",
                                "No @mentions/co-occurrences in the provided items.",
                                {"count": len(posts)}, status="unknown")
        top_people = mention_counts.most_common(10)
        top_pairs = [{"pair": list(k), "count": v} for k, v in pair_counts.most_common(10)]
        return self._result(
            f"Top contact: {top_people[0][0]} ({top_people[0][1]}x)",
            f"{len(mention_counts)} distinct contacts, {len(pair_counts)} co-occurring pairs",
            {"top_contacts": top_people, "top_pairs": top_pairs},
        )


ANALYZERS = [
    PostingCadenceAnalyzer,
    EngagementAnalyzer,
    CommentSentimentAnalyzer,
    RelationshipCooccurrenceAnalyzer,
]
