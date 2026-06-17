"""yt-dlp — YouTube / 1000+ site video & channel metadata. Free, no API key."""
from __future__ import annotations

from core.integrations.base import Integration

_MAX = 5


class YtDlpTool(Integration):
    name = "yt-dlp (video/channel)"
    pip_name = "yt-dlp"
    module_name = "yt_dlp"
    categories = {"username", "person", "keyword", "youtube"}

    def run(self, query: str) -> list[dict]:
        import yt_dlp

        q = query.strip()
        if not q:
            return []
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True,
                "skip_download": True, "default_search": "ytsearch", "socket_timeout": 12}
        results = []
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch{_MAX}:{q}", download=False)
            for e in (info or {}).get("entries", [])[:_MAX]:
                if not e:
                    continue
                title = e.get("title", "video")
                ch = e.get("uploader") or e.get("channel") or ""
                url = e.get("url") or e.get("webpage_url") or ""
                if url and not url.startswith("http"):
                    url = f"https://www.youtube.com/watch?v={url}"
                results.append(self._result(
                    f"YouTube: {title}"[:90],
                    url=url,
                    description=f"Channel: {ch}" + (f" · {e.get('view_count'):,} views" if e.get("view_count") else ""),
                    verification="ytdlp_match", confidence=55,
                    extra={"channel": ch, "duration": e.get("duration")},
                ))
        except Exception:
            return []
        if not results:
            results.append(self._result(f"No YouTube results for '{q}'", status="not_found", confidence=0))
        return results
