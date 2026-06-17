"""GitHub public user collector (official API, no key for basic profile)."""
from __future__ import annotations

import re

from core.collectors.base_collector import BaseCollector


class GitHubCollector(BaseCollector):
    platform = "GitHub"

    def collect(self, target: str) -> dict:
        user = self.normalize_handle(target)
        api_url = f"https://api.github.com/users/{user}"
        profile_url = f"https://github.com/{user}"

        pm = self._client()
        try:
            with pm.get_client(timeout=self.timeout) as client:
                resp = client.get(
                    api_url,
                    headers={**pm.get_headers(), "Accept": "application/vnd.github+json"},
                )
                if resp.status_code != 200:
                    return {
                        "status": "error",
                        "error": f"HTTP {resp.status_code}",
                        "profile_url": profile_url,
                    }
                data = resp.json()
        except Exception as exc:
            return {"status": "error", "error": str(exc), "profile_url": profile_url}

        repos = []
        try:
            with pm.get_client(timeout=self.timeout) as client:
                r2 = client.get(
                    f"{api_url}/repos",
                    headers={**pm.get_headers(), "Accept": "application/vnd.github+json"},
                    params={"per_page": 10, "sort": "updated"},
                )
                if r2.status_code == 200:
                    for repo in r2.json()[:10]:
                        repos.append({
                            "type": "repository",
                            "title": repo.get("name", ""),
                            "url": repo.get("html_url", ""),
                            "description": repo.get("description", "") or "",
                        })
        except Exception:
            pass

        return {
            "status": "ok",
            "profile_url": profile_url,
            "profile": {
                "login": data.get("login"),
                "name": data.get("name"),
                "bio": data.get("bio"),
                "location": data.get("location"),
                "public_repos": data.get("public_repos"),
                "followers": data.get("followers"),
                "created_at": data.get("created_at"),
                "blog": data.get("blog"),
            },
            "media_items": repos,
            "summary": f"GitHub {user}: {data.get('name') or user} — {data.get('public_repos', 0)} repos",
        }
