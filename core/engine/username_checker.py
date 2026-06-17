"""
ONIX — Username Checker (ACCURATE DETECTION)
Checks username existence using content-based verification.
Uses page content analysis to eliminate false positives — 
status_code alone is unreliable because most sites return 200
even for non-existent profiles.
"""
import time
import random
import asyncio
import httpx
from core.security.proxy_manager import ProxyManager

# ═══════════════════════════════════════════════════
# RELIABLE PLATFORMS — Content-verified detection
# Only platforms where we can ACTUALLY verify the user exists
# ═══════════════════════════════════════════════════
VERIFIED_PLATFORMS = [
    # ── Social Media ──
    {"name": "GitHub", "url": "https://api.github.com/users/{}", "method": "api_json", "exists_key": "login"},
    {
        "name": "Instagram",
        "url": "https://www.instagram.com/{}/",
        "method": "content",
        "not_found_text": "Sorry, this page isn't available",
        "also_check": ["Page Not Found"],
        "requires_positive_evidence": True,
        "must_have_template_any": [
            '"username":"{username}"',
            '"alternateName":"@{username}"',
            'instagram.com/{username}/',
        ],
    },
    {"name": "Reddit", "url": "https://www.reddit.com/user/{}/about.json", "method": "api_json", "exists_key": "data"},
    {
        "name": "Twitter/X",
        "url": "https://x.com/{}",
        "method": "content",
        "not_found_text": "This account doesn't exist",
        "also_check": ["Something went wrong", "Hmm...this page"],
        "requires_positive_evidence": True,
        "must_have_template_any": [
            '"screen_name":"{username}"',
            '"userName":"{username}"',
            'x.com/{username}',
        ],
    },
    {
        "name": "TikTok",
        "url": "https://www.tiktok.com/@{}",
        "method": "content",
        "not_found_text": "Couldn't find this account",
        "also_check": [
            "couldn't find this account",
            "couldn\u2019t find this account",
            "user doesn't exist",
            "profile not found",
        ],
        "requires_positive_evidence": True,
        "must_have_template_any": [
            '"uniqueId":"{username}"',
            '"uniqueID":"{username}"',
            '"canonical":"https://www.tiktok.com/@{username}"',
            'www.tiktok.com/@{username}',
        ],
    },
    {"name": "Pinterest", "url": "https://www.pinterest.com/{}/", "method": "content_must_have", "must_have": "pinterestapp:about", "not_found_text": "Sorry! We couldn't find that page"},
    {"name": "YouTube", "url": "https://www.youtube.com/@{}", "method": "content", "not_found_text": "404 Not Found", "also_check": ["This page isn't available"]},
    {"name": "Twitch", "url": "https://www.twitch.tv/{}", "method": "content", "not_found_text": "Sorry. Unless you've got a time machine", "also_check": ["This channel is unavailable"]},
    {"name": "LinkedIn", "url": "https://www.linkedin.com/in/{}/", "method": "content", "not_found_text": "Page not found", "also_check": ["This page doesn't exist"]},
    {"name": "Facebook", "url": "https://www.facebook.com/{}", "method": "content", "not_found_text": "This page isn't available", "also_check": ["This content isn't available"]},
    {"name": "Telegram", "url": "https://t.me/{}", "method": "content", "not_found_text": "If you have <strong>Telegram</strong>, you can contact"},
    {"name": "VK", "url": "https://vk.com/{}", "method": "content", "not_found_text": "Page not found", "also_check": ["This page has been deleted"]},
    {"name": "Mastodon", "url": "https://mastodon.social/@{}", "method": "status_code_strict", "valid": 200, "not_found_codes": [404, 410]},

    # ── Developer ──
    {"name": "GitLab", "url": "https://gitlab.com/api/v4/users?username={}", "method": "api_json_list", "min_length": 1},
    {"name": "Bitbucket", "url": "https://api.bitbucket.org/2.0/users/{}", "method": "api_json", "exists_key": "username"},
    {"name": "npm", "url": "https://www.npmjs.com/~{}", "method": "content", "not_found_text": "404", "also_check": ["nothing here"]},
    {"name": "PyPI", "url": "https://pypi.org/user/{}/", "method": "status_code_strict", "valid": 200, "not_found_codes": [404]},
    {"name": "Dev.to", "url": "https://dev.to/api/users/by_username?url={}", "method": "api_json", "exists_key": "id"},
    {"name": "HackerRank", "url": "https://www.hackerrank.com/rest/contests/master/hackers/{}/profile", "method": "api_json", "exists_key": "model"},
    {"name": "Kaggle", "url": "https://www.kaggle.com/api/i/users.UserService/GetPublicUser", "method": "post_api", "post_body_key": "userName", "exists_key": "userName"},
    {"name": "LeetCode", "url": "https://leetcode.com/{}", "method": "content", "not_found_text": "Page Not Found", "also_check": ["That page doesn't exist"]},
    {"name": "Codewars", "url": "https://www.codewars.com/api/v1/users/{}", "method": "api_json", "exists_key": "username"},
    {"name": "StackOverflow", "url": "https://api.stackexchange.com/2.3/users?inname={}&site=stackoverflow", "method": "api_json_nested", "exists_key": "items", "min_items": 1},
    {"name": "Docker Hub", "url": "https://hub.docker.com/v2/users/{}/", "method": "api_json", "exists_key": "id"},
    {"name": "Replit", "url": "https://replit.com/@{}", "method": "content", "not_found_text": "404", "also_check": ["not found"]},

    # ── Media / Creative ──
    {"name": "Dribbble", "url": "https://dribbble.com/{}", "method": "content", "not_found_text": "Page Not Found", "also_check": ["Whoops"]},
    {"name": "Behance", "url": "https://www.behance.net/{}", "method": "content", "not_found_text": "Page not found"},
    {"name": "DeviantArt", "url": "https://www.deviantart.com/{}", "method": "content", "not_found_text": "does not exist", "also_check": ["The page you were looking for"]},
    {"name": "ArtStation", "url": "https://www.artstation.com/users/{}.json", "method": "api_json", "exists_key": "username"},
    {"name": "SoundCloud", "url": "https://soundcloud.com/{}", "method": "content", "not_found_text": "We can't find that user"},
    {"name": "Vimeo", "url": "https://vimeo.com/{}", "method": "content", "not_found_text": "Sorry, we couldn't find that page"},
    {"name": "Flickr", "url": "https://www.flickr.com/people/{}/", "method": "content", "not_found_text": "not found"},
    {"name": "Unsplash", "url": "https://unsplash.com/@{}", "method": "content", "not_found_text": "Page not found"},
    {"name": "VSCO", "url": "https://vsco.co/{}/gallery", "method": "content", "not_found_text": "does not exist"},
    {"name": "Imgur", "url": "https://api.imgur.com/account/v1/accounts/{}?client_id=546c25a59c58ad7", "method": "api_json", "exists_key": "id"},
    {"name": "500px", "url": "https://500px.com/p/{}", "method": "content", "not_found_text": "Oops! This page doesn't exist"},
    {"name": "Mixcloud", "url": "https://api.mixcloud.com/{}/", "method": "api_json", "exists_key": "username"},
    {"name": "Last.fm", "url": "https://www.last.fm/user/{}", "method": "content", "not_found_text": "not been found"},
    {"name": "Bandcamp", "url": "https://bandcamp.com/{}", "method": "content_must_have", "must_have": "band-name-tag", "not_found_text": "Sorry"},
    {"name": "Steam", "url": "https://steamcommunity.com/id/{}", "method": "content", "not_found_text": "The specified profile could not be found"},

    # ── Forums / Community ──
    {"name": "Chess.com", "url": "https://api.chess.com/pub/player/{}", "method": "api_json", "exists_key": "player_id"},
    {"name": "Lichess", "url": "https://lichess.org/api/user/{}", "method": "api_json", "exists_key": "id"},
    {"name": "Roblox", "url": "https://www.roblox.com/user.aspx?username={}", "method": "content", "not_found_text": "Page cannot be found"},
    {"name": "Minecraft (NameMC)", "url": "https://namemc.com/profile/{}", "method": "content", "not_found_text": "Profile Not Found"},
    {"name": "Gravatar", "url": "https://en.gravatar.com/{}.json", "method": "api_json", "exists_key": "entry"},
    {"name": "Keybase", "url": "https://keybase.io/_/api/1.0/user/lookup.json?usernames={}", "method": "api_json_nested", "exists_key": "them", "min_items": 1},
    {"name": "Patreon", "url": "https://www.patreon.com/{}", "method": "content", "not_found_text": "not found"},
    {"name": "BuyMeACoffee", "url": "https://www.buymeacoffee.com/{}", "method": "content", "not_found_text": "Page not found"},
    {"name": "Ko-fi", "url": "https://ko-fi.com/{}", "method": "content", "not_found_text": "not available"},
    {"name": "HackerNews", "url": "https://hacker-news.firebaseio.com/v0/user/{}.json", "method": "api_json", "exists_key": "id"},
    {"name": "ProductHunt", "url": "https://www.producthunt.com/@{}", "method": "content", "not_found_text": "Page not found"},
    {"name": "Quora", "url": "https://www.quora.com/profile/{}", "method": "content", "not_found_text": "Page Not Found"},
    {"name": "Medium", "url": "https://medium.com/@{}", "method": "content", "not_found_text": "PAGE NOT FOUND", "also_check": ["We couldn't find this page"]},
    {"name": "Substack", "url": "https://{}.substack.com", "method": "content_must_have", "must_have": "Subscribe", "not_found_text": "doesn't exist"},
    {"name": "Hashnode", "url": "https://hashnode.com/@{}", "method": "content", "not_found_text": "not found"},

    # ── Shopping / Misc ──
    {"name": "Etsy", "url": "https://www.etsy.com/shop/{}", "method": "content", "not_found_text": "doesn't exist"},
    {"name": "Fiverr", "url": "https://www.fiverr.com/{}", "method": "content", "not_found_text": "page you requested is no longer"},
    {"name": "Slideshare", "url": "https://www.slideshare.net/{}", "method": "content", "not_found_text": "doesn't have a SlideShare"},
    {"name": "Trello", "url": "https://trello.com/{}", "method": "content", "not_found_text": "model not found", "also_check": ["This page is private"]},
    {"name": "Linktree", "url": "https://linktr.ee/{}", "method": "content", "not_found_text": "Nothing to see here"},
]


