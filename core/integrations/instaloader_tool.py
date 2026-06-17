"""Instaloader — public Instagram profile intelligence. Free, no API key."""
from __future__ import annotations

from core.integrations.base import Integration


class InstaloaderTool(Integration):
    name = "Instaloader (Instagram)"
    pip_name = "instaloader"
    module_name = "instaloader"
    categories = {"username", "person", "instagram"}

    def run(self, query: str) -> list[dict]:
        import instaloader

        handle = query.strip().lstrip("@")
        if not handle or " " in handle:
            return []  # not a valid IG handle
        L = instaloader.Instaloader(quiet=True, download_pictures=False,
                                    download_videos=False, save_metadata=False)
        try:
            p = instaloader.Profile.from_username(L.context, handle)
        except Exception:
            return [self._result(f"No public Instagram profile '@{handle}'",
                                 status="not_found", confidence=0)]

        desc = (f"{p.full_name or ''} · {p.followers:,} followers · {p.followees:,} following · "
                f"{p.mediacount:,} posts · {'Private' if p.is_private else 'Public'}"
                f"{' · Verified' if getattr(p, 'is_verified', False) else ''}")
        if p.external_url:
            desc += f" · link: {p.external_url}"
        return [self._result(
            f"Instagram @{handle}",
            url=f"https://www.instagram.com/{handle}/",
            description=desc,
            verification="instaloader_verified", confidence=88,
            extra={"full_name": p.full_name, "followers": p.followers,
                   "following": p.followees, "posts": p.mediacount,
                   "private": p.is_private, "bio": p.biography,
                   "external_url": p.external_url, "userid": p.userid},
        )]
