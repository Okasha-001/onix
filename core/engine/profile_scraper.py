"""
ONIX — Deep Profile Scraper
Scrape real profile data from platforms with public APIs:
  GitHub, Reddit, YouTube, Steam, Chess.com, Lichess, GitLab, Gravatar, Keybase
"""
import time
import random
import httpx
from core.config.settings import USER_AGENTS


class ProfileScraper:
    """Deep profile data extraction from public APIs."""

    def scrape(self, username: str, api_keys: dict = None, callback=None) -> list[dict]:
        username = username.strip()
        api_keys = api_keys or {}
        results = []
        platforms = [
            ("GitHub", self._github),
            ("GitLab", self._gitlab),
            ("Reddit", self._reddit),
            ("YouTube", lambda u: self._youtube(u, api_keys.get("youtube"))),
            ("Steam", self._steam),
            ("Chess.com", self._chess_com),
            ("Lichess", self._lichess),
            ("Keybase", self._keybase),
            ("Gravatar", self._gravatar),
            ("Hacker News", self._hackernews),
            ("Dev.to", self._devto),
            ("PyPI", self._pypi),
            ("npm", self._npm),
            ("Crates.io", self._crates_io),
            ("Docker Hub", self._dockerhub),
        ]
        for i, (name, func) in enumerate(platforms):
            if callback:
                callback(None, i + 1, len(platforms))
            try:
                result = func(username)
                if result:
                    results.append(result)
            except Exception as e:
                results.append({
                    "source": f"{name} Profile", "url": "", "status": "error",
                    "title": f"Error scraping {name}", "error": str(e),
                    "response_time": "error",
                })
            time.sleep(0.05)  # Be polite
        return results

    def _github(self, username: str) -> dict:
        try:
            url = f"https://api.github.com/users/{username}"
            headers = {"User-Agent": "ONIX-OSINT", "Accept": "application/vnd.github.v3+json"}
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=headers)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json()
                desc_parts = []
                if d.get("name"):
                    desc_parts.append(f"👤 {d['name']}")
                if d.get("bio"):
                    desc_parts.append(f"📝 {d['bio'][:100]}")
                if d.get("location"):
                    desc_parts.append(f"📍 {d['location']}")
                if d.get("company"):
                    desc_parts.append(f"🏢 {d['company']}")
                desc_parts.append(f"📦 {d.get('public_repos', 0)} repos | 👥 {d.get('followers', 0)} followers / {d.get('following', 0)} following")
                if d.get("blog"):
                    desc_parts.append(f"🌐 {d['blog']}")
                return {
                    "source": "GitHub Profile", "url": d.get("html_url", ""),
                    "status": "found", "title": f"GitHub: {d.get('login', username)}",
                    "description": " | ".join(desc_parts), "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": d.get("name"), "bio": d.get("bio"),
                        "avatar_url": d.get("avatar_url"), "location": d.get("location"),
                        "company": d.get("company"), "blog": d.get("blog"),
                        "followers": d.get("followers", 0), "following": d.get("following", 0),
                        "public_repos": d.get("public_repos", 0),
                        "joined_date": d.get("created_at", "")[:10],
                        "twitter": d.get("twitter_username"),
                    },
                }
            elif resp.status_code == 404:
                return {"source": "GitHub Profile", "url": f"https://github.com/{username}",
                        "status": "not_found", "title": f"GitHub: {username} not found",
                        "response_time": f"{elapsed}s"}
        except Exception as e:
            return {"source": "GitHub Profile", "url": "", "status": "error",
                    "title": f"GitHub error", "error": str(e), "response_time": "error"}

    def _gitlab(self, username: str) -> dict:
        try:
            url = f"https://gitlab.com/api/v4/users?username={username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                users = resp.json()
                if users:
                    d = users[0]
                    return {
                        "source": "GitLab Profile", "url": d.get("web_url", ""),
                        "status": "found", "title": f"GitLab: {d.get('username', username)}",
                        "description": f"👤 {d.get('name', '')} | State: {d.get('state', '')}",
                        "response_time": f"{elapsed}s",
                        "extra": {
                            "display_name": d.get("name"), "avatar_url": d.get("avatar_url"),
                            "joined_date": d.get("created_at", "")[:10] if d.get("created_at") else "",
                        },
                    }
                return {"source": "GitLab Profile", "url": f"https://gitlab.com/{username}",
                        "status": "not_found", "title": f"GitLab: {username} not found",
                        "response_time": f"{elapsed}s"}
        except Exception:
            return None

    def _reddit(self, username: str) -> dict:
        try:
            url = f"https://www.reddit.com/user/{username}/about.json"
            headers = {"User-Agent": "ONIX-OSINT/1.0"}
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=headers)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json().get("data", {})
                created = d.get("created_utc", 0)
                import datetime
                joined = datetime.datetime.fromtimestamp(created).strftime("%Y-%m-%d") if created else "N/A"
                karma = d.get("total_karma", d.get("link_karma", 0) + d.get("comment_karma", 0))
                desc_parts = [
                    f"🏆 Karma: {karma:,}",
                    f"🔗 Link karma: {d.get('link_karma', 0):,}",
                    f"💬 Comment karma: {d.get('comment_karma', 0):,}",
                    f"📅 Joined: {joined}",
                ]
                if d.get("subreddit", {}).get("public_description"):
                    desc_parts.append(f"📝 {d['subreddit']['public_description'][:80]}")
                return {
                    "source": "Reddit Profile", "url": f"https://www.reddit.com/user/{username}",
                    "status": "found", "title": f"Reddit: u/{d.get('name', username)}",
                    "description": " | ".join(desc_parts), "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": d.get("subreddit", {}).get("title", ""),
                        "avatar_url": d.get("icon_img", "").split("?")[0],
                        "followers": d.get("subreddit", {}).get("subscribers", 0),
                        "total_karma": karma, "joined_date": joined,
                        "is_gold": d.get("is_gold", False),
                        "verified": d.get("verified", False),
                    },
                }
            elif resp.status_code == 404:
                return {"source": "Reddit Profile", "url": f"https://www.reddit.com/user/{username}",
                        "status": "not_found", "title": f"Reddit: u/{username} not found",
                        "response_time": f"{elapsed}s"}
        except Exception:
            return None

    def _youtube(self, username: str, api_key: str = None) -> dict:
        return {
            "source": "YouTube Profile", "url": f"https://www.youtube.com/@{username}",
            "status": "found", "title": f"YouTube: @{username}",
            "description": "YouTube channel link — visit to check if channel exists",
            "response_time": "N/A",
        }

    def _steam(self, username: str) -> dict:
        try:
            url = f"https://steamcommunity.com/id/{username}/?xml=1"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200 and "<steamID>" in resp.text:
                # Parse basic XML
                import re
                name_match = re.search(r'<steamID><!\[CDATA\[(.*?)\]\]></steamID>', resp.text)
                name = name_match.group(1) if name_match else username
                summary_match = re.search(r'<summary><!\[CDATA\[(.*?)\]\]></summary>', resp.text, re.DOTALL)
                summary = summary_match.group(1)[:100] if summary_match else ""
                avatar_match = re.search(r'<avatarFull><!\[CDATA\[(.*?)\]\]></avatarFull>', resp.text)
                avatar = avatar_match.group(1) if avatar_match else ""
                online_match = re.search(r'<onlineState>(.*?)</onlineState>', resp.text)
                online = online_match.group(1) if online_match else "N/A"
                member_match = re.search(r'<memberSince>(.*?)</memberSince>', resp.text)
                member_since = member_match.group(1) if member_match else "N/A"
                return {
                    "source": "Steam Profile", "url": f"https://steamcommunity.com/id/{username}",
                    "status": "found", "title": f"Steam: {name}",
                    "description": f"Status: {online} | Member since: {member_since} | {summary}",
                    "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": name, "avatar_url": avatar,
                        "joined_date": member_since, "online_state": online,
                    },
                }
            return {"source": "Steam Profile", "url": f"https://steamcommunity.com/id/{username}",
                    "status": "not_found", "title": f"Steam: {username} not found",
                    "response_time": f"{elapsed}s"}
        except Exception:
            return None

    def _chess_com(self, username: str) -> dict:
        try:
            url = f"https://api.chess.com/pub/player/{username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json()
                import datetime
                joined = datetime.datetime.fromtimestamp(d.get("joined", 0)).strftime("%Y-%m-%d")
                last_online = datetime.datetime.fromtimestamp(d.get("last_online", 0)).strftime("%Y-%m-%d")
                return {
                    "source": "Chess.com Profile", "url": d.get("url", ""),
                    "status": "found", "title": f"Chess.com: {d.get('username', username)}",
                    "description": f"👤 {d.get('name', 'N/A')} | 📍 {d.get('country', 'N/A').split('/')[-1]} | Joined: {joined} | Last online: {last_online} | Status: {d.get('status', '')}",
                    "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": d.get("name"), "avatar_url": d.get("avatar"),
                        "country": d.get("country", "").split("/")[-1],
                        "joined_date": joined, "followers": d.get("followers", 0),
                    },
                }
        except Exception:
            return None

    def _lichess(self, username: str) -> dict:
        try:
            url = f"https://lichess.org/api/user/{username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url, headers={"Accept": "application/json"})
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json()
                import datetime
                created = datetime.datetime.fromtimestamp(d.get("createdAt", 0) / 1000).strftime("%Y-%m-%d") if d.get("createdAt") else "N/A"
                perfs = d.get("perfs", {})
                ratings = ", ".join(f"{k}: {v.get('rating', '?')}" for k, v in list(perfs.items())[:3])
                return {
                    "source": "Lichess Profile", "url": f"https://lichess.org/@/{username}",
                    "status": "found", "title": f"Lichess: {d.get('username', username)}",
                    "description": f"Games: {d.get('count', {}).get('all', 0)} | Joined: {created} | Ratings: {ratings}",
                    "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": d.get("username"), "joined_date": created,
                        "bio": d.get("profile", {}).get("bio", ""),
                        "location": d.get("profile", {}).get("location", ""),
                    },
                }
        except Exception:
            return None

    def _keybase(self, username: str) -> dict:
        try:
            url = f"https://keybase.io/_/api/1.0/user/lookup.json?usernames={username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                them = data.get("them", [])
                if them and them[0]:
                    u = them[0]
                    proofs = u.get("proofs_summary", {}).get("all", [])
                    proof_list = [f"{p.get('proof_type', '')}: {p.get('nametag', '')}" for p in proofs[:5]]
                    return {
                        "source": "Keybase Profile", "url": f"https://keybase.io/{username}",
                        "status": "found", "title": f"Keybase: {username}",
                        "description": f"Proofs ({len(proofs)}): {', '.join(proof_list) if proof_list else 'None'}",
                        "response_time": f"{elapsed}s",
                        "extra": {"proofs": proof_list, "verified_accounts": len(proofs)},
                    }
        except Exception:
            return None

    def _gravatar(self, username: str) -> dict:
        return None  # Handled by email enricher

    def _hackernews(self, username: str) -> dict:
        try:
            url = f"https://hacker-news.firebaseio.com/v0/user/{username}.json"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200 and resp.json():
                d = resp.json()
                import datetime
                created = datetime.datetime.fromtimestamp(d.get("created", 0)).strftime("%Y-%m-%d")
                return {
                    "source": "Hacker News Profile", "url": f"https://news.ycombinator.com/user?id={username}",
                    "status": "found", "title": f"HN: {username}",
                    "description": f"Karma: {d.get('karma', 0):,} | Joined: {created}",
                    "response_time": f"{elapsed}s",
                    "extra": {"karma": d.get("karma", 0), "joined_date": created},
                }
        except Exception:
            return None

    def _devto(self, username: str) -> dict:
        try:
            url = f"https://dev.to/api/users/by_username?url={username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json()
                return {
                    "source": "Dev.to Profile", "url": f"https://dev.to/{username}",
                    "status": "found", "title": f"Dev.to: {d.get('name', username)}",
                    "description": f"📝 {d.get('summary', '')[:80]} | 📍 {d.get('location', 'N/A')} | Joined: {d.get('joined_at', '')[:10]}",
                    "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": d.get("name"), "bio": d.get("summary"),
                        "avatar_url": d.get("profile_image"), "location": d.get("location"),
                        "joined_date": d.get("joined_at", "")[:10],
                        "twitter": d.get("twitter_username"), "github": d.get("github_username"),
                    },
                }
        except Exception:
            return None

    def _pypi(self, username: str) -> dict:
        try:
            url = f"https://pypi.org/user/{username}/"
            start = time.time()
            with httpx.Client(timeout=8, follow_redirects=True) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                return {
                    "source": "PyPI Profile", "url": url,
                    "status": "found", "title": f"PyPI: {username}",
                    "description": "Python Package Index — user publishes Python packages",
                    "response_time": f"{elapsed}s",
                }
        except Exception:
            return None

    def _npm(self, username: str) -> dict:
        try:
            url = f"https://registry.npmjs.org/-/user/org.couchdb.user:{username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json()
                return {
                    "source": "npm Profile", "url": f"https://www.npmjs.com/~{username}",
                    "status": "found", "title": f"npm: {d.get('name', username)}",
                    "description": f"Email: {d.get('email', 'N/A')}",
                    "response_time": f"{elapsed}s",
                    "extra": {"email": d.get("email")},
                }
        except Exception:
            return None

    def _crates_io(self, username: str) -> dict:
        try:
            url = f"https://crates.io/api/v1/users/{username}"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json().get("user", {})
                return {
                    "source": "Crates.io Profile", "url": f"https://crates.io/users/{username}",
                    "status": "found", "title": f"Crates.io: {d.get('name', username)}",
                    "description": f"Rust packages — avatar: {d.get('avatar', '')}",
                    "response_time": f"{elapsed}s",
                }
        except Exception:
            return None

    def _dockerhub(self, username: str) -> dict:
        try:
            url = f"https://hub.docker.com/v2/users/{username}/"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                d = resp.json()
                return {
                    "source": "Docker Hub Profile", "url": f"https://hub.docker.com/u/{username}",
                    "status": "found", "title": f"Docker Hub: {username}",
                    "description": f"Joined: {d.get('date_joined', '')[:10]} | Type: {d.get('type', '')}",
                    "response_time": f"{elapsed}s",
                    "extra": {
                        "avatar_url": d.get("gravatar_url"),
                        "joined_date": d.get("date_joined", "")[:10],
                    },
                }
        except Exception:
            return None