class UsernameChecker:
    def __init__(self, use_tor: bool = False, timeout: int = None,
                 max_concurrent: int = None, proxies: list[str] = None):
        self.proxy_manager = ProxyManager(use_tor=use_tor, proxies=proxies or [])
        from core.config.settings import REQUEST_TIMEOUT, MAX_CONCURRENT_REQUESTS
        self.timeout = timeout or REQUEST_TIMEOUT
        self.max_concurrent = max_concurrent or MAX_CONCURRENT_REQUESTS

    def _template_markers(self, platform: dict, username: str) -> list[str]:
        markers = list(platform.get("must_have_any", []))
        for template in platform.get("must_have_template_any", []):
            markers.append(template.format(username=username))
        return [m.lower() for m in markers if m]

    def _not_found_markers(self, platform: dict) -> list[str]:
        markers = []
        if platform.get("not_found_text"):
            markers.append(platform["not_found_text"])
        markers.extend(platform.get("also_check", []))
        markers.extend(platform.get("not_found_any", []))
        return [m.lower() for m in markers if m]

    def _content_decision(self, platform: dict, username: str, body: str) -> tuple[str, list[dict]]:
        body_l = (body or "").lower()
        evidence: list[dict] = []

        for marker in self._not_found_markers(platform):
            if marker in body_l:
                evidence.append({"type": "not_found_marker", "marker": marker[:80]})
                return "not_found", evidence

        positive_markers = self._template_markers(platform, username)
        for marker in positive_markers:
            if marker in body_l:
                evidence.append({"type": "positive_marker", "marker": marker[:120]})
                return "found", evidence

        if platform.get("requires_positive_evidence"):
            evidence.append({
                "type": "missing_positive_marker",
                "reason": "The page loaded, but no platform-specific proof of this username was present.",
            })
            return "unknown", evidence

        evidence.append({"type": "not_found_marker_absent"})
        return "found", evidence

    async def _check_platform(self, client: httpx.AsyncClient, semaphore: asyncio.Semaphore, 
                               username: str, platform: dict, callback=None, max_retries: int = 2):
        url = platform["url"].format(username)
        profile_url = url  # URL to show user
        method = platform.get("method", "content")
        
        # For API endpoints, build a user-friendly profile URL
        if "api." in url or "/api/" in url or url.endswith(".json"):
            # Try to build a human-readable URL
            name = platform["name"].lower()
            if name == "github":
                profile_url = f"https://github.com/{username}"
            elif name == "reddit":
                profile_url = f"https://www.reddit.com/user/{username}"
            elif name == "gitlab":
                profile_url = f"https://gitlab.com/{username}"
            elif name == "bitbucket":
                profile_url = f"https://bitbucket.org/{username}"
            elif name == "dev.to":
                profile_url = f"https://dev.to/{username}"
            elif name == "artstation":
                profile_url = f"https://www.artstation.com/{username}"
            elif name == "chess.com":
                profile_url = f"https://www.chess.com/member/{username}"
            elif name == "lichess":
                profile_url = f"https://lichess.org/@/{username}"
            elif name == "codewars":
                profile_url = f"https://www.codewars.com/users/{username}"
            elif name == "hackernews":
                profile_url = f"https://news.ycombinator.com/user?id={username}"
            elif name == "docker hub":
                profile_url = f"https://hub.docker.com/u/{username}"
            elif name == "mixcloud":
                profile_url = f"https://www.mixcloud.com/{username}/"
            elif name == "keybase":
                profile_url = f"https://keybase.io/{username}"
            elif name == "gravatar":
                profile_url = f"https://en.gravatar.com/{username}"
            elif name == "hackerrank":
                profile_url = f"https://www.hackerrank.com/{username}"
            elif name == "imgur":
                profile_url = f"https://imgur.com/user/{username}"
            elif name == "stackoverflow":
                profile_url = f"https://stackoverflow.com/users/?q={username}"
            else:
                profile_url = url
        
        async with semaphore:
            retries = 0
            result = None
            while retries <= max_retries:
                try:
                    start = time.time()
                    resp = await client.get(url, headers=self.proxy_manager.get_headers(), 
                                           follow_redirects=True)
                    elapsed = round(time.time() - start, 2)

                    if resp.status_code == 429:
                        retries += 1
                        if retries <= max_retries:
                            await asyncio.sleep((2 ** retries) + random.uniform(0, 1))
                            continue
                        result = {"source": platform["name"], "url": profile_url,
                                  "status": "rate_limited", "title": f"Rate limited: {platform['name']}",
                                  "response_time": f"{elapsed}s"}
                        break

                    found = False
                    status = "not_found"
                    verification = "not_found"
                    evidence = []
                    
                    if method == "api_json":
                        # Check if JSON response has the expected key
                        if resp.status_code == 200:
                            try:
                                data = resp.json()
                                exists_key = platform.get("exists_key", "id")
                                found = exists_key in data and data[exists_key] is not None
                                if found:
                                    evidence.append({"type": "api_key_present", "key": exists_key})
                            except Exception:
                                found = False
                        else:
                            found = False
                            
                    elif method == "api_json_list":
                        if resp.status_code == 200:
                            try:
                                data = resp.json()
                                min_len = platform.get("min_length", 1)
                                found = isinstance(data, list) and len(data) >= min_len
                                if found:
                                    evidence.append({"type": "api_list_min_length", "min_length": min_len, "count": len(data)})
                            except Exception:
                                found = False
                                
                    elif method == "api_json_nested":
                        if resp.status_code == 200:
                            try:
                                data = resp.json()
                                key = platform.get("exists_key", "items")
                                min_items = platform.get("min_items", 1)
                                items = data.get(key, [])
                                found = isinstance(items, list) and len(items) >= min_items
                                if found:
                                    evidence.append({"type": "api_nested_items", "key": key, "count": len(items)})
                            except Exception:
                                found = False

                    elif method == "status_code":
                        not_found_codes = platform.get("not_found_codes", [404, 410])
                        found = resp.status_code == platform.get("valid", 200) and resp.status_code not in not_found_codes
                        evidence.append({"type": "http_status", "status_code": resp.status_code})
                    
                    elif method == "status_code_strict":
                        not_found_codes = platform.get("not_found_codes", [404])
                        found = resp.status_code == platform.get("valid", 200) and resp.status_code not in not_found_codes
                        evidence.append({"type": "http_status_strict", "status_code": resp.status_code})
                        # Double-check: if redirected to a login/home page, it's not found
                        if found and resp.url and str(resp.url).rstrip("/") != url.rstrip("/"):
                            final_path = str(resp.url).lower()
                            if any(x in final_path for x in ["login", "signup", "register", "home", "404"]):
                                found = False
                                evidence.append({"type": "redirect_demoted", "final_url": str(resp.url)})
                    
                    elif method == "content":
                        body = resp.text.lower() if resp.text else ""
                        
                        if resp.status_code == 404:
                            found = False
                            status = "not_found"
                            verification = "not_found"
                            evidence.append({"type": "http_status", "status_code": 404})
                        elif resp.status_code == 200:
                            status, evidence = self._content_decision(platform, username, body)
                            found = status == "found"
                            verification = "platform_verified" if found else status
                            # Extra: check if redirected to homepage
                            if found and resp.url:
                                final_url = str(resp.url).rstrip("/").lower()
                                base_domain = platform["url"].split("//")[1].split("/")[0].lower() if "//" in platform["url"] else ""
                                if final_url == f"https://{base_domain}" or final_url == f"https://www.{base_domain}":
                                    found = False
                                    status = "unknown"
                                    verification = "redirected_home"
                                    evidence.append({"type": "homepage_redirect", "final_url": str(resp.url)})
                        else:
                            found = False
                            status = "unknown"
                            verification = "http_unverified"
                            evidence.append({"type": "http_status", "status_code": resp.status_code})
                            
                    elif method == "content_must_have":
                        must_have = platform.get("must_have", "")
                        not_found_text = platform.get("not_found_text", "")
                        body = resp.text if resp.text else ""
                        
                        if resp.status_code == 200 and must_have.lower() in body.lower():
                            if not not_found_text or not_found_text.lower() not in body.lower():
                                found = True
                                evidence.append({"type": "must_have_marker", "marker": must_have})
                    else:
                        found = False

                    if found:
                        status = "found"
                        verification = "platform_verified"
                    elif status == "unknown":
                        verification = verification or "manual_review"

                    result = {
                        "source": platform["name"], 
                        "url": profile_url,
                        "status": status,
                        "title": f"{username} on {platform['name']}" if found else f"{platform['name']}: {status.replace('_', ' ')} for {username}",
                        "description": (
                            "Profile existence was verified with platform-specific evidence."
                            if found else
                            "No reliable public evidence confirmed this username on the platform."
                        ),
                        "verification": verification,
                        "evidence": evidence,
                        "response_time": f"{elapsed}s",
                    }
                    break

                except httpx.RequestError:
                    retries += 1
                    if retries <= max_retries:
                        await asyncio.sleep((2 ** retries) + random.uniform(0, 1))
                    else:
                        result = {"source": platform["name"], "url": profile_url,
                                  "status": "error", "title": f"Error: {platform['name']}",
                                  "response_time": "error"}
                        break
                except Exception:
                    result = {"source": platform["name"], "url": profile_url,
                              "status": "error", "title": f"Error: {platform['name']}",
                              "response_time": "error"}
                    break
        
        if callback:
            callback(result)
        return result

    async def check_all_async(self, username: str, callback=None) -> list[dict]:
        results = []
        semaphore = asyncio.Semaphore(self.max_concurrent)
        completed = 0
        total = len(VERIFIED_PLATFORMS)
        
        def internal_callback(res):
            nonlocal completed
            completed += 1
            if callback:
                callback(res, completed, total)

        per_platform_timeout = max(5, int(self.timeout) + 2)

        async with self.proxy_manager.get_async_client(timeout=self.timeout) as client:
            async def _guarded(platform: dict):
                try:
                    return await asyncio.wait_for(
                        self._check_platform(
                            client, semaphore, username, platform, internal_callback
                        ),
                        timeout=per_platform_timeout,
                    )
                except asyncio.TimeoutError:
                    nonlocal completed
                    completed += 1
                    timeout_res = {
                        "source": platform["name"],
                        "url": platform["url"].format(username),
                        "status": "error",
                        "title": f"Timeout: {platform['name']}",
                        "description": f"No response within {per_platform_timeout}s",
                        "response_time": f"{per_platform_timeout}s+",
                    }
                    if callback:
                        callback(timeout_res, completed, total)
                    return timeout_res

            tasks = [_guarded(platform) for platform in VERIFIED_PLATFORMS]
            results = await asyncio.gather(*tasks)

        return results

    def check_all(self, username: str, callback=None) -> list[dict]:
        """Synchronous layer for backward UI compatibility.
        Uses explicit new_event_loop to avoid RuntimeError in QThread."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(self.check_all_async(username, callback))
        finally:
            loop.close()
