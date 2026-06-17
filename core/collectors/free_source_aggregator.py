"""
ONIX — Free Source Aggregator
=============================

A single entry point that activates every free, keyless OSINT collector ONIX
ships and normalizes their wildly different return shapes into the standard
result dict. Previously these collectors existed but nothing called them — this
wires them into the live search and adds a few more keyless sources.

All sources here are free and need no API key. Each is best-effort: a failing
or rate-limited source returns nothing and never blocks the others.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor

import httpx

logger = logging.getLogger(__name__)

_TIMEOUT = 12


def _run_async(coro):
    """Run a coroutine from sync code, whether or not a loop exists."""
    try:
        return asyncio.run(coro)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


class FreeSourceAggregator:
    """Routes a query to the relevant free collectors and normalizes output."""

    # Explicit catalog of the free, keyless sources wired into each route
    # (the collection layer). Kept in sync with the route methods below.
    SOURCES: dict[str, list[str]] = {
        "domain": ["Certificate Transparency", "DNS", "Wayback Machine", "HackerTarget",
                   "HackerTarget DNS", "URLhaus", "URLScan.io", "URLScan (history)",
                   "RDAP", "DNS-over-HTTPS", "Wayback availability", "certSpotter", "crt.sh",
                   "AlienVault OTX (domain)", "XposedOrNot (domain)", "Web Tech / Identity"],
        "username": ["GitHub Activity", "Reddit search", "GitHub Users", "Keybase",
                     "StackOverflow", "npm", "GitLab", "GitHub Profile", "GitHub Commit Emails",
                     "Reddit user", "Hacker News user", "Mastodon",
                     "GitHub SSH Keys", "GitHub Gists", "GitHub Orgs", "Chess.com",
                     "Bluesky", "Dev.to", "Telegram", "Lichess", "Codeberg",
                     "Docker Hub", "Steam", "Wikipedia (user)", "Gitea", "Gravatar (username)",
                     "MyAnimeList", "Launchpad", "WordPress.com",
                     "Duolingo", "Scratch", "Codeforces",
                     "OpenStreetMap", "Freesound",
                     "Disqus", "Dribbble", "Genius", "HackerOne", "Kaggle", "Last.fm",
                     "Patreon", "SoundCloud", "Tumblr", "Wattpad", "DeviantArt", "Exercism",
                     "Linktree", "Pastebin", "Speakerdeck", "Untappd", "itch.io",
                     "About.me", "AtCoder", "Behance", "Codewars", "Devpost", "Fiverr",
                     "Flipboard", "Letterboxd", "Minds", "Mixcloud", "YouTube", "osu!",
                     "Habr", "TradingView", "AllMyLinks", "HubPages", "Instructables",
                     "Lobsters", "Slashdot", "NuGet", "ReverbNation", "RubyGems", "Vimeo",
                     "BuyMeACoffee", "Hackster", "Gumroad", "Coroflot",
                     "SourceHut", "ProductHunt", "CodePen", "Flickr", "Gitee",
                     "Coderwall", "Hackaday", "Slides", "Crevado",
                     "Pinterest", "Codecademy",
                     "TikTok", "Twitch", "Facebook", "GameJolt"],
        "keyword": ["Reddit", "Mastodon", "Common Crawl", "GitHub Users", "Wikidata",
                    "Hacker News", "GitHub Repos", "GDELT News", "GLEIF", "OpenAlex",
                    "Crossref", "GitLab Projects", "Lemmy", "DBLP", "arXiv", "Bluesky",
                    "Wikipedia (opensearch)", "npm (search)", "Open Library (books)",
                    "Europe PMC", "Internet Archive", "StackExchange", "Apple Podcasts",
                    "DuckDuckGo", "Wikimedia Commons", "Openverse"],
        "person": ["Wikidata", "Wikipedia", "ORCID", "FEC (US Elections)",
                   "Sanctions/PEP", "GDELT News", "Reddit", "Lemmy",
                   "Open Library (authors)", "Bluesky", "OpenAlex (authors)",
                   "MusicBrainz", "Semantic Scholar", "Name Demographics", "TheSportsDB",
                   "Apple Music (artist)", "Apple Podcasts",
                   "DuckDuckGo", "Wikimedia Commons", "Wikiquote"],
        "ip": ["ip-api", "RIPEstat", "Shodan InternetDB", "Reverse DNS", "RDAP (IP)",
               "ipinfo", "ipwho.is", "AlienVault OTX (IP)", "SANS ISC (DShield)",
               "GreyNoise", "Tor (Onionoo)", "ipapi.co"],
        "crypto": ["blockchain.info", "mempool.space", "Blockscout (ETH)", "ENS",
                   "Blockstream.info", "Blockstream (flow)", "BlockCypher", "Tronscan",
                   "Polygon", "BSC", "Avalanche", "Arbitrum", "Optimism", "Base", "Gnosis",
                   "Celo", "Cronos", "Linea", "Scroll", "Mantle", "Blast", "Moonbeam", "opBNB",
                   "Ethplorer"],
        "email": ["Gravatar", "Email MX", "Disify", "GitHub (email)",
                  "GitHub Commits (email)", "RDAP (email domain)", "Email DNS Auth"],
        "phone": ["Phone Analysis (libphonenumber)", "Egyptian Operator",
                  "Ignorant (accounts)", "Web Mentions", "OSINT Footprint"],
    }

    # Sherlock-style username existence checks. Each was probed live: the listed
    # sites return HTTP 200 for an existing handle and a clean 404 for a random
    # one (so 200 == exists is reliable). Surfaced as "candidate" leads. `{u}`
    # is the (lower-cased, @-stripped) username.
    _USERNAME_SITES: list[tuple[str, str]] = [
        ("Disqus", "https://disqus.com/by/{u}/"),
        ("Dribbble", "https://dribbble.com/{u}"),
        ("Genius", "https://genius.com/{u}"),
        ("HackerOne", "https://hackerone.com/{u}"),
        ("Kaggle", "https://www.kaggle.com/{u}"),
        ("Last.fm", "https://www.last.fm/user/{u}"),
        ("Patreon", "https://www.patreon.com/{u}"),
        ("SoundCloud", "https://soundcloud.com/{u}"),
        ("Tumblr", "https://{u}.tumblr.com"),
        ("Wattpad", "https://www.wattpad.com/user/{u}"),
        ("DeviantArt", "https://www.deviantart.com/{u}"),
        ("Exercism", "https://exercism.org/profiles/{u}"),
        ("Linktree", "https://linktr.ee/{u}"),
        ("Pastebin", "https://pastebin.com/u/{u}"),
        ("Speakerdeck", "https://speakerdeck.com/{u}"),
        ("Untappd", "https://untappd.com/user/{u}"),
        ("itch.io", "https://{u}.itch.io"),
        ("About.me", "https://about.me/{u}"),
        ("AtCoder", "https://atcoder.jp/users/{u}"),
        ("Behance", "https://www.behance.net/{u}"),
        ("Codewars", "https://www.codewars.com/users/{u}"),
        ("Devpost", "https://devpost.com/{u}"),
        ("Fiverr", "https://www.fiverr.com/{u}"),
        ("Flipboard", "https://flipboard.com/@{u}"),
        ("Letterboxd", "https://letterboxd.com/{u}/"),
        ("Minds", "https://www.minds.com/{u}/"),
        ("Mixcloud", "https://www.mixcloud.com/{u}/"),
        ("YouTube", "https://www.youtube.com/@{u}"),
        ("osu!", "https://osu.ppy.sh/users/{u}"),
        ("Habr", "https://habr.com/en/users/{u}/"),
        ("TradingView", "https://www.tradingview.com/u/{u}/"),
        ("AllMyLinks", "https://allmylinks.com/{u}"),
        ("HubPages", "https://{u}.hubpages.com"),
        ("Instructables", "https://www.instructables.com/member/{u}"),
        ("Lobsters", "https://lobste.rs/~{u}"),
        ("Slashdot", "https://slashdot.org/~{u}"),
        ("NuGet", "https://www.nuget.org/profiles/{u}"),
        ("ReverbNation", "https://www.reverbnation.com/{u}"),
        ("RubyGems", "https://rubygems.org/profiles/{u}"),
        ("Vimeo", "https://vimeo.com/{u}"),
        ("BuyMeACoffee", "https://www.buymeacoffee.com/{u}"),
        ("Hackster", "https://www.hackster.io/{u}"),
        ("Gumroad", "https://{u}.gumroad.com"),
        ("Coroflot", "https://www.coroflot.com/{u}"),
        ("OpenStreetMap", "https://www.openstreetmap.org/user/{u}"),
        ("Freesound", "https://freesound.org/people/{u}/"),
        # Session 13 — probed live (real handle => 200, random => clean 404).
        ("SourceHut", "https://sr.ht/~{u}"),
        ("ProductHunt", "https://www.producthunt.com/@{u}"),
        ("CodePen", "https://codepen.io/{u}"),
        ("Flickr", "https://www.flickr.com/people/{u}"),
        ("Gitee", "https://gitee.com/{u}"),
        ("Coderwall", "https://coderwall.com/{u}"),
        ("Hackaday", "https://hackaday.io/{u}"),
        ("Slides", "https://slides.com/{u}"),
        ("Crevado", "https://{u}.crevado.com"),
    ]

    # Soft-404 username sites: these return HTTP 200 for everyone, but the body
    # of a *missing* profile contains a specific not-found marker. Existence =
    # (200 AND marker absent). Probed real-vs-random to confirm the marker only
    # appears for missing handles. (Most big SPAs can't be done keyless — they
    # serve identical HTML and resolve via JS, needing a headless browser.)
    _USERNAME_SITES_SOFT: list[tuple[str, str, str]] = [
        ("Pinterest", "https://www.pinterest.com/{u}/", "user not found"),
        ("Codecademy", "https://www.codecademy.com/profiles/{u}", "profile not found"),
    ]

    # Keyless public EVM JSON-RPC endpoints (probed live). One 0x address can be
    # checked on every chain via eth_getBalance — reveals which networks it is
    # actually active on. (name, rpc_url, native_symbol, explorer_addr_template)
    _EVM_CHAINS: list[tuple[str, str, str, str]] = [
        ("Polygon", "https://polygon-bor-rpc.publicnode.com", "POL", "https://polygonscan.com/address/{}"),
        ("BSC", "https://bsc-dataseed.binance.org", "BNB", "https://bscscan.com/address/{}"),
        ("Avalanche", "https://api.avax.network/ext/bc/C/rpc", "AVAX", "https://snowtrace.io/address/{}"),
        ("Arbitrum", "https://arb1.arbitrum.io/rpc", "ETH", "https://arbiscan.io/address/{}"),
        ("Optimism", "https://mainnet.optimism.io", "ETH", "https://optimistic.etherscan.io/address/{}"),
        ("Base", "https://mainnet.base.org", "ETH", "https://basescan.org/address/{}"),
        ("Gnosis", "https://rpc.gnosischain.com", "xDAI", "https://gnosisscan.io/address/{}"),
        ("Celo", "https://forno.celo.org", "CELO", "https://celoscan.io/address/{}"),
        ("Cronos", "https://evm.cronos.org", "CRO", "https://cronoscan.com/address/{}"),
        ("Linea", "https://rpc.linea.build", "ETH", "https://lineascan.build/address/{}"),
        ("Scroll", "https://rpc.scroll.io", "ETH", "https://scrollscan.com/address/{}"),
        ("Mantle", "https://mantle-rpc.publicnode.com", "MNT", "https://mantlescan.xyz/address/{}"),
        ("Blast", "https://blast-rpc.publicnode.com", "ETH", "https://blastscan.io/address/{}"),
        ("Moonbeam", "https://moonbeam-rpc.publicnode.com", "GLMR", "https://moonscan.io/address/{}"),
        ("opBNB", "https://opbnb-rpc.publicnode.com", "BNB", "https://opbnb.bscscan.com/address/{}"),
    ]

    @classmethod
    def list_sources(cls) -> dict[str, list[str]]:
        """The free keyless sources wired into each search type."""
        return {k: list(v) for k, v in cls.SOURCES.items()}

    def collect(self, search_type: str, query: str, limit: int = 10) -> list[dict]:
        query = (query or "").strip()
        if not query:
            return []
        try:
            if search_type == "domain":
                return self._domain(query, limit)
            if search_type == "url":
                return self._domain(self._host_of(query), limit)
            if search_type == "username":
                return self._username(query, limit)
            if search_type == "keyword":
                return self._keyword(query, limit)
            if search_type == "person":
                return self._person(query, limit)
            if search_type == "ip":
                return self._ip(query, limit)
            if search_type == "crypto":
                return self._crypto(query, limit)
            if search_type == "email":
                return self._email(query, limit)
            if search_type == "phone":
                return self._phone(query, limit)
        except Exception as exc:
            logger.warning("free_source_aggregator_failed type=%s error=%s", search_type, exc)
        return []

    # ------------------------------------------------------------------ #
    # Concurrency helper
    # ------------------------------------------------------------------ #
    def _gather(self, calls: list, cap: int) -> list[dict]:
        """Run independent source callables concurrently; isolate failures."""
        out: list[dict] = []
        if not calls:
            return out
        with ThreadPoolExecutor(max_workers=min(8, len(calls))) as ex:
            futures = [ex.submit(c) for c in calls]
            for fut in futures:
                try:
                    out += (fut.result(timeout=_TIMEOUT + 5) or [])
                except Exception as exc:
                    logger.debug("gather_source_failed error=%s", exc)
        return self._cap(out, cap)

    # ------------------------------------------------------------------ #
    # Routes (sources run concurrently)
    # ------------------------------------------------------------------ #
    def _domain(self, domain: str, limit: int) -> list[dict]:
        from core.collectors.free_osint_sources import (
            CertificateTransparencyCollector,
            DNSCollector,
            WaybackMachineCollector,
        )

        return self._gather([
            lambda: self._safe(lambda: CertificateTransparencyCollector().collect(domain), "Certificate Transparency", "subdomain"),
            lambda: self._safe(lambda: DNSCollector().collect(domain), "DNS", "dns"),
            lambda: self._safe(lambda: WaybackMachineCollector().collect_snapshots(domain), "Wayback Machine", "archive"),
            lambda: self._hackertarget_hosts(domain),
            lambda: self._hackertarget_dns_all(domain),
            lambda: self._urlhaus(domain),
            lambda: self._urlscan(domain),
            lambda: self._urlscan_search(domain),
            lambda: self._rdap_domain(domain),
            lambda: self._google_doh(domain),
            lambda: self._wayback_available(domain),
            lambda: self._certspotter(domain),
            lambda: self._crtsh(domain),
            lambda: self._otx_domain(domain),
            lambda: self._xon_domain(domain),
            lambda: self._domain_webtech(domain),
        ], limit * 4)

    def _domain_webtech(self, domain: str) -> list[dict]:
        """Fetch a domain's homepage (SSRF-guarded) and extract operator identity:
        analytics/tracker IDs, the operator's own social handles, contact emails and
        a tech fingerprint. Keyless; the handles/emails/IDs are pivotable (sites
        sharing an analytics ID are likely the same operator)."""
        domain = (domain or "").strip().lower().lstrip(".")
        if not domain or "." not in domain or "/" in domain:
            return []
        url = f"https://{domain}/"
        try:
            from core.security.ssrf_guard import is_safe_url
            if not is_safe_url(url)[0]:
                return []
            resp = httpx.get(url, timeout=_TIMEOUT, follow_redirects=True,
                             headers={"User-Agent": "Mozilla/5.0 (compatible; ONIX-OSINT/2.0)"})
            if resp.status_code != 200:
                return []
            html = (resp.text or "")[:200000]
        except Exception as exc:
            logger.debug("webtech_failed domain=%s error=%s", domain, exc)
            return []

        trackers: dict[str, list] = {}
        for label, pat in (("Google Analytics", r"\bUA-\d{4,10}-\d{1,4}\b"),
                           ("GA4", r"\bG-[A-Z0-9]{8,12}\b"),
                           ("Google Tag Manager", r"\bGTM-[A-Z0-9]{5,8}\b"),
                           ("AdSense", r"\bca-pub-\d{16}\b"),
                           ("Facebook Pixel", r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{10,17})['\"]")):
            hits = sorted(set(re.findall(pat, html)))
            if hits:
                trackers[label] = hits

        _social = [
            ("twitter", r"https?://(?:www\.)?(?:twitter|x)\.com/([A-Za-z0-9_]{2,30})"),
            ("instagram", r"https?://(?:www\.)?instagram\.com/([A-Za-z0-9_.]{2,30})"),
            ("facebook", r"https?://(?:www\.)?facebook\.com/([A-Za-z0-9.]{3,50})"),
            ("github", r"https?://(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})"),
            ("linkedin", r"https?://(?:www\.)?linkedin\.com/(?:in|company)/([A-Za-z0-9-]{2,60})"),
            ("youtube", r"https?://(?:www\.)?youtube\.com/@?([A-Za-z0-9_-]{2,40})"),
            ("telegram", r"https?://t\.me/([A-Za-z0-9_]{4,32})"),
        ]
        _reserved = {"sharer", "share", "intent", "home", "login", "signup", "watch", "tr",
                     "privacy", "policy", "help", "about", "events", "hashtag", "explore", "feed"}
        socials: dict[str, str] = {}
        for platform, pat in _social:
            for h in re.findall(pat, html):
                if h.lower() not in _reserved:
                    socials.setdefault(platform, h)
                    break

        emails = sorted({e.lower() for e in re.findall(
            r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", html)
            if not e.lower().endswith((".png", ".jpg", ".gif", ".svg", ".webp", ".css", ".js"))})[:8]

        gen = re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', html, re.I)
        generator = gen.group(1).strip() if gen else ""

        if not (trackers or socials or emails or generator):
            return []

        out = [{
            "source": "Web Tech / Identity",
            "url": url,
            "title": f"{domain}: {len(socials)} social link(s), "
                     f"{sum(len(v) for v in trackers.values())} tracker ID(s), {len(emails)} email(s)",
            "description": (("Trackers: " + ", ".join(f"{k}={v[0]}" for k, v in trackers.items()) + ". ") if trackers else "")
                           + (("Tech: " + generator + ". ") if generator else "")
                           + (("Emails: " + ", ".join(emails[:4]) + ".") if emails else ""),
            "status": "found", "verification": "verified", "category": "webtech",
            "raw_data": {"trackers": trackers, "generator": generator,
                         "emails": emails, "socials": socials},
        }]
        for platform, handle in socials.items():
            out.append({
                "source": "Web Tech / Identity", "url": url,
                "title": f"Operator {platform}: @{handle}",
                "description": f"{domain} links to {platform} handle @{handle} (pivotable identity).",
                "status": "found", "verification": "discovery_search",
                "category": "social_candidate",
                "raw_data": {"platform": platform, "handle": handle, "from_domain": domain},
            })
        for em in emails[:5]:
            out.append({
                "source": "Web Tech / Identity", "url": url,
                "title": f"Contact email: {em}",
                "description": f"{em} found on {domain} homepage.",
                "status": "found", "verification": "discovery_search", "category": "email",
                "raw_data": {"email": em, "from_domain": domain},
            })
        for label, vals in trackers.items():
            for v in vals[:2]:
                out.append({
                    "source": "Web Tech / Identity", "url": url,
                    "title": f"{label} ID: {v}",
                    "description": f"{domain} uses {label} ID {v} — sites sharing this ID are "
                                   f"likely the same operator.",
                    "status": "found", "verification": "verified", "category": "tracker",
                    "raw_data": {"tracker": label, "id": v, "from_domain": domain},
                })
        return out

    def _username(self, username: str, limit: int) -> list[dict]:
        from core.collectors.free_collectors import MassiveFreeCollectors

        c = MassiveFreeCollectors()
        return self._gather([
            lambda: self._normalize(self._safe_async(c.get_github_user_events(username)), "GitHub Activity", "social"),
            lambda: self._normalize(self._safe_async(c.search_reddit(username)), "Reddit", "social"),
            lambda: self._github_user_search(username),
            lambda: self._keybase(username),
            lambda: self._stackexchange(username),
            lambda: self._npm_author(username),
            lambda: self._gitlab_user(username),
            lambda: self._github_profile(username),
            lambda: self._github_commit_emails(username),
            lambda: self._reddit_user(username),
            lambda: self._hn_user(username),
            lambda: self._mastodon_lookup(username),
            lambda: self._github_keys(username),
            lambda: self._github_gists(username),
            lambda: self._github_orgs(username),
            lambda: self._chesscom(username),
            lambda: self._bluesky_profile(username),
            lambda: self._devto_user(username),
            lambda: self._telegram_public(username),
            lambda: self._lichess_user(username),
            lambda: self._codeberg_user(username),
            lambda: self._dockerhub_user(username),
            lambda: self._steam_user(username),
            lambda: self._wikipedia_user(username),
            lambda: self._gitea_user(username),
            lambda: self._gravatar_username(username),
            lambda: self._myanimelist_user(username),
            lambda: self._launchpad_user(username),
            lambda: self._wordpress_user(username),
            lambda: self._duolingo_user(username),
            lambda: self._scratch_user(username),
            lambda: self._codeforces_user(username),
            lambda: self._username_sites(username),
            lambda: self._username_sites_soft(username),
            lambda: self._browser_username_sites(username),
        ], limit * 6)

    def _email(self, email: str, limit: int) -> list[dict]:
        domain = email.split("@", 1)[1].strip().lower() if "@" in email else ""
        return self._gather([
            lambda: self._gravatar_profile(email),
            lambda: self._email_mx(email),
            lambda: self._disify_check(email),
            lambda: self._github_email_users(email),
            lambda: self._github_email_commits(email),
            lambda: (self._rdap_domain(domain) if domain else []),
            lambda: self._email_dns_auth(email),
        ], limit * 3)

    def _disify_check(self, email: str) -> list[dict]:
        """disify.com — free, keyless disposable/temporary email detection API.
        Returns format validity, DNS existence, and disposable classification.
        More accurate than a keyword list: checks the live DNS behind the domain."""
        try:
            resp = httpx.get(
                f"https://www.disify.com/api/email/{email}",
                timeout=_TIMEOUT,
                follow_redirects=True,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"},
            )
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            fmt_ok = bool(d.get("format"))
            dns_ok = bool(d.get("dns"))
            disposable = bool(d.get("disposable"))
            confidence = int(d.get("confidence") or 0)
            if not fmt_ok:
                return [{
                    "source": "Disify", "url": "https://www.disify.com/",
                    "title": "Email format invalid", "status": "not_found",
                    "description": "Not a valid email format per Disify.",
                    "verification": "verified", "category": "email",
                    "raw_data": {"format": False, "dns": False, "disposable": False},
                }]
            tags = []
            if disposable:
                tags.append("DISPOSABLE/TEMPORARY")
            if not dns_ok:
                tags.append("no DNS (domain may not exist)")
            status = "found"
            desc = f"Format ✓ | DNS {'✓' if dns_ok else '✗'} | Disposable: {'⚠ YES' if disposable else 'No'}"
            if confidence:
                desc += f" | Confidence: {confidence}%"
            return [{
                "source": "Disify",
                "url": "https://www.disify.com/",
                "title": (f"⚠ Disposable email ({email.split('@')[1]})" if disposable
                          else f"Email domain check: {email.split('@')[1]}"),
                "description": desc,
                "status": status,
                "verification": "verified",
                "category": "email",
                "raw_data": {"format": fmt_ok, "dns": dns_ok,
                             "disposable": disposable, "confidence": confidence},
            }]
        except Exception as exc:
            logger.debug("disify_failed error=%s", exc)
            return []

    def _email_mx(self, email: str) -> list[dict]:
        """Email-domain MX / provider intel — keyless DNS. Identifies the mail
        provider, deliverability, and whether the domain is a free/disposable one."""
        domain = email.split("@", 1)[1].strip().lower() if "@" in email else ""
        if not domain:
            return []
        try:
            import dns.resolver

            try:
                answers = dns.resolver.resolve(domain, "MX", lifetime=_TIMEOUT)
                hosts = sorted(str(r.exchange).rstrip(".").lower() for r in answers)
            except Exception:
                hosts = []
            provider = self._mail_provider(hosts, domain)
            free = domain in {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
                              "icloud.com", "proton.me", "protonmail.com", "aol.com", "gmx.com"}
            disposable = any(k in domain for k in ("mailinator", "guerrilla", "10minute",
                             "tempmail", "trashmail", "yopmail", "throwaway", "sharklasers"))
            if not hosts:
                return [{
                    "source": "Email MX", "url": "", "title": f"{domain}: no mail servers (MX)",
                    "description": "Domain publishes no MX records — it likely cannot receive email.",
                    "status": "unknown", "verification": "analysis", "category": "email",
                    "raw_data": {"domain": domain, "mx": [], "deliverable": False,
                                 "free_provider": free, "disposable": disposable},
                }]
            tags = []
            if provider:
                tags.append(provider)
            if free:
                tags.append("free webmail")
            if disposable:
                tags.append("DISPOSABLE")
            return [{
                "source": "Email MX",
                "url": "",
                "title": f"{domain}: {tags[0] if tags else str(len(hosts)) + ' mail server(s)'}",
                "description": (f"MX: {', '.join(hosts[:4])}"
                                + (f" | {' · '.join(tags)}" if tags else "")),
                "status": "found", "verification": "verified", "category": "email",
                "raw_data": {"domain": domain, "mx": hosts, "provider": provider,
                             "deliverable": True, "free_provider": free, "disposable": disposable},
            }]
        except Exception as exc:
            logger.debug("email_mx_failed error=%s", exc)
            return []

    @staticmethod
    def _mail_provider(hosts: list[str], domain: str) -> str:
        blob = " ".join(hosts) + " " + domain
        table = {
            "google": "Google Workspace / Gmail", "outlook": "Microsoft 365 / Outlook",
            "microsoft": "Microsoft 365", "protonmail": "Proton Mail", "proton.me": "Proton Mail",
            "zoho": "Zoho Mail", "yandex": "Yandex Mail", "icloud": "Apple iCloud",
            "mimecast": "Mimecast (gateway)", "pphosted": "Proofpoint (gateway)",
            "amazonaws": "Amazon SES", "mailgun": "Mailgun", "sendgrid": "SendGrid",
            "yahoodns": "Yahoo", "secureserver": "GoDaddy",
        }
        for key, name in table.items():
            if key in blob:
                return name
        return ""

    def _github_email_users(self, email: str) -> list[dict]:
        """GitHub user search by public email — keyless (rate-limited).
        Resolves an email to the GitHub account(s) that publicly list it."""
        from urllib.parse import quote
        try:
            url = f"https://api.github.com/search/users?q={quote(email)}+in:email&per_page=5"
            resp = httpx.get(url, timeout=_TIMEOUT,
                             headers={"Accept": "application/vnd.github+json", "User-Agent": "ONIX-OSINT"})
            if resp.status_code != 200:
                return []
            out = []
            for u in (resp.json() or {}).get("items", [])[:5]:
                login = u.get("login")
                if not login:
                    continue
                out.append({
                    "source": "GitHub (email)",
                    "url": u.get("html_url") or f"https://github.com/{login}",
                    "title": f"GitHub user: {login}",
                    "description": "Public GitHub account that lists this email.",
                    "status": "found", "verification": "verified", "category": "social",
                    "raw_data": {"login": login, "id": u.get("id")},
                })
            return out
        except Exception as exc:
            logger.debug("github_email_users_failed error=%s", exc)
            return []

    def _github_email_commits(self, email: str) -> list[dict]:
        """GitHub commit search by author email — keyless. Reveals repositories
        where this email authored commits (a strong email -> identity link)."""
        from urllib.parse import quote
        try:
            url = f"https://api.github.com/search/commits?q=author-email:{quote(email)}&per_page=8"
            resp = httpx.get(url, timeout=_TIMEOUT,
                             headers={"Accept": "application/vnd.github+json", "User-Agent": "ONIX-OSINT"})
            if resp.status_code != 200:
                return []
            data = resp.json() or {}
            items = data.get("items", []) or []
            if not items:
                return []
            authors, repos = set(), set()
            for c in items:
                login = (c.get("author") or {}).get("login")
                if login:
                    authors.add(login)
                repo = (c.get("repository") or {}).get("full_name")
                if repo:
                    repos.add(repo)
            total = data.get("total_count", len(items))
            who = f" as {', '.join(sorted(authors)[:2])}" if authors else ""
            return [{
                "source": "GitHub Commits (email)",
                "url": f"https://github.com/search?q=author-email:{quote(email)}&type=commits",
                "title": f"Authored commits in {len(repos)} repo(s){who}",
                "description": f"{total} commit(s) by this email. Repos: {', '.join(sorted(repos)[:4])}",
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"authors": sorted(authors), "repos": sorted(repos), "total": total},
            }]
        except Exception as exc:
            logger.debug("github_email_commits_failed error=%s", exc)
            return []

    def _keyword(self, keyword: str, limit: int) -> list[dict]:
        from core.collectors.free_collectors import MassiveFreeCollectors
        from core.collectors.free_osint_sources import CommonCrawlCollector

        c = MassiveFreeCollectors()
        return self._gather([
            lambda: self._normalize(self._safe_async(c.search_reddit(keyword)), "Reddit", "social"),
            lambda: self._normalize(self._safe_async(c.search_mastodon(keyword)), "Mastodon", "social"),
            lambda: self._safe(lambda: CommonCrawlCollector().search(keyword, limit), "Common Crawl", "web_archive"),
            lambda: self._github_user_search(keyword),
            lambda: self._wikidata(keyword),
            lambda: self._hackernews(keyword),
            lambda: self._github_repos(keyword),
            lambda: self._gdelt(keyword),
            lambda: self._gleif_company(keyword),
            lambda: self._openalex(keyword),
            lambda: self._crossref(keyword),
            lambda: self._gitlab_projects(keyword),
            lambda: self._lemmy_search(keyword),
            lambda: self._dblp(keyword),
            lambda: self._arxiv(keyword),
            lambda: self._bluesky_search(keyword),
            lambda: self._wikipedia_opensearch(keyword),
            lambda: self._npm_search(keyword),
            lambda: self._openlibrary_books(keyword),
            lambda: self._europepmc(keyword),
            lambda: self._internet_archive(keyword),
            lambda: self._stackexchange_search(keyword),
            lambda: self._itunes_search(keyword, "podcast", "Apple Podcasts"),
            lambda: self._duckduckgo_instant(keyword),
            lambda: self._wikimedia_commons(keyword),
            lambda: self._openverse(keyword),
        ], limit * 4)

    def _internet_archive(self, query: str) -> list[dict]:
        """Internet Archive — keyless full-text item search (texts/AV/software/web)."""
        import urllib.parse as _up
        try:
            url = ("https://archive.org/advancedsearch.php?q=" + _up.quote(query)
                   + "&fl[]=identifier&fl[]=title&fl[]=mediatype&fl[]=year&fl[]=creator"
                     "&rows=6&output=json")
            resp = httpx.get(url, timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"})
            if resp.status_code != 200:
                return []
            docs = ((resp.json() or {}).get("response") or {}).get("docs", []) or []
            out = []
            for d in docs[:6]:
                title = d.get("title")
                if isinstance(title, list):
                    title = title[0] if title else ""
                ident = d.get("identifier", "")
                if not title or not ident:
                    continue
                creator = d.get("creator")
                if isinstance(creator, list):
                    creator = ", ".join(str(c) for c in creator[:2])
                out.append({
                    "source": "Internet Archive",
                    "url": f"https://archive.org/details/{ident}",
                    "title": f"Archive: {str(title)[:100]}",
                    "description": str(d.get("mediatype", "item") or "item")
                                   + (f" · {d.get('year')}" if d.get("year") else "")
                                   + (f" · {creator}" if creator else ""),
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "archive",
                    "raw_data": {"identifier": ident, "mediatype": d.get("mediatype"),
                                 "year": d.get("year")},
                })
            return out
        except Exception as exc:
            logger.debug("internet_archive_failed error=%s", exc)
            return []

    def _duckduckgo_instant(self, query: str) -> list[dict]:
        """DuckDuckGo Instant Answer API (keyless) — encyclopaedic abstract +
        disambiguated related topics for a name/keyword. No key, no scraping."""
        try:
            resp = httpx.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": "1", "t": "onix"},
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            out: list[dict] = []
            abstract = (d.get("AbstractText") or "").strip()
            if abstract:
                out.append({
                    "source": "DuckDuckGo",
                    "url": d.get("AbstractURL") or "https://duckduckgo.com",
                    "title": f"DuckDuckGo: {d.get('Heading') or query}",
                    "description": abstract[:300],
                    "status": "found", "verification": "discovery_search",
                    "category": "web_reference",
                    "raw_data": {"source": d.get("AbstractSource"), "type": d.get("Type")},
                })
            for topic in (d.get("RelatedTopics") or [])[:5]:
                if not isinstance(topic, dict):
                    continue
                text = (topic.get("Text") or "").strip()
                url = topic.get("FirstURL") or ""
                if text and url:
                    out.append({
                        "source": "DuckDuckGo", "url": url,
                        "title": f"Related: {text[:80]}",
                        "description": text[:200],
                        "status": "found", "verification": "discovery_search",
                        "category": "web_reference", "raw_data": {},
                    })
            return out
        except Exception as exc:
            logger.debug("ddg_instant_failed error=%s", exc)
            return []

    def _wikimedia_commons(self, query: str) -> list[dict]:
        """Wikimedia Commons (keyless) — public media files (File: namespace)
        whose title/metadata match the subject. Uses the descriptive Wikimedia UA."""
        import urllib.parse as _up
        try:
            from core.config.settings import WIKIMEDIA_USER_AGENT
            ua = WIKIMEDIA_USER_AGENT
        except Exception:
            ua = "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"
        try:
            url = ("https://commons.wikimedia.org/w/api.php?action=query&list=search"
                   "&srnamespace=6&srlimit=6&format=json&srsearch=" + _up.quote(query))
            resp = httpx.get(url, timeout=_TIMEOUT, headers={"User-Agent": ua})
            if resp.status_code != 200:
                return []
            hits = (((resp.json() or {}).get("query") or {}).get("search")) or []
            out = []
            for h in hits[:6]:
                title = h.get("title") or ""
                if not title:
                    continue
                page = "https://commons.wikimedia.org/wiki/" + _up.quote(title.replace(" ", "_"))
                out.append({
                    "source": "Wikimedia Commons", "url": page,
                    "title": f"Commons: {title[:100]}",
                    "description": "Public media file on Wikimedia Commons matching the subject.",
                    "status": "found", "verification": "discovery_search",
                    "category": "media_reference",
                    "raw_data": {"title": title},
                })
            return out
        except Exception as exc:
            logger.debug("wikimedia_commons_failed error=%s", exc)
            return []

    def _openverse(self, query: str) -> list[dict]:
        """Openverse (keyless) — openly-licensed images matching the subject,
        with creator + source attribution (useful image-OSINT pivot leads)."""
        try:
            resp = httpx.get(
                "https://api.openverse.org/v1/images/",
                params={"q": query, "page_size": 5},
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            results = (resp.json() or {}).get("results") or []
            out = []
            for r in results[:5]:
                title = (r.get("title") or "").strip()
                land = r.get("foreign_landing_url") or r.get("url") or ""
                if not land:
                    continue
                creator = r.get("creator") or ""
                out.append({
                    "source": "Openverse", "url": land,
                    "title": f"Openverse: {title[:90] or 'image'}",
                    "description": (f"Openly-licensed image"
                                    + (f" by {creator}" if creator else "")
                                    + (f" · {r.get('source')}" if r.get('source') else "")),
                    "status": "found", "verification": "discovery_search",
                    "category": "media_reference",
                    "raw_data": {"license": r.get("license"), "creator": creator,
                                 "thumbnail": r.get("thumbnail")},
                })
            return out
        except Exception as exc:
            logger.debug("openverse_failed error=%s", exc)
            return []

    def _wikiquote(self, name: str) -> list[dict]:
        """Wikiquote (keyless opensearch) — does a quotations page exist for this
        person/subject (a notability + biography pivot)."""
        import urllib.parse as _up
        try:
            from core.config.settings import WIKIMEDIA_USER_AGENT
            ua = WIKIMEDIA_USER_AGENT
        except Exception:
            ua = "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"
        try:
            url = ("https://en.wikiquote.org/w/api.php?action=opensearch&limit=5&format=json"
                   "&search=" + _up.quote(name))
            resp = httpx.get(url, timeout=_TIMEOUT, headers={"User-Agent": ua})
            if resp.status_code != 200:
                return []
            data = resp.json() or []
            if not isinstance(data, list) or len(data) < 4:
                return []
            titles, urls = data[1], data[3]
            out = []
            for t, u in list(zip(titles, urls))[:5]:
                if not t or not u:
                    continue
                out.append({
                    "source": "Wikiquote", "url": u,
                    "title": f"Wikiquote: {t}",
                    "description": "A Wikiquote page of attributed quotations exists for this subject.",
                    "status": "found", "verification": "discovery_search",
                    "category": "web_reference", "raw_data": {"title": t},
                })
            return out
        except Exception as exc:
            logger.debug("wikiquote_failed error=%s", exc)
            return []

    # ------------------------------------------------------------------ #
    # Phone route (all keyless) — local libphonenumber metadata is the spine;
    # Egyptian-operator prefix intel, account discovery (Ignorant), keyless web
    # mentions and an OSINT footprint of pivot links build it into a full,
    # PhoneInfoga-class phone investigation — with zero API keys.
    # ------------------------------------------------------------------ #
    def _phone(self, phone: str, limit: int) -> list[dict]:
        return self._gather([
            lambda: self._phone_libphonenumber(phone),
            lambda: self._phone_egypt_operator(phone),
            lambda: self._phone_ignorant(phone),
            lambda: self._phone_web_mentions(phone),
            lambda: self._phone_footprint(phone),
        ], limit * 3)

    @staticmethod
    def _parse_phone(phone: str):
        """Best-effort parse to a phonenumbers object (None if unparseable).
        Tries the number as given, with a leading +, then EG/US region fallback."""
        try:
            import phonenumbers
        except Exception:
            return None
        raw = (phone or "").strip()
        if not raw:
            return None
        for cand in (raw, "+" + raw.lstrip("+")):
            try:
                p = phonenumbers.parse(cand, None)
                if phonenumbers.is_possible_number(p):
                    return p
            except Exception:
                pass
        for region in ("EG", "US"):
            try:
                p = phonenumbers.parse(raw, region)
                if phonenumbers.is_possible_number(p):
                    return p
            except Exception:
                pass
        return None

    @staticmethod
    def _phone_search_variants(phone: str, parsed=None) -> list[str]:
        """Distinct string forms of a number to search the web for (E.164,
        international, national, raw, digits-only) — strongest first."""
        variants: list[str] = []
        if parsed is not None:
            try:
                import phonenumbers as _pn
                for fmt in (_pn.PhoneNumberFormat.E164,
                            _pn.PhoneNumberFormat.INTERNATIONAL,
                            _pn.PhoneNumberFormat.NATIONAL):
                    v = _pn.format_number(parsed, fmt)
                    if v and v not in variants:
                        variants.append(v)
            except Exception:
                pass
        raw = (phone or "").strip()
        if raw and raw not in variants:
            variants.append(raw)
        digits = re.sub(r"\D", "", raw)
        if len(digits) >= 7 and digits not in variants:
            variants.append(digits)
        return variants

    def _phone_libphonenumber(self, phone: str) -> list[dict]:
        """Google libphonenumber (offline metadata, keyless) — validity, line
        type, carrier, region, timezones and canonical formats. The spine of
        phone intelligence; always runs, no network."""
        try:
            import phonenumbers
            from phonenumbers import (geocoder, carrier, timezone,
                                      number_type, PhoneNumberType)
        except Exception:
            return []
        parsed = self._parse_phone(phone)
        if parsed is None:
            return [{
                "source": "Phone Analysis (libphonenumber)", "url": "",
                "title": "Could not parse phone number",
                "description": "Provide it in international form, e.g. +20 10 1234 5678.",
                "status": "not_found", "verification": "analysis", "category": "phone",
                "confidence": 0, "raw_data": {"valid": False},
            }]
        valid = phonenumbers.is_valid_number(parsed)
        possible = phonenumbers.is_possible_number(parsed)
        region = geocoder.description_for_number(parsed, "en") or "Unknown"
        car = carrier.name_for_number(parsed, "en") or ""
        tzs = list(timezone.time_zones_for_number(parsed))
        type_map = {
            PhoneNumberType.MOBILE: "Mobile", PhoneNumberType.FIXED_LINE: "Fixed line",
            PhoneNumberType.FIXED_LINE_OR_MOBILE: "Fixed line or Mobile",
            PhoneNumberType.VOIP: "VoIP", PhoneNumberType.TOLL_FREE: "Toll-free",
            PhoneNumberType.PREMIUM_RATE: "Premium rate",
            PhoneNumberType.PERSONAL_NUMBER: "Personal number", PhoneNumberType.PAGER: "Pager",
            PhoneNumberType.SHARED_COST: "Shared cost", PhoneNumberType.UAN: "UAN",
        }
        line = type_map.get(number_type(parsed), "Unknown")
        e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
        national = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)
        region_code = phonenumbers.region_code_for_number(parsed) or ""
        tag = "valid" if valid else ("possible (not assigned)" if possible else "invalid")
        return [{
            "source": "Phone Analysis (libphonenumber)",
            "url": "",
            "title": f"{('✓' if valid else '⚠')} {tag} — {line}: {intl}",
            "description": (f"Region: {region} ({region_code}) | Carrier: {car or 'n/a'} | "
                            f"Type: {line} | Country code: +{parsed.country_code} | "
                            f"Timezone: {', '.join(tzs[:3]) or 'n/a'} | E.164: {e164}"),
            "status": "found" if valid else "warning",
            "verification": "verified" if valid else "analysis",
            "category": "phone",
            "confidence": 92 if valid else 35,
            "raw_data": {
                "valid": valid, "possible": possible, "e164": e164, "international": intl,
                "national": national, "country_code": parsed.country_code,
                "national_number": str(parsed.national_number), "region": region,
                "region_code": region_code, "carrier": car, "line_type": line,
                "timezones": tzs,
            },
        }]

    def _phone_egypt_operator(self, phone: str) -> list[dict]:
        """Egyptian mobile-operator prefix intel (local dataset, keyless) — maps
        the 01X prefix to Vodafone/Etisalat/Orange/WE. Emits only for Egyptian
        numbers; also names the operator's legal-cooperation office."""
        try:
            from core.intelligence.egyptian_mobile_operator import EgyptianMobileOperator
            info = EgyptianMobileOperator.identify_operator(phone)
        except Exception as exc:
            logger.debug("phone_egypt_operator_failed error=%s", exc)
            return []
        if not info.get("is_egyptian"):
            return []
        op = info.get("operator", "Unknown")
        known = op not in ("Unknown Egyptian Provider", "Unknown Operator")
        return [{
            "source": "Egyptian Operator",
            "url": "",
            "title": f"Egyptian mobile — {op}",
            "description": (f"Prefix 0{info.get('prefix', '')} → {op}."
                            f" Legal-request target: {info.get('warrant_target_entity', '')}."),
            "status": "found" if known else "warning",
            "verification": "verified" if known else "analysis",
            "category": "phone",
            "confidence": 80 if known else 30,
            "raw_data": {k: info.get(k) for k in
                         ("is_egyptian", "operator", "prefix", "warrant_target_entity")},
        }]

    def _phone_ignorant(self, phone: str) -> list[dict]:
        """Ignorant (keyless) — number → registered accounts on Instagram,
        Amazon and Snapchat. Optional dependency (`pip install ignorant`); silently
        inert when absent, exactly like holehe for email."""
        try:
            from core.integrations.ignorant_tool import IgnorantTool
            tool = IgnorantTool()
            if not tool.available():
                return []
            rows = tool.run(phone) or []
        except Exception as exc:
            logger.debug("phone_ignorant_failed error=%s", exc)
            return []
        out: list[dict] = []
        for r in rows:
            plat = (r.get("extra") or {}).get("platform")
            if r.get("status") == "not_found" or not plat:
                continue
            out.append({
                "source": "Ignorant (accounts)", "url": "",
                "title": r.get("title") or f"Registered on {plat}",
                "description": r.get("description", ""),
                "status": "found", "verification": "verified", "category": "account",
                "confidence": int(r.get("confidence", 75) or 75),
                "raw_data": {"platform": plat, "exists": True},
            })
        return out

    def _phone_web_mentions(self, phone: str) -> list[dict]:
        """Keyless web mentions — searches the strongest number variants (quoted)
        across DuckDuckGo/Mojeek/Bing and surfaces public pages that reference the
        number: directory listings, leaked pastes, classifieds, profiles."""
        parsed = self._parse_phone(phone)
        variants = self._phone_search_variants(phone, parsed)
        if not variants:
            return []
        try:
            from core.engine.web_search import WebSearchEngine
            eng = WebSearchEngine()
        except Exception:
            return []
        seen: set[str] = set()
        out: list[dict] = []
        for q in variants[:2]:
            try:
                hits = eng.search(f'"{q}"', max_per_engine=4)
            except Exception:
                continue
            for h in hits:
                url = h.get("url") or ""
                if not url or url in seen:
                    continue
                seen.add(url)
                out.append({
                    "source": "Web Mentions",
                    "url": url,
                    "title": h.get("title") or "Web mention",
                    "description": (h.get("description") or "")[:240],
                    "status": "found", "verification": "candidate_review",
                    "category": "web_mention", "confidence": 40,
                    "raw_data": {"engine": h.get("source"), "matched_variant": q},
                })
        return out[:8]

    def _phone_footprint(self, phone: str) -> list[dict]:
        """OSINT footprint (keyless, deterministic) — one consolidated row of
        ready-to-pivot search links for the number across web, social, messaging
        and paste sites. The keyless analogue of PhoneInfoga's footprinting; these
        are investigation leads, not asserted findings."""
        parsed = self._parse_phone(phone)
        variants = self._phone_search_variants(phone, parsed)
        if not variants:
            return []
        from urllib.parse import quote
        primary = variants[0]
        q = quote(f'"{primary}"')
        digits = re.sub(r"\D", "", primary)
        region_code = ""
        if parsed is not None:
            try:
                import phonenumbers as _pn
                region_code = (_pn.region_code_for_number(parsed) or "").lower()
            except Exception:
                region_code = ""
        tc_region = region_code or "eg"
        links = {
            "Google": f"https://www.google.com/search?q={q}",
            "Bing": f"https://www.bing.com/search?q={q}",
            "DuckDuckGo": f"https://duckduckgo.com/?q={q}",
            "Facebook": f"https://www.facebook.com/search/top?q={q}",
            "Truecaller": f"https://www.truecaller.com/search/{tc_region}/{digits}",
            "Pastebin (via Google)": f"https://www.google.com/search?q=site:pastebin.com+{q}",
            "LinkedIn (via Google)": f"https://www.google.com/search?q=site:linkedin.com+{q}",
        }
        if digits:
            links["WhatsApp"] = f"https://wa.me/{digits}"
            links["Telegram"] = f"https://t.me/+{digits}"
        return [{
            "source": "OSINT Footprint",
            "url": links["Google"],
            "title": f"Investigation pivots — {len(links)} ready-to-search links",
            "description": ("Manual pivots for this number: " + ", ".join(links.keys())),
            "status": "found", "verification": "manual_pivot", "category": "footprint",
            "confidence": 25, "raw_data": {"primary_variant": primary, "links": links},
        }]

    def _ip(self, ip: str, limit: int) -> list[dict]:
        return self._gather([
            lambda: self._ipapi(ip),
            lambda: self._ripestat_ip(ip),
            lambda: self._shodan_internetdb(ip),
            lambda: self._reverse_dns(ip),
            lambda: self._rdap_ip(ip),
            lambda: self._ipinfo(ip),
            lambda: self._ipwhois(ip),
            lambda: self._otx_ip(ip),
            lambda: self._dshield_ip(ip),
            lambda: self._greynoise_ip(ip),
            lambda: self._onionoo_tor(ip),
            lambda: self._ipapi_co(ip),
        ], limit * 3)

    def _person(self, name: str, limit: int) -> list[dict]:
        from core.collectors.free_collectors import MassiveFreeCollectors

        return self._gather([
            lambda: self._wikidata(name),
            lambda: self._wikipedia_summary(name),
            lambda: self._orcid_search(name),
            lambda: self._fec_candidate(name),
            lambda: self._sanctions(name),
            lambda: self._gdelt(name),
            lambda: self._normalize(self._safe_async(MassiveFreeCollectors().search_reddit(name)), "Reddit", "social"),
            lambda: self._lemmy_search(name),
            lambda: self._openlibrary_authors(name),
            lambda: self._bluesky_search(name),
            lambda: self._openalex_authors(name),
            lambda: self._musicbrainz(name),
            lambda: self._semantic_scholar(name),
            lambda: self._name_demographics(name),
            lambda: self._thesportsdb(name),
            lambda: self._itunes_search(name, "music", "Apple Music (artist)"),
            lambda: self._itunes_search(name, "podcast", "Apple Podcasts"),
            lambda: self._duckduckgo_instant(name),
            lambda: self._wikimedia_commons(name),
            lambda: self._wikiquote(name),
        ], limit * 3)

    def _name_demographics(self, name: str) -> list[dict]:
        """Genderize / Agify / Nationalize — keyless statistical name demographics
        (gender, est. age, likely nationalities from millions of records)."""
        parts = (name or "").strip().split()
        first = parts[0] if parts else ""
        if len(first) < 2 or not first.isalpha():
            return []
        import urllib.parse as _up
        hdr = {"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"}
        fn = _up.quote(first)

        def _j(url):
            try:
                r = httpx.get(url, timeout=_TIMEOUT, headers=hdr)
                return r.json() if r.status_code == 200 else {}
            except Exception:
                return {}

        g = _j(f"https://api.genderize.io?name={fn}")
        if not g or not g.get("gender") or (g.get("count", 0) or 0) < 50:
            return []
        a = _j(f"https://api.agify.io?name={fn}")
        n = _j(f"https://api.nationalize.io?name={fn}")
        countries = ", ".join(
            f"{c.get('country_id')} {int((c.get('probability') or 0) * 100)}%"
            for c in ((n or {}).get("country") or [])[:3])
        return [{
            "source": "Name Demographics",
            "url": "",
            "title": f"Name profile: {first} — likely {g.get('gender')}"
                     + (f", ~{a.get('age')}y" if a and a.get("age") else ""),
            "description": (f"Statistical (genderize/agify/nationalize): gender {g.get('gender')} "
                            f"({int((g.get('probability') or 0) * 100)}% over {g.get('count')} records)"
                            + (f"; est. age {a.get('age')}" if a and a.get("age") else "")
                            + (f"; top nationalities: {countries}" if countries else "")),
            "status": "found",
            "verification": "statistical",
            "category": "demographics",
            "raw_data": {"first_name": first, "gender": g.get("gender"),
                         "gender_probability": g.get("probability"),
                         "age": (a or {}).get("age"),
                         "nationalities": ((n or {}).get("country") or [])[:5]},
        }]

    def _thesportsdb(self, name: str) -> list[dict]:
        """TheSportsDB — keyless athlete search (sport, team, nationality)."""
        import urllib.parse as _up
        try:
            r = httpx.get(
                f"https://www.thesportsdb.com/api/v1/json/3/searchplayers.php?p={_up.quote(name)}",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"})
            if r.status_code != 200:
                return []
            out = []
            for p in ((r.json() or {}).get("player") or [])[:5]:
                nm = p.get("strPlayer")
                if not nm:
                    continue
                desc = " · ".join(x for x in (p.get("strSport"), p.get("strTeam"),
                                              p.get("strNationality"), p.get("strPosition")) if x)
                out.append({
                    "source": "TheSportsDB",
                    "url": p.get("strThumb") or "",
                    "title": f"Athlete: {nm}",
                    "description": desc,
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "person",
                    "raw_data": {"sport": p.get("strSport"), "team": p.get("strTeam"),
                                 "nationality": p.get("strNationality"), "born": p.get("dateBorn")},
                })
            return out
        except Exception as exc:
            logger.debug("thesportsdb_failed error=%s", exc)
            return []

    def _musicbrainz(self, query: str) -> list[dict]:
        """MusicBrainz — keyless artist/person search (musicians, bands, labels)."""
        import urllib.parse as _up
        try:
            resp = httpx.get(
                f"https://musicbrainz.org/ws/2/artist?query={_up.quote(query)}&fmt=json&limit=5",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"})
            if resp.status_code != 200:
                return []
            out = []
            for a in ((resp.json() or {}).get("artists") or [])[:5]:
                if int(a.get("score", 0) or 0) < 70 or not a.get("name"):
                    continue
                area = (a.get("area") or {}).get("name", "")
                out.append({
                    "source": "MusicBrainz",
                    "url": f"https://musicbrainz.org/artist/{a.get('id', '')}",
                    "title": f"MusicBrainz: {a['name']}" + (f" ({a.get('type')})" if a.get("type") else ""),
                    "description": (a.get("type", "artist") or "artist")
                                   + (f" · {a.get('country')}" if a.get("country") else "")
                                   + (f" · {area}" if area else "")
                                   + (f" · {a.get('disambiguation')}" if a.get("disambiguation") else ""),
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "person" if a.get("type") == "Person" else "entity",
                    "raw_data": {"mbid": a.get("id"), "type": a.get("type"),
                                 "country": a.get("country"), "area": area, "score": a.get("score")},
                })
            return out
        except Exception as exc:
            logger.debug("musicbrainz_failed error=%s", exc)
            return []

    def _semantic_scholar(self, query: str) -> list[dict]:
        """Semantic Scholar — keyless academic author search (researchers)."""
        import urllib.parse as _up
        try:
            resp = httpx.get(
                "https://api.semanticscholar.org/graph/v1/author/search"
                f"?query={_up.quote(query)}&fields=name,affiliations,paperCount,hIndex,url&limit=5",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"})
            if resp.status_code != 200:
                return []
            out = []
            for a in ((resp.json() or {}).get("data") or [])[:5]:
                if not a.get("name"):
                    continue
                affs = ", ".join(a.get("affiliations") or [])
                out.append({
                    "source": "Semantic Scholar",
                    "url": a.get("url") or f"https://www.semanticscholar.org/author/{a.get('authorId', '')}",
                    "title": f"Semantic Scholar: {a['name']}",
                    "description": f"{a.get('paperCount', 0)} papers · h-index {a.get('hIndex', 0)}"
                                   + (f" · {affs}" if affs else ""),
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "person",
                    "raw_data": {"author_id": a.get("authorId"), "papers": a.get("paperCount"),
                                 "h_index": a.get("hIndex"), "affiliations": a.get("affiliations")},
                })
            return out
        except Exception as exc:
            logger.debug("semantic_scholar_failed error=%s", exc)
            return []

    def _wikipedia_summary(self, name: str) -> list[dict]:
        """Wikipedia REST summary — keyless. Returns a one-paragraph intro for
        a named entity (person, org, place). Complements Wikidata structured data."""
        import urllib.parse as _up
        slug = _up.quote(name.replace(" ", "_"))
        try:
            resp = httpx.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint) python-httpx"},
            )
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            title = d.get("title", name)
            extract = (d.get("extract") or "").strip()
            if not extract:
                return []
            desc = d.get("description", "")
            thumbnail = (d.get("thumbnail") or {}).get("source", "")
            return [{
                "source": "Wikipedia",
                "url": d.get("content_urls", {}).get("desktop", {}).get("page", f"https://en.wikipedia.org/wiki/{slug}"),
                "title": f"Wikipedia: {title}",
                "description": f"{desc + ' — ' if desc else ''}{extract[:280]}",
                "status": "found",
                "verification": "verified",
                "category": "entity",
                "confidence": 85,
                "raw_data": {"title": title, "description": desc,
                             "extract": extract, "thumbnail": thumbnail},
            }]
        except Exception as exc:
            logger.debug("wikipedia_summary_failed error=%s", exc)
            return []

    def _orcid_search(self, name: str) -> list[dict]:
        """ORCID — free, keyless researcher registry. Finds academic researchers
        by name and surfaces their ORCID iD, a globally unique researcher identifier."""
        import urllib.parse as _up
        parts = name.strip().split()
        if len(parts) < 2:
            return []
        family = parts[-1]
        given = parts[0]
        try:
            # Build the query with proper ORCID Lucene syntax — do NOT use
            # quote() on the whole string because it encodes the '+' operator.
            query = f"family-name:{_up.quote(family)}+given-names:{_up.quote(given)}"
            resp = httpx.get(
                f"https://pub.orcid.org/v3.0/search?q={query}&rows=5",
                timeout=_TIMEOUT,
                headers={"Accept": "application/json",
                         "User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"},
            )
            if resp.status_code != 200:
                return []
            items = (resp.json() or {}).get("result", []) or []
            out = []
            for item in items[:5]:
                oid = ((item.get("orcid-identifier") or {}).get("path") or "").strip()
                if not oid:
                    continue
                out.append({
                    "source": "ORCID",
                    "url": f"https://orcid.org/{oid}",
                    "title": f"ORCID researcher: {name} ({oid})",
                    "description": f"Academic researcher iD — unique, persistent identifier for {name}.",
                    "status": "found",
                    "verification": "verified",
                    "category": "entity",
                    "raw_data": {"orcid_id": oid},
                })
            return out
        except Exception as exc:
            logger.debug("orcid_search_failed error=%s", exc)
            return []

    def _fec_candidate(self, name: str) -> list[dict]:
        """FEC (US Federal Election Commission) — free, keyless DEMO_KEY.
        Finds US political candidates / campaign finance records by name."""
        import urllib.parse as _up
        try:
            resp = httpx.get(
                f"https://api.open.fec.gov/v1/candidates/?name={_up.quote(name)}&api_key=DEMO_KEY&per_page=5",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"},
            )
            if resp.status_code != 200:
                return []
            results = ((resp.json() or {}).get("results") or [])
            out = []
            for c in results[:5]:
                cname = c.get("name", "").title()
                party = c.get("party_full", c.get("party", ""))
                state = c.get("state")
                office = c.get("office_full", c.get("office", ""))
                cid = c.get("candidate_id", "")
                desc_parts = [x for x in [party, office, state] if x]
                out.append({
                    "source": "FEC (US Elections)",
                    "url": f"https://www.fec.gov/data/candidate/{cid}/" if cid else "https://www.fec.gov/",
                    "title": f"FEC candidate: {cname}",
                    "description": " | ".join(desc_parts) if desc_parts else "US political candidate record.",
                    "status": "found",
                    "verification": "verified",
                    "category": "entity",
                    "raw_data": {"candidate_id": cid, "party": party,
                                 "office": office, "state": state},
                })
            return out
        except Exception as exc:
            logger.debug("fec_candidate_failed error=%s", exc)
            return []

    def _sanctions(self, name: str) -> list[dict]:
        try:
            from core.engine.sanctions_index import SanctionsIndex

            return SanctionsIndex().screen(name)
        except Exception as exc:
            logger.debug("sanctions_failed error=%s", exc)
            return []

    def _wikidata(self, query: str) -> list[dict]:
        try:
            from core.collectors.wikidata_collector import WikidataCollector

            return WikidataCollector().search(query)
        except Exception as exc:
            logger.debug("wikidata_failed error=%s", exc)
            return []

    # ------------------------------------------------------------------ #
    # New keyless sources
    # ------------------------------------------------------------------ #
    def _hackertarget_hosts(self, domain: str) -> list[dict]:
        """HackerTarget hostsearch — free, keyless (rate-limited)."""
        try:
            url = f"https://api.hackertarget.com/hostsearch/?q={domain}"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200 or "error" in resp.text.lower() or "API count" in resp.text:
                return []
            results = []
            for line in resp.text.strip().splitlines()[:30]:
                if "," not in line:
                    continue
                host, ip = line.split(",", 1)
                results.append({
                    "source": "HackerTarget",
                    "url": f"https://{host.strip()}",
                    "title": host.strip(),
                    "description": f"Host {host.strip()} -> {ip.strip()}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "subdomain",
                })
            return results
        except Exception as exc:
            logger.debug("hackertarget_failed error=%s", exc)
            return []

    def _hackertarget_dns_all(self, domain: str) -> list[dict]:
        """HackerTarget DNS lookup — A, MX, NS, TXT, SOA in one keyless call.
        Complements the hostsearch and gives a complete DNS picture."""
        try:
            resp = httpx.get(
                f"https://api.hackertarget.com/dnslookup/?q={domain}",
                timeout=_TIMEOUT,
            )
            if resp.status_code != 200 or "error" in resp.text.lower() or "API count" in resp.text:
                return []
            lines = [ln.strip() for ln in resp.text.strip().splitlines() if ln.strip() and ":" in ln]
            if not lines:
                return []
            # Cluster by record type and extract values
            records: dict[str, list[str]] = {}
            for ln in lines[:40]:
                parts = ln.split(":", 1)
                if len(parts) == 2:
                    rtype = parts[0].strip().upper()
                    value = parts[1].strip()
                    if rtype and value:
                        records.setdefault(rtype, []).append(value)
            if not records:
                return []
            summary = " | ".join(
                f"{rt}: {', '.join(vals[:3])}" for rt, vals in sorted(records.items())
            )
            out = [{
                "source": "HackerTarget DNS",
                "url": f"https://hackertarget.com/dns-lookup/?q={domain}",
                "title": f"DNS records for {domain}",
                "description": summary[:300],
                "status": "found",
                "verification": "verified",
                "category": "dns",
                "raw_data": {"records": records},
            }]
            # Surface MX providers as individual results for pivot potential
            for mx in records.get("MX", [])[:3]:
                provider = mx.split()[-1].rstrip(".") if mx else ""
                if provider:
                    out.append({
                        "source": "HackerTarget DNS",
                        "url": f"https://{provider}",
                        "title": f"MX: {provider}",
                        "description": f"Mail exchange for {domain}: {provider}",
                        "status": "found",
                        "verification": "verified",
                        "category": "email",
                        "raw_data": {"mx_host": provider},
                    })
            return out
        except Exception as exc:
            logger.debug("hackertarget_dns_all_failed error=%s", exc)
            return []

    def _urlscan_search(self, domain: str) -> list[dict]:
        """URLScan.io search API — returns historical scans of a domain.
        Differs from _urlscan (which submits a fresh scan): this queries the
        existing scan history for threat intelligence and page metadata."""
        try:
            resp = httpx.get(
                f"https://urlscan.io/api/v1/search/?q=domain:{domain}&size=8",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"},
            )
            if resp.status_code != 200:
                return []
            results_raw = (resp.json() or {}).get("results", []) or []
            if not results_raw:
                return []
            verdicts = [r.get("verdicts", {}).get("overall", {}) for r in results_raw]
            malicious = sum(1 for v in verdicts if v.get("malicious"))
            total = len(results_raw)
            pages = list({r.get("page", {}).get("domain", "") for r in results_raw if r.get("page")})[:4]
            ips = list({r.get("page", {}).get("ip", "") for r in results_raw if r.get("page", {}).get("ip")})[:4]
            out = [{
                "source": "URLScan (history)",
                "url": f"https://urlscan.io/search/#domain:{domain}",
                "title": (f"⚠ {malicious}/{total} scans flagged malicious: {domain}"
                          if malicious else f"URLScan history: {total} scan(s) for {domain}"),
                "description": (
                    f"{total} historical scan(s) | Malicious: {malicious}"
                    + (f" | Pages: {', '.join(p for p in pages if p)}" if pages else "")
                    + (f" | IPs seen: {', '.join(i for i in ips if i)}" if ips else "")
                ),
                "status": "found",
                "verification": "verified",
                "category": "security" if malicious else "web",
                "raw_data": {"scans": total, "malicious": malicious, "ips": ips},
            }]
            return out
        except Exception as exc:
            logger.debug("urlscan_search_failed error=%s", exc)
            return []

    def _github_keys(self, username: str) -> list[dict]:
        """A user's public SSH keys (github.com/<u>.keys) — free, keyless,
        concrete. Useful for host correlation / key fingerprinting."""
        try:
            resp = httpx.get(f"https://github.com/{username}.keys", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            keys = [ln.strip() for ln in resp.text.splitlines() if ln.strip().startswith("ssh-")]
            if not keys:
                return []
            types = sorted({k.split()[0] for k in keys})
            return [{
                "source": "GitHub SSH Keys",
                "url": f"https://github.com/{username}.keys",
                "title": f"{len(keys)} public SSH key(s) for {username}",
                "description": f"Key types: {', '.join(types)} — usable for key fingerprinting.",
                "status": "found",
                "verification": "verified",
                "category": "identity",
                "raw_data": {"key_count": len(keys), "types": types,
                             "keys": [k[:48] + "…" for k in keys]},
            }]
        except Exception as exc:
            logger.debug("github_keys_failed error=%s", exc)
            return []

    def _github_gists(self, username: str) -> list[dict]:
        """A user's public gists — free, keyless (often contain code/secrets)."""
        try:
            resp = httpx.get(f"https://api.github.com/users/{username}/gists",
                             timeout=_TIMEOUT, headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200 or not isinstance(resp.json(), list):
                return []
            results = []
            for g in resp.json()[:8]:
                files = ", ".join((g.get("files") or {}).keys())
                results.append({
                    "source": "GitHub Gists",
                    "url": g.get("html_url", ""),
                    "title": f"Gist: {(g.get('description') or files or 'untitled')[:60]}",
                    "description": f"Files: {files} | updated {str(g.get('updated_at', ''))[:10]}",
                    "status": "found",
                    "verification": "verified",
                    "category": "code",
                })
            return results
        except Exception as exc:
            logger.debug("github_gists_failed error=%s", exc)
            return []

    def _github_orgs(self, username: str) -> list[dict]:
        """A user's public organization memberships — free, keyless."""
        try:
            resp = httpx.get(f"https://api.github.com/users/{username}/orgs",
                             timeout=_TIMEOUT, headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200 or not isinstance(resp.json(), list):
                return []
            orgs = [o.get("login", "") for o in resp.json() if o.get("login")]
            if not orgs:
                return []
            return [{
                "source": "GitHub Orgs",
                "url": f"https://github.com/{username}",
                "title": f"{username} is in {len(orgs)} GitHub org(s)",
                "description": "Organizations: " + ", ".join(orgs[:10]),
                "status": "found",
                "verification": "verified",
                "category": "organization",
                "raw_data": {"orgs": orgs},
            }]
        except Exception as exc:
            logger.debug("github_orgs_failed error=%s", exc)
            return []

    def _reddit_user(self, username: str) -> list[dict]:
        """Reddit user via the public RSS feed.

        Reddit's keyless `.json` endpoints now return HTTP 403, but the per-user
        Atom feed (`/user/<u>.rss`) is still served without auth — so we confirm
        the account and surface recent activity from there instead.
        """
        try:
            resp = httpx.get(
                f"https://www.reddit.com/user/{username}.rss",
                timeout=_TIMEOUT,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                                       "Chrome/120.0.0.0 Safari/537.36"},
            )
            if resp.status_code != 200 or "<feed" not in resp.text:
                return []
            import xml.etree.ElementTree as _ET
            try:
                root = _ET.fromstring(resp.text)
            except _ET.ParseError:
                return []
            ns = {"a": "http://www.w3.org/2005/Atom"}
            entries = root.findall("a:entry", ns)
            if not entries:
                return []
            latest = (entries[0].findtext("a:title", default="", namespaces=ns) or "").strip()
            desc = f"Active Reddit account — {len(entries)} recent item(s)."
            if latest:
                desc += f" Latest: {latest[:80]}"
            return [{
                "source": "Reddit",
                "url": f"https://www.reddit.com/user/{username}",
                "title": f"Reddit: u/{username}",
                "description": desc,
                "status": "found",
                "verification": "verified",
                "category": "social",
                "raw_data": {"recent_items": len(entries), "latest": latest},
            }]
        except Exception as exc:
            logger.debug("reddit_user_failed error=%s", exc)
            return []

    def _lemmy_search(self, query: str) -> list[dict]:
        """Lemmy (federated link aggregator) — free, keyless post search.

        Queries the lemmy.world instance, which federates content across the
        Lemmy network; helps cover social/forum discussion now that Reddit's
        keyless search is blocked.
        """
        try:
            import urllib.parse as _url
            url = ("https://lemmy.world/api/v3/search?"
                   f"q={_url.quote(query)}&type_=Posts&listing_type=All&limit=8&sort=TopAll")
            resp = httpx.get(url, timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint)"})
            if resp.status_code != 200:
                return []
            posts = (resp.json() or {}).get("posts", []) or []
            out = []
            for item in posts[:8]:
                post = item.get("post", {}) or {}
                counts = item.get("counts", {}) or {}
                community = (item.get("community", {}) or {}).get("name", "")
                name = (post.get("name") or "").strip()
                if not name:
                    continue
                out.append({
                    "source": "Lemmy",
                    "url": post.get("ap_id") or post.get("url") or "",
                    "title": name[:120],
                    "description": f"Lemmy post in c/{community} · score {counts.get('score', 0)} · "
                                   f"{counts.get('comments', 0)} comments",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "social",
                    "raw_data": {"community": community, "score": counts.get("score"),
                                 "comments": counts.get("comments")},
                })
            return out
        except Exception as exc:
            logger.debug("lemmy_failed error=%s", exc)
            return []

    def _hn_user(self, username: str) -> list[dict]:
        """Hacker News user — free, keyless (Firebase): karma, created, about."""
        try:
            resp = httpx.get(f"https://hacker-news.firebaseio.com/v0/user/{username}.json",
                             timeout=_TIMEOUT)
            if resp.status_code != 200 or not resp.json():
                return []
            d = resp.json()
            import datetime as _dt
            created = d.get("created")
            created_str = (_dt.datetime.fromtimestamp(created, _dt.timezone.utc).date().isoformat()
                           if created else "?")
            return [{
                "source": "Hacker News",
                "url": f"https://news.ycombinator.com/user?id={d.get('id')}",
                "title": f"HN user: {d.get('id')}",
                "description": f"Karma: {d.get('karma', 0)} | Created: {created_str} | "
                               f"Submissions: {len(d.get('submitted', []) or [])}",
                "status": "found",
                "verification": "verified",
                "category": "social",
                "raw_data": {"karma": d.get("karma"), "created": created_str,
                             "about": (d.get("about") or "")[:200]},
            }]
        except Exception as exc:
            logger.debug("hn_user_failed error=%s", exc)
            return []

    def _mastodon_lookup(self, username: str) -> list[dict]:
        """Mastodon (mastodon.social) account lookup — free, keyless."""
        try:
            resp = httpx.get(f"https://mastodon.social/api/v1/accounts/lookup?acct={username}",
                             timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            d = resp.json()
            if not d.get("username"):
                return []
            return [{
                "source": "Mastodon",
                "url": d.get("url", ""),
                "title": f"Mastodon: @{d.get('username')} ({d.get('display_name', '')})",
                "description": f"Followers: {d.get('followers_count', 0)} | "
                               f"Posts: {d.get('statuses_count', 0)} | "
                               f"Created: {str(d.get('created_at', ''))[:10]}",
                "status": "found",
                "verification": "verified",
                "category": "social",
                "raw_data": {"followers": d.get("followers_count"),
                             "following": d.get("following_count"),
                             "bio": (d.get("note") or "")[:200]},
            }]
        except Exception as exc:
            logger.debug("mastodon_lookup_failed error=%s", exc)
            return []

    def _rdap_ip(self, ip: str) -> list[dict]:
        """RDAP for an IP — free, keyless: network range, owner, abuse contact."""
        try:
            resp = httpx.get(f"https://rdap.org/ip/{ip}", timeout=_TIMEOUT, follow_redirects=True)
            if resp.status_code != 200:
                return []
            d = resp.json()
            abuse = ""
            for ent in d.get("entities", []) or []:
                if "abuse" in (ent.get("roles") or []):
                    abuse = ent.get("handle", "")
            return [{
                "source": "RDAP (IP)",
                "url": "",
                "title": f"Network: {d.get('name', d.get('handle', ip))}",
                "description": f"Range: {d.get('startAddress', '?')}-{d.get('endAddress', '?')} | "
                               f"Country: {d.get('country', '?')} | Abuse: {abuse or '?'}",
                "status": "found",
                "verification": "verified",
                "category": "infrastructure",
                "raw_data": {"handle": d.get("handle"), "name": d.get("name"),
                             "country": d.get("country"), "abuse": abuse},
            }]
        except Exception as exc:
            logger.debug("rdap_ip_failed error=%s", exc)
            return []

    def _github_profile(self, username: str) -> list[dict]:
        """GitHub full public profile — concrete real intel (name, company,
        location, blog, email, dates), keyless."""
        try:
            resp = httpx.get(f"https://api.github.com/users/{username}", timeout=_TIMEOUT,
                             headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200:
                return []
            u = resp.json()
            if not u.get("login"):
                return []
            facts = {k: u.get(k) for k in
                     ("name", "company", "location", "blog", "email", "bio",
                      "twitter_username", "followers", "public_repos", "created_at") if u.get(k)}
            desc = " | ".join(f"{k}: {v}" for k, v in facts.items() if k != "bio")
            return [{
                "source": "GitHub Profile",
                "url": u.get("html_url", ""),
                "title": f"GitHub: {u.get('login')}" + (f" ({u.get('name')})" if u.get('name') else ""),
                "description": desc or "Public GitHub profile.",
                "status": "found",
                "verification": "verified",
                "category": "identity",
                "raw_data": facts,
            }]
        except Exception as exc:
            logger.debug("github_profile_failed error=%s", exc)
            return []

    def _github_commit_emails(self, username: str) -> list[dict]:
        """Extract a developer's real email(s) from their public push events —
        a classic, concrete OSINT pivot. Keyless."""
        try:
            resp = httpx.get(f"https://api.github.com/users/{username}/events/public",
                             timeout=_TIMEOUT, headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200 or not isinstance(resp.json(), list):
                return []
            emails: dict[str, str] = {}
            for ev in resp.json():
                if ev.get("type") != "PushEvent":
                    continue
                for c in (ev.get("payload", {}) or {}).get("commits", []) or []:
                    author = c.get("author", {}) or {}
                    em = (author.get("email") or "").strip().lower()
                    if em and em not in emails:
                        emails[em] = author.get("name", "")
            if not emails:
                return []
            real = [e for e in emails if not e.endswith("@users.noreply.github.com")]
            return [{
                "source": "GitHub Commit Emails",
                "url": f"https://github.com/{username}",
                "title": f"{len(emails)} email(s) from {username}'s public commits",
                "description": "Discovered: " + ", ".join(list(emails)[:8])
                               + (" (incl. real addresses)" if real else " (noreply only)"),
                "status": "found",
                "verification": "verified",
                "category": "contact",
                "raw_data": {"emails": emails, "real_emails": real},
            }]
        except Exception as exc:
            logger.debug("github_commit_emails_failed error=%s", exc)
            return []

    def _gleif_company(self, query: str) -> list[dict]:
        """GLEIF — free, keyless legal-entity (LEI) data: official company
        name, address and registration."""
        try:
            url = (f"https://api.gleif.org/api/v1/lei-records?"
                   f"filter[entity.legalName]={query.replace(' ', '%20')}&page[size]=5")
            resp = httpx.get(url, timeout=_TIMEOUT,
                             headers={"Accept": "application/vnd.api+json"})
            if resp.status_code != 200:
                return []
            results = []
            for rec in resp.json().get("data", [])[:5]:
                attr = rec.get("attributes", {})
                ent = attr.get("entity", {})
                addr = ent.get("legalAddress", {})
                results.append({
                    "source": "GLEIF",
                    "url": f"https://search.gleif.org/#/record/{rec.get('id', '')}",
                    "title": f"{(ent.get('legalName', {}) or {}).get('name', '')} (LEI {rec.get('id', '')})",
                    "description": f"{', '.join(filter(None, addr.get('addressLines', []) or []))}, "
                                   f"{addr.get('city', '')} {addr.get('country', '')} | "
                                   f"Status: {(attr.get('registration', {}) or {}).get('status', '?')}",
                    "status": "found",
                    "verification": "verified",
                    "category": "organization",
                })
            return results
        except Exception as exc:
            logger.debug("gleif_failed error=%s", exc)
            return []

    def _reverse_dns(self, ip: str) -> list[dict]:
        """Reverse DNS (PTR) via Google DoH — the real hostname behind an IP."""
        import ipaddress

        try:
            ptr = ipaddress.ip_address(ip).reverse_pointer
        except ValueError:
            return []
        try:
            resp = httpx.get(f"https://dns.google/resolve?name={ptr}&type=PTR", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            out = []
            for ans in resp.json().get("Answer", [])[:5]:
                host = str(ans.get("data", "")).rstrip(".")
                if host:
                    out.append({
                        "source": "Reverse DNS",
                        "url": "",
                        "title": f"PTR: {host}",
                        "description": f"{ip} resolves back to {host}",
                        "status": "found",
                        "verification": "verified",
                        "category": "dns",
                    })
            return out
        except Exception as exc:
            logger.debug("reverse_dns_failed error=%s", exc)
            return []

    def _crossref(self, query: str) -> list[dict]:
        """Crossref — free, keyless scholarly works (title, authors, DOI, year)."""
        try:
            url = f"https://api.crossref.org/works?query={query.replace(' ', '+')}&rows=5"
            resp = httpx.get(url, timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/1.0"})
            if resp.status_code != 200:
                return []
            results = []
            for it in resp.json().get("message", {}).get("items", [])[:5]:
                title = (it.get("title") or [""])[0]
                authors = [f"{a.get('given', '')} {a.get('family', '')}".strip()
                           for a in (it.get("author") or [])][:4]
                year = ((it.get("published", {}) or {}).get("date-parts", [[None]]) or [[None]])[0][0]
                results.append({
                    "source": "Crossref",
                    "url": it.get("URL", ""),
                    "title": (title or "untitled")[:120],
                    "description": f"{year or '?'} | {', '.join(a for a in authors if a)} | "
                                   f"DOI: {it.get('DOI', '?')}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "scholarly",
                })
            return results
        except Exception as exc:
            logger.debug("crossref_failed error=%s", exc)
            return []

    def _gitlab_projects(self, query: str) -> list[dict]:
        """GitLab — free, keyless public project search."""
        try:
            url = f"https://gitlab.com/api/v4/projects?search={query}&per_page=5&order_by=star_count"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200 or not isinstance(resp.json(), list):
                return []
            results = []
            for p in resp.json()[:5]:
                results.append({
                    "source": "GitLab Projects",
                    "url": p.get("web_url", ""),
                    "title": p.get("name_with_namespace", p.get("name", "")),
                    "description": (p.get("description") or "")[:140]
                                   + f" | ★{p.get('star_count', 0)}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "code",
                })
            return results
        except Exception as exc:
            logger.debug("gitlab_projects_failed error=%s", exc)
            return []

    def _chesscom(self, username: str) -> list[dict]:
        """Chess.com — free, keyless public player profile."""
        try:
            resp = httpx.get(f"https://api.chess.com/pub/player/{username}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/1.0"})
            if resp.status_code != 200:
                return []
            d = resp.json()
            if not d.get("username"):
                return []
            import datetime as _dt
            joined = d.get("joined")
            joined_str = (_dt.datetime.fromtimestamp(joined, _dt.timezone.utc).date().isoformat()
                          if joined else "?")
            return [{
                "source": "Chess.com",
                "url": d.get("url", ""),
                "title": f"Chess.com: {d.get('username')}" + (f" ({d.get('name')})" if d.get('name') else ""),
                "description": f"Country: {str(d.get('country', '')).split('/')[-1]} | "
                               f"Followers: {d.get('followers', 0)} | Joined: {joined_str}",
                "status": "found",
                "verification": "verified",
                "category": "social",
                "raw_data": {"name": d.get("name"), "followers": d.get("followers"),
                             "joined": joined_str, "league": d.get("league")},
            }]
        except Exception as exc:
            logger.debug("chesscom_failed error=%s", exc)
            return []

    def _ipinfo(self, ip: str) -> list[dict]:
        """ipinfo.io (keyless lite) — geo, org/ASN, hostname for an IP."""
        try:
            resp = httpx.get(f"https://ipinfo.io/{ip}/json", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            d = resp.json()
            if d.get("error") or not d.get("ip"):
                return []
            loc = ", ".join(x for x in (d.get("city"), d.get("region"), d.get("country")) if x)
            return [{
                "source": "ipinfo",
                "url": "",
                "title": f"{ip} — {loc or 'location'}",
                "description": f"Org: {d.get('org', '?')} | Hostname: {d.get('hostname', '?')} | "
                               f"Loc: {d.get('loc', '?')}",
                "status": "found",
                "verification": "verified",
                "category": "infrastructure",
                "raw_data": {"org": d.get("org"), "hostname": d.get("hostname"),
                             "loc": d.get("loc"), "postal": d.get("postal"),
                             "timezone": d.get("timezone")},
            }]
        except Exception as exc:
            logger.debug("ipinfo_failed error=%s", exc)
            return []

    def _openalex(self, query: str) -> list[dict]:
        """OpenAlex — free, keyless scholarly works (authors, institutions)."""
        try:
            url = f"https://api.openalex.org/works?search={query.replace(' ', '%20')}&per_page=6"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            results = []
            for w in resp.json().get("results", [])[:6]:
                authors = [a.get("author", {}).get("display_name", "")
                           for a in (w.get("authorships") or [])][:4]
                results.append({
                    "source": "OpenAlex",
                    "url": (w.get("primary_location", {}) or {}).get("landing_page_url")
                           or w.get("id", ""),
                    "title": (w.get("title") or "untitled")[:120],
                    "description": f"{w.get('publication_year', '?')} | "
                                   f"Authors: {', '.join(a for a in authors if a)} | "
                                   f"Cited: {w.get('cited_by_count', 0)}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "scholarly",
                })
            return results
        except Exception as exc:
            logger.debug("openalex_failed error=%s", exc)
            return []

    def _gravatar_profile(self, email: str) -> list[dict]:
        """Gravatar profile JSON — free, keyless: public profile + linked
        accounts/urls tied to an email's md5 hash."""
        import hashlib

        try:
            h = hashlib.md5(email.strip().lower().encode()).hexdigest()
            resp = httpx.get(f"https://en.gravatar.com/{h}.json", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT"})
            if resp.status_code != 200:
                return []
            entry = (resp.json().get("entry") or [{}])[0]
            accounts = [a.get("shortname") or a.get("domain") for a in entry.get("accounts", []) or []]
            name = (entry.get("displayName") or
                    (entry.get("name", {}) or {}).get("formatted", ""))
            return [{
                "source": "Gravatar",
                "url": entry.get("profileUrl", f"https://en.gravatar.com/{h}"),
                "title": f"Gravatar profile: {name or email}",
                "description": "Linked accounts: " + (", ".join(a for a in accounts if a) or "none"),
                "status": "found",
                "verification": "verified",
                "category": "identity",
                "raw_data": {"name": name, "accounts": accounts,
                             "location": entry.get("currentLocation", "")},
            }]
        except Exception as exc:
            logger.debug("gravatar_profile_failed error=%s", exc)
            return []

    def _gitlab_user(self, username: str) -> list[dict]:
        """GitLab — free, keyless public user lookup."""
        try:
            resp = httpx.get(f"https://gitlab.com/api/v4/users?username={username}", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            results = []
            for u in resp.json()[:5]:
                results.append({
                    "source": "GitLab",
                    "url": u.get("web_url", ""),
                    "title": f"GitLab user: {u.get('username', '')}",
                    "description": f"{u.get('name', '')} | ID: {u.get('id', '')}",
                    "status": "found",
                    "verification": "candidate_review",
                    "category": "social_candidate",
                })
            return results
        except Exception as exc:
            logger.debug("gitlab_user_failed error=%s", exc)
            return []

    def _certspotter(self, domain: str) -> list[dict]:
        """certSpotter — free, keyless: subdomains from issued certificates."""
        try:
            url = (f"https://api.certspotter.com/v1/issuances?domain={domain}"
                   "&include_subdomains=true&expand=dns_names")
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            seen: set[str] = set()
            results = []
            for issuance in resp.json()[:40]:
                for name in issuance.get("dns_names", []) or []:
                    name = name.lstrip("*.")
                    if name and name not in seen:
                        seen.add(name)
                        results.append({
                            "source": "certSpotter",
                            "url": f"https://{name}",
                            "title": name,
                            "description": f"Subdomain of {domain} from certificate transparency",
                            "status": "found",
                            "verification": "verified",
                            "category": "subdomain",
                        })
            return results[:30]
        except Exception as exc:
            logger.debug("certspotter_failed error=%s", exc)
            return []

    def _keybase(self, username: str) -> list[dict]:
        """Keybase — free, keyless: a username's cryptographically-linked
        social proofs and accounts (excellent identity correlation)."""
        try:
            url = f"https://keybase.io/_/api/1.0/user/lookup.json?usernames={username}"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            them = resp.json().get("them") or []
            if not them or not them[0]:
                return []
            user = them[0]
            proofs = (user.get("proofs_summary", {}) or {}).get("all", []) or []
            linked = [f"{p.get('proof_type')}:{p.get('nametag')}" for p in proofs]
            full_name = (user.get("profile", {}) or {}).get("full_name", "")
            return [{
                "source": "Keybase",
                "url": f"https://keybase.io/{username}",
                "title": f"Keybase: {username}" + (f" ({full_name})" if full_name else ""),
                "description": "Linked accounts: " + (", ".join(linked[:10]) or "none"),
                "status": "found",
                "verification": "verified",
                "category": "identity",
                "raw_data": {"linked_accounts": linked, "full_name": full_name},
            }]
        except Exception as exc:
            logger.debug("keybase_failed error=%s", exc)
            return []

    def _stackexchange(self, username: str) -> list[dict]:
        """StackExchange — free, keyless user search across Stack Overflow."""
        try:
            url = (f"https://api.stackexchange.com/2.3/users?inname={username}"
                   "&site=stackoverflow&pagesize=5&order=desc&sort=reputation")
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            results = []
            for u in resp.json().get("items", [])[:5]:
                results.append({
                    "source": "StackOverflow",
                    "url": u.get("link", ""),
                    "title": f"SO user: {u.get('display_name', '')}",
                    "description": f"Reputation: {u.get('reputation', 0)} | "
                                   f"ID: {u.get('user_id', '')}",
                    "status": "found",
                    "verification": "candidate_review",
                    "category": "social_candidate",
                })
            return results
        except Exception as exc:
            logger.debug("stackexchange_failed error=%s", exc)
            return []

    def _npm_author(self, username: str) -> list[dict]:
        """npm registry — free, keyless: packages authored by a username."""
        try:
            url = f"https://registry.npmjs.org/-/v1/search?text=author:{username}&size=5"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            results = []
            for obj in resp.json().get("objects", [])[:5]:
                pkg = obj.get("package", {})
                results.append({
                    "source": "npm",
                    "url": (pkg.get("links", {}) or {}).get("npm", ""),
                    "title": f"npm package: {pkg.get('name', '')}",
                    "description": (pkg.get("description") or "")[:140],
                    "status": "found",
                    "verification": "candidate_review",
                    "category": "code",
                })
            return results
        except Exception as exc:
            logger.debug("npm_author_failed error=%s", exc)
            return []

    def _wayback_available(self, domain: str) -> list[dict]:
        """Wayback availability — free, keyless: the closest archived snapshot."""
        try:
            resp = httpx.get(f"http://archive.org/wayback/available?url={domain}", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            snap = (resp.json().get("archived_snapshots", {}) or {}).get("closest", {})
            if not snap or not snap.get("url"):
                return []
            return [{
                "source": "Wayback Machine",
                "url": snap.get("url", ""),
                "title": f"Archived snapshot ({str(snap.get('timestamp', ''))[:8]})",
                "description": f"Closest capture of {domain} | HTTP {snap.get('status', '?')}",
                "status": "found",
                "verification": "verified",
                "category": "archive",
            }]
        except Exception as exc:
            logger.debug("wayback_available_failed error=%s", exc)
            return []

    def _github_user_search(self, query: str) -> list[dict]:
        """GitHub user search — keyless public API (rate-limited)."""
        try:
            url = f"https://api.github.com/search/users?q={query}&per_page=5"
            resp = httpx.get(url, timeout=_TIMEOUT, headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200:
                return []
            results = []
            for item in resp.json().get("items", [])[:5]:
                login = item.get("login", "")
                results.append({
                    "source": "GitHub Users",
                    "url": item.get("html_url", ""),
                    "title": f"GitHub user: {login}",
                    "description": f"Public GitHub account matching '{query}'.",
                    "status": "found",
                    "verification": "candidate_review",
                    "category": "social_candidate",
                    "platform": "GitHub",
                })
            return results
        except Exception as exc:
            logger.debug("github_user_search_failed error=%s", exc)
            return []

    def _urlscan(self, domain: str) -> list[dict]:
        """URLScan.io public search — real scanned pages for a domain (keyless)."""
        try:
            url = f"https://urlscan.io/api/v1/search/?q=domain:{domain}&size=10"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            results = []
            for item in resp.json().get("results", [])[:10]:
                page = item.get("page", {})
                task = item.get("task", {})
                results.append({
                    "source": "URLScan.io",
                    "url": page.get("url") or task.get("url", ""),
                    "title": page.get("url") or page.get("domain", domain),
                    "description": f"Scanned {task.get('time', '')} | server: {page.get('server', '?')} "
                                   f"| IP: {page.get('ip', '?')}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "infrastructure",
                })
            return results
        except Exception as exc:
            logger.debug("urlscan_failed error=%s", exc)
            return []

    def _hackernews(self, query: str) -> list[dict]:
        """Hacker News (Algolia) search — real story/comment mentions (keyless)."""
        try:
            url = f"https://hn.algolia.com/api/v1/search?query={query}&tags=story&hitsPerPage=8"
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            results = []
            for hit in resp.json().get("hits", [])[:8]:
                oid = hit.get("objectID", "")
                results.append({
                    "source": "Hacker News",
                    "url": hit.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                    "title": hit.get("title") or hit.get("story_title") or "HN item",
                    "description": f"by {hit.get('author', '?')} | {hit.get('points', 0)} points "
                                   f"| {hit.get('num_comments', 0)} comments",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "web_result",
                })
            return results
        except Exception as exc:
            logger.debug("hackernews_failed error=%s", exc)
            return []

    def _ipapi(self, ip: str) -> list[dict]:
        """ip-api.com — free keyless IP geolocation, ISP, ASN, org."""
        try:
            url = (f"http://ip-api.com/json/{ip}"
                   "?fields=status,country,regionName,city,isp,org,as,lat,lon,reverse,proxy,hosting")
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            d = resp.json()
            if d.get("status") != "success":
                return []
            loc = ", ".join(x for x in (d.get("city"), d.get("regionName"), d.get("country")) if x)
            flags = []
            if d.get("proxy"):
                flags.append("proxy/VPN")
            if d.get("hosting"):
                flags.append("hosting/datacenter")
            return [{
                "source": "ip-api",
                "url": "",
                "title": f"{ip} — {loc or 'location'}",
                "description": f"ISP: {d.get('isp', '?')} | Org: {d.get('org', '?')} | "
                               f"{d.get('as', '?')}" + (f" | {', '.join(flags)}" if flags else ""),
                "status": "found",
                "verification": "verified",
                "category": "infrastructure",
                "raw_data": {"lat": d.get("lat"), "lon": d.get("lon"), "asn": d.get("as"),
                             "isp": d.get("isp"), "org": d.get("org"), "reverse": d.get("reverse"),
                             "proxy": d.get("proxy"), "hosting": d.get("hosting")},
            }]
        except Exception as exc:
            logger.debug("ipapi_failed error=%s", exc)
            return []

    def _ripestat_ip(self, ip: str) -> list[dict]:
        """RIPEstat (RIPE NCC) — free, keyless ASN / prefix data for an IP.

        Replaced BGPView, whose api.bgpview.io endpoint became unreachable.
        RIPEstat is the authoritative, reliable keyless alternative.
        """
        try:
            resp = httpx.get(
                f"https://stat.ripe.net/data/prefix-overview/data.json?resource={ip}",
                timeout=_TIMEOUT,
            )
            if resp.status_code != 200:
                return []
            data = resp.json().get("data", {}) or {}
            asns = data.get("asns", []) or []
            if not asns:
                return []
            a = asns[0]
            asn_num = a.get("asn", "?")
            holder = (a.get("holder") or "").strip()
            prefix = data.get("resource", ip)
            return [{
                "source": "RIPEstat",
                "url": f"https://stat.ripe.net/app/launchpad/S1_{ip}",
                "title": f"AS{asn_num} {holder}".strip(),
                "description": f"Prefix: {prefix} | Holder: {holder or '?'} | ASN: AS{asn_num}",
                "status": "found",
                "verification": "verified",
                "category": "infrastructure",
                "raw_data": {"prefix": prefix, "asn": asn_num, "holder": holder},
            }]
        except Exception as exc:
            logger.debug("ripestat_failed error=%s", exc)
            return []

    def _shodan_internetdb(self, ip: str) -> list[dict]:
        """Shodan InternetDB — FREE, keyless: open ports, CPEs, hostnames,
        tags and known CVEs for an IP."""
        try:
            resp = httpx.get(f"https://internetdb.shodan.io/{ip}", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            d = resp.json()
            ports = d.get("ports", []) or []
            vulns = d.get("vulns", []) or []
            hostnames = d.get("hostnames", []) or []
            if not (ports or vulns or hostnames):
                return []
            return [{
                "source": "Shodan InternetDB",
                "url": f"https://www.shodan.io/host/{ip}",
                "title": f"{ip}: {len(ports)} open port(s)" + (f", {len(vulns)} CVE(s)" if vulns else ""),
                "description": (
                    f"Ports: {', '.join(map(str, ports[:15]))}"
                    + (f" | Hostnames: {', '.join(hostnames[:5])}" if hostnames else "")
                    + (f" | CVEs: {', '.join(vulns[:8])}" if vulns else "")
                ),
                "status": "found",
                "verification": "verified",
                "category": "infrastructure",
                "raw_data": {"ports": ports, "vulns": vulns, "hostnames": hostnames,
                             "cpes": d.get("cpes", []), "tags": d.get("tags", [])},
            }]
        except Exception as exc:
            logger.debug("shodan_internetdb_failed error=%s", exc)
            return []

    def _rdap_domain(self, domain: str) -> list[dict]:
        """RDAP — keyless registration data (modern WHOIS) for a domain."""
        try:
            resp = httpx.get(f"https://rdap.org/domain/{domain}", timeout=_TIMEOUT,
                             follow_redirects=True)
            if resp.status_code != 200:
                return []
            d = resp.json()
            events = {e.get("eventAction"): e.get("eventDate") for e in d.get("events", []) or []}
            nameservers = [ns.get("ldhName", "") for ns in d.get("nameservers", []) or []]
            registrar = ""
            for ent in d.get("entities", []) or []:
                if "registrar" in (ent.get("roles") or []):
                    registrar = ent.get("handle", "") or registrar
            return [{
                "source": "RDAP",
                "url": "",
                "title": f"Registration: {domain}",
                "description": (
                    f"Registered: {events.get('registration', '?')} | "
                    f"Expires: {events.get('expiration', '?')} | "
                    f"Registrar: {registrar or '?'} | NS: {', '.join(nameservers[:4])}"
                ),
                "status": "found",
                "verification": "verified",
                "category": "infrastructure",
                "raw_data": {"events": events, "nameservers": nameservers,
                             "status": d.get("status", [])},
            }]
        except Exception as exc:
            logger.debug("rdap_failed error=%s", exc)
            return []

    def _crypto(self, address: str, limit: int) -> list[dict]:
        is_btc = bool(re.match(r"^(bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$", address))
        is_eth = bool(re.match(r"^0x[0-9a-fA-F]{40}$", address))
        is_ltc = bool(re.match(r"^(ltc1[a-z0-9]{20,60}|[LM][a-km-zA-HJ-NP-Z1-9]{26,33})$", address))
        is_doge = bool(re.match(r"^D[5-9A-HJ-NP-U][1-9A-HJ-NP-Za-km-z]{32}$", address))
        is_tron = bool(re.match(r"^T[1-9A-HJ-NP-Za-km-z]{33}$", address))
        calls = [lambda a=address: self._blockchain_info(a)]
        if is_btc:
            calls.append(lambda a=address: self._mempool_space(a))
            calls.append(lambda a=address: self._blockstream_btc(a))
            calls.append(lambda a=address: self._blockcypher(a, "btc"))
            calls.append(lambda a=address: self._btc_trace(a))
        if is_eth:
            calls.append(lambda a=address: self._blockscout_eth(a))
            calls.append(lambda a=address: self._ens_lookup_agg(a))
            calls.append(lambda a=address: self._evm_balances(a))
            calls.append(lambda a=address: self._ethplorer(a))
        if is_ltc:
            calls.append(lambda a=address: self._blockcypher(a, "ltc"))
        if is_doge:
            calls.append(lambda a=address: self._blockcypher(a, "doge"))
        if is_tron:
            calls.append(lambda a=address: self._tronscan(a))
        return self._gather(calls, limit * 3)

    def _btc_trace(self, address: str) -> list[dict]:
        """blockstream.info — keyless BTC counterparty tracing (money-flow pivots).

        Pulls the address's recent transactions and aggregates the distinct
        addresses it transacted with: when the target is an input it *sent* to the
        outputs; when it is an output it *received* from the inputs. Each
        counterparty is surfaced (full address in the description) so it becomes a
        crypto entity the graph/autopilot can pivot on — real on-chain flow
        tracing, no API key.
        """
        if not re.match(r"^(bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$", address):
            return []
        try:
            resp = httpx.get(f"https://blockstream.info/api/address/{address}/txs", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            txs = resp.json()
            if not isinstance(txs, list) or not txs:
                return []
            from collections import defaultdict
            received: dict[str, int] = defaultdict(int)
            sent: dict[str, int] = defaultdict(int)
            for t in txs:
                vin_addrs = {(v.get("prevout") or {}).get("scriptpubkey_address")
                             for v in (t.get("vin") or [])}
                vin_addrs.discard(None)
                vout = t.get("vout") or []
                if address in vin_addrs:
                    for o in vout:
                        oaddr = o.get("scriptpubkey_address")
                        if oaddr and oaddr != address:
                            sent[oaddr] += o.get("value", 0) or 0
                else:
                    target_recv = sum((o.get("value") or 0) for o in vout
                                      if o.get("scriptpubkey_address") == address)
                    senders = [a for a in vin_addrs if a and a != address]
                    share = target_recv // max(1, len(senders))
                    for ia in senders:
                        received[ia] += share
            cps: dict[str, dict] = defaultdict(lambda: {"received": 0, "sent": 0})
            for a, v in received.items():
                cps[a]["received"] += v
            for a, v in sent.items():
                cps[a]["sent"] += v
            if not cps:
                return []
            ranked = sorted(cps.items(),
                            key=lambda kv: kv[1]["received"] + kv[1]["sent"], reverse=True)
            out = [{
                "source": "Blockstream (flow)",
                "url": f"https://blockstream.info/address/{address}",
                "title": f"BTC flow: {len(cps)} counterpart(y/ies) across {len(txs)} recent tx",
                "description": f"Traced {len(cps)} distinct counterparties from the last "
                               f"{len(txs)} transactions of {address}.",
                "status": "found",
                "verification": "verified",
                "category": "crypto_flow",
                "raw_data": {"counterparties": len(cps), "txs_examined": len(txs)},
            }]
            for addr2, flow in ranked[:8]:
                direction = "received from" if flow["received"] >= flow["sent"] else "sent to"
                total_btc = round((flow["received"] + flow["sent"]) / 1e8, 8)
                out.append({
                    "source": "Blockstream (flow)",
                    "url": f"https://blockstream.info/address/{addr2}",
                    "title": f"BTC counterparty {addr2[:16]}… — {direction} ({total_btc} BTC)",
                    "description": f"{addr2} — target {direction} this address "
                                   f"(received {round(flow['received'] / 1e8, 8)} BTC, "
                                   f"sent {round(flow['sent'] / 1e8, 8)} BTC).",
                    "status": "found",
                    "verification": "verified",
                    "category": "crypto_flow",
                    "raw_data": {"address": addr2, "received_sats": flow["received"],
                                 "sent_sats": flow["sent"], "direction": direction},
                })
            return out
        except Exception as exc:
            logger.debug("btc_trace_failed error=%s", exc)
            return []

    def _blockchain_info(self, address: str) -> list[dict]:
        """blockchain.info — free, keyless BTC address summary (real data)."""
        # Only attempt for plausible BTC addresses.
        if not re.match(r"^(bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$", address):
            return []
        try:
            resp = httpx.get(f"https://blockchain.info/rawaddr/{address}?limit=0", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            d = resp.json()
            sats = d.get("final_balance", 0) or 0
            btc = round(sats / 1e8, 8)
            return [{
                "source": "blockchain.info",
                "url": f"https://www.blockchain.com/btc/address/{address}",
                "title": f"BTC {address[:12]}…: {btc} BTC, {d.get('n_tx', 0)} tx",
                "description": f"Balance: {btc} BTC | Total received: "
                               f"{round((d.get('total_received', 0) or 0) / 1e8, 8)} BTC | "
                               f"Transactions: {d.get('n_tx', 0)}",
                "status": "found",
                "verification": "verified",
                "category": "crypto",
                "raw_data": {"balance_btc": btc, "n_tx": d.get("n_tx", 0),
                             "total_received_sats": d.get("total_received", 0)},
            }]
        except Exception as exc:
            logger.debug("blockchain_info_failed error=%s", exc)
            return []

    def _mempool_space(self, address: str) -> list[dict]:
        """mempool.space — keyless BTC address + fee/mempool data (corroboration)."""
        if not re.match(r"^(bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$", address):
            return []
        try:
            resp = httpx.get(f"https://mempool.space/api/address/{address}", timeout=_TIMEOUT)
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            cs = d.get("chain_stats", {}) or {}
            funded = cs.get("funded_txo_sum", 0) or 0
            spent = cs.get("spent_txo_sum", 0) or 0
            balance_btc = round((funded - spent) / 1e8, 8)
            n_tx = cs.get("tx_count", 0) or 0
            return [{
                "source": "mempool.space",
                "url": f"https://mempool.space/address/{address}",
                "title": f"BTC {address[:10]}…: {balance_btc} BTC ({n_tx} tx)",
                "description": (f"Balance: {balance_btc} BTC | "
                                f"Total received: {round(funded/1e8,8)} BTC | "
                                f"Transactions: {n_tx} (via mempool.space)"),
                "status": "found",
                "verification": "verified",
                "category": "crypto",
                "raw_data": {"balance_btc": balance_btc, "n_tx": n_tx,
                             "funded_sats": funded, "spent_sats": spent},
            }]
        except Exception as exc:
            logger.debug("mempool_space_failed error=%s", exc)
            return []

    def _blockscout_eth(self, address: str) -> list[dict]:
        """Blockscout — keyless Ethereum balance + contract detection."""
        if not re.match(r"^0x[0-9a-fA-F]{40}$", address):
            return []
        try:
            resp = httpx.get(
                f"https://eth.blockscout.com/api/v2/addresses/{address}",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"},
            )
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            wei = int(d.get("coin_balance") or 0)
            eth = round(wei / 1e18, 8)
            is_contract = bool(d.get("is_contract"))
            ens = d.get("ens_domain_name") or ""
            desc = f"Balance: {eth} ETH"
            if ens:
                desc += f" | ENS: {ens}"
            if is_contract:
                desc += " | (contract address)"
            return [{
                "source": "Blockscout (ETH)",
                "url": f"https://eth.blockscout.com/address/{address}",
                "title": f"Ξ {address[:10]}…: {eth} ETH" + (f" ({ens})" if ens else ""),
                "description": desc,
                "status": "found",
                "verification": "verified",
                "category": "crypto",
                "raw_data": {"balance_eth": eth, "wei": wei,
                             "is_contract": is_contract, "ens": ens},
            }]
        except Exception as exc:
            logger.debug("blockscout_eth_failed error=%s", exc)
            return []

    def _ens_lookup_agg(self, address: str) -> list[dict]:
        """ensideas — keyless ENS reverse resolution (ETH address → .eth name)."""
        if not re.match(r"^0x[0-9a-fA-F]{40}$", address):
            return []
        try:
            resp = httpx.get(
                f"https://api.ensideas.com/ens/resolve/{address}",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"},
            )
            if resp.status_code != 200:
                return []
            name = (resp.json() or {}).get("name")
            if not name:
                return []
            return [{
                "source": "ENS",
                "url": f"https://app.ens.domains/{name}",
                "title": f"ENS: {name}",
                "description": f"Ethereum address resolves to ENS name '{name}' — a strong identity link.",
                "status": "found",
                "verification": "verified",
                "category": "crypto",
                "raw_data": {"ens_name": name, "address": address},
            }]
        except Exception as exc:
            logger.debug("ens_lookup_failed error=%s", exc)
            return []

    def _gdelt(self, query: str) -> list[dict]:
        """GDELT — free, keyless global news mentions (real articles)."""
        try:
            url = ("https://api.gdeltproject.org/api/v2/doc/doc"
                   f"?query=%22{query.replace(' ', '%20')}%22&mode=ArtList&format=json&maxrecords=8")
            resp = httpx.get(url, timeout=_TIMEOUT)
            if resp.status_code != 200 or not resp.text.strip().startswith("{"):
                return []
            results = []
            for art in resp.json().get("articles", [])[:8]:
                results.append({
                    "source": "GDELT News",
                    "url": art.get("url", ""),
                    "title": art.get("title") or art.get("domain", "news article"),
                    "description": f"{art.get('domain', '')} | {art.get('seendate', '')} "
                                   f"| {art.get('sourcecountry', '')}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "news",
                })
            return results
        except Exception as exc:
            logger.debug("gdelt_failed error=%s", exc)
            return []

    def _google_doh(self, domain: str) -> list[dict]:
        """Google DNS-over-HTTPS — real DNS records, keyless (works even when
        system DNS is blocked)."""
        out = []
        try:
            for rtype in ("A", "MX", "NS", "TXT"):
                resp = httpx.get(f"https://dns.google/resolve?name={domain}&type={rtype}",
                                 timeout=_TIMEOUT)
                if resp.status_code != 200:
                    continue
                for ans in resp.json().get("Answer", [])[:8]:
                    data = ans.get("data", "")
                    out.append({
                        "source": f"DNS-over-HTTPS ({rtype})",
                        "url": "",
                        "title": f"{rtype}: {data}",
                        "description": f"{domain} {rtype} record (Google DoH)",
                        "status": "found",
                        "verification": "verified",
                        "category": "dns",
                    })
            return out
        except Exception as exc:
            logger.debug("google_doh_failed error=%s", exc)
            return out

    def _github_repos(self, query: str) -> list[dict]:
        """GitHub repositories search — keyless public API (rate-limited)."""
        try:
            url = f"https://api.github.com/search/repositories?q={query}&per_page=5&sort=stars"
            resp = httpx.get(url, timeout=_TIMEOUT, headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200:
                return []
            results = []
            for item in resp.json().get("items", [])[:5]:
                results.append({
                    "source": "GitHub Repos",
                    "url": item.get("html_url", ""),
                    "title": item.get("full_name", ""),
                    "description": (item.get("description") or "")[:160]
                                   + f" | ★{item.get('stargazers_count', 0)}",
                    "status": "found",
                    "verification": "discovery_search",
                    "category": "code",
                })
            return results
        except Exception as exc:
            logger.debug("github_repos_failed error=%s", exc)
            return []

    def _urlhaus(self, domain: str) -> list[dict]:
        from core.collectors.free_collectors import MassiveFreeCollectors

        data = self._safe_async(MassiveFreeCollectors().check_urlhaus(domain))
        if isinstance(data, dict) and data.get("status") in ("ok", "found"):
            return [{
                "source": "URLhaus",
                "url": "https://urlhaus.abuse.ch/",
                "title": f"URLhaus threat: {data.get('threat', 'unknown')}",
                "description": f"Tags: {', '.join(data.get('tags', []) or [])}",
                "status": "found",
                "verification": "verified",
                "category": "threat",
            }]
        return []

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    # ================================================================== #
    # Phase 2 keyless sources (all verified live + keyless before wiring)
    # ================================================================== #

    # ---- IP threat / geo --------------------------------------------- #
    def _ipwhois(self, ip: str) -> list[dict]:
        """ipwho.is — keyless IP geolocation + ASN/ISP (corroborates ip-api/ipinfo)."""
        try:
            resp = httpx.get(f"https://ipwho.is/{ip}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if not d.get("success"):
                return []
            conn = d.get("connection") or {}
            city = d.get("city", "") or ""
            country = d.get("country", "") or ""
            org = conn.get("org") or conn.get("isp") or ""
            asn = conn.get("asn")
            return [{
                "source": "ipwho.is", "url": "",
                "title": f"{ip}: {(city + ', ') if city else ''}{country}",
                "description": (f"{d.get('region', '')} {country} | "
                                f"ASN: {('AS' + str(asn)) if asn else 'n/a'} | Org: {org or 'n/a'} | "
                                f"Lat/Lon: {d.get('latitude', '?')},{d.get('longitude', '?')}"),
                "status": "found", "verification": "verified", "category": "infrastructure",
                "raw_data": {"city": city, "region": d.get("region"), "country": country,
                             "country_code": d.get("country_code"), "asn": asn, "org": org,
                             "isp": conn.get("isp"), "latitude": d.get("latitude"),
                             "longitude": d.get("longitude")},
            }]
        except Exception as exc:
            logger.debug("ipwhois_failed error=%s", exc)
            return []

    def _otx_ip(self, ip: str) -> list[dict]:
        """AlienVault OTX (keyless read) — threat-intel pulses + reputation for an IP."""
        try:
            resp = httpx.get(f"https://otx.alienvault.com/api/v1/indicators/IPv4/{ip}/general",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            pi = d.get("pulse_info") or {}
            count = pi.get("count") or 0
            pulses = [p.get("name", "") for p in (pi.get("pulses") or [])][:5]
            rep = d.get("reputation") or 0
            if not count and not rep:
                return []
            return [{
                "source": "AlienVault OTX (IP)",
                "url": f"https://otx.alienvault.com/indicator/ip/{ip}",
                "title": f"{ip}: in {count} threat pulse(s)" + (f", reputation {rep}" if rep else ""),
                "description": "Threat pulses: " + ("; ".join(p for p in pulses if p) or "n/a"),
                "status": "found", "verification": "verified", "category": "threat",
                "confidence": 70 if count else 40,
                "raw_data": {"pulse_count": count, "pulses": pulses, "reputation": rep},
            }]
        except Exception as exc:
            logger.debug("otx_ip_failed error=%s", exc)
            return []

    def _dshield_ip(self, ip: str) -> list[dict]:
        """SANS Internet Storm Center (DShield) — keyless attack-report data for an IP."""
        try:
            resp = httpx.get(f"https://isc.sans.edu/api/ip/{ip}?json", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = (resp.json() or {}).get("ip") or {}
            count = d.get("count")
            attacks = d.get("attacks")
            asname = d.get("asname") or d.get("as")
            if not count and not attacks:
                return []
            return [{
                "source": "SANS ISC (DShield)",
                "url": f"https://isc.sans.edu/ipinfo.html?ip={ip}",
                "title": f"{ip}: {count or 0} report(s), {attacks or 0} target(s) attacked",
                "description": (f"Network: {d.get('network', '?')} | AS: {asname or '?'} "
                                f"({d.get('ascountry', '?')}) | First: {d.get('mindate', '?')} "
                                f"| Last: {d.get('maxdate', '?')}"),
                "status": "found", "verification": "verified", "category": "threat",
                "confidence": 70,
                "raw_data": {"count": count, "attacks": attacks, "network": d.get("network"),
                             "asname": asname, "mindate": d.get("mindate"),
                             "maxdate": d.get("maxdate")},
            }]
        except Exception as exc:
            logger.debug("dshield_failed error=%s", exc)
            return []

    def _greynoise_ip(self, ip: str) -> list[dict]:
        """GreyNoise Community API (keyless tier) — internet background-noise /
        known-benign-service (RIOT) classification for an IP."""
        try:
            resp = httpx.get(f"https://api.greynoise.io/v3/community/{ip}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0", "Accept": "application/json"})
            if resp.status_code not in (200, 404):
                return []
            d = resp.json() or {}
            noise = d.get("noise")
            riot = d.get("riot")
            classification = d.get("classification") or ""
            if not noise and not riot:
                return []
            return [{
                "source": "GreyNoise",
                "url": d.get("link") or f"https://viz.greynoise.io/ip/{ip}",
                "title": (f"{ip}: {classification or 'observed'}"
                          + (" (RIOT/common service)" if riot else "")
                          + (" — scanner noise" if noise else "")),
                "description": (f"Name: {d.get('name', '?')} | Classification: {classification or 'n/a'} "
                                f"| Noise: {bool(noise)} | RIOT: {bool(riot)} | Last seen: {d.get('last_seen', '?')}"),
                "status": "found", "verification": "verified", "category": "threat",
                "confidence": 65,
                "raw_data": {"noise": noise, "riot": riot, "classification": classification,
                             "name": d.get("name"), "last_seen": d.get("last_seen")},
            }]
        except Exception as exc:
            logger.debug("greynoise_failed error=%s", exc)
            return []

    def _onionoo_tor(self, ip: str) -> list[dict]:
        """Tor Onionoo (keyless) — is this IP a Tor relay / exit node."""
        try:
            resp = httpx.get("https://onionoo.torproject.org/details",
                             params={"search": ip}, timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            relays = (resp.json() or {}).get("relays") or []
            if not relays:
                return []
            r0 = relays[0]
            flags = r0.get("flags") or []
            is_exit = "Exit" in flags
            return [{
                "source": "Tor (Onionoo)",
                "url": f"https://metrics.torproject.org/rs.html#search/{ip}",
                "title": f"{ip}: Tor {'EXIT ' if is_exit else ''}relay — {r0.get('nickname', '?')}",
                "description": (f"Fingerprint: {r0.get('fingerprint', '?')} | "
                                f"Flags: {', '.join(flags[:6])} | AS: {r0.get('as', '?')} "
                                f"{r0.get('as_name', '')} | Country: {r0.get('country', '?')}"),
                "status": "found", "verification": "verified", "category": "threat",
                "confidence": 80,
                "raw_data": {"nickname": r0.get("nickname"), "fingerprint": r0.get("fingerprint"),
                             "flags": flags, "exit": is_exit, "as": r0.get("as"),
                             "country": r0.get("country"), "relay_count": len(relays)},
            }]
        except Exception as exc:
            logger.debug("onionoo_failed error=%s", exc)
            return []

    # ---- Academic / research (keyword + person) ---------------------- #
    def _dblp(self, keyword: str) -> list[dict]:
        """DBLP (keyless) — computer-science bibliography search."""
        from urllib.parse import quote
        try:
            resp = httpx.get(f"https://dblp.org/search/publ/api?q={quote(keyword)}&format=json&h=6",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            hits = (((resp.json() or {}).get("result") or {}).get("hits") or {}).get("hit") or []
            out = []
            for h in hits[:6]:
                info = h.get("info") or {}
                title = info.get("title")
                if not title:
                    continue
                alist = (info.get("authors") or {}).get("author") or []
                if isinstance(alist, dict):
                    alist = [alist]
                names = [a.get("text", "") for a in alist if isinstance(a, dict)]
                out.append({
                    "source": "DBLP",
                    "url": info.get("url") or info.get("ee") or "",
                    "title": f"{title} ({info.get('year', '?')})",
                    "description": f"{info.get('venue', '')} — " + ", ".join(names[:5]),
                    "status": "found", "verification": "verified", "category": "publication",
                    "raw_data": {"title": title, "year": info.get("year"),
                                 "venue": info.get("venue"), "authors": names},
                })
            return out
        except Exception as exc:
            logger.debug("dblp_failed error=%s", exc)
            return []

    def _arxiv(self, keyword: str) -> list[dict]:
        """arXiv (keyless) — preprint search across all fields (Atom XML)."""
        from urllib.parse import quote
        import xml.etree.ElementTree as ET
        try:
            resp = httpx.get(
                f"http://export.arxiv.org/api/query?search_query=all:{quote(keyword)}&max_results=5",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            ns = {"a": "http://www.w3.org/2005/Atom"}
            root = ET.fromstring(resp.text)
            out = []
            for e in root.findall("a:entry", ns)[:5]:
                title = (e.findtext("a:title", default="", namespaces=ns) or "").strip().replace("\n", " ")
                if not title:
                    continue
                link = (e.findtext("a:id", default="", namespaces=ns) or "").strip()
                published = (e.findtext("a:published", default="", namespaces=ns) or "")[:10]
                authors = [a.findtext("a:name", default="", namespaces=ns)
                           for a in e.findall("a:author", ns)]
                out.append({
                    "source": "arXiv", "url": link,
                    "title": f"{title} ({published})",
                    "description": "Authors: " + (", ".join(n for n in authors if n))[:200],
                    "status": "found", "verification": "verified", "category": "publication",
                    "raw_data": {"title": title, "published": published, "authors": authors},
                })
            return out
        except Exception as exc:
            logger.debug("arxiv_failed error=%s", exc)
            return []

    def _openlibrary_books(self, keyword: str) -> list[dict]:
        """Open Library (keyless) — book search for a term."""
        from urllib.parse import quote
        try:
            resp = httpx.get(
                f"https://openlibrary.org/search.json?q={quote(keyword)}&limit=5"
                "&fields=title,author_name,first_publish_year,key",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for doc in (resp.json() or {}).get("docs", [])[:5]:
                title = doc.get("title")
                if not title:
                    continue
                authors = doc.get("author_name") or []
                key = doc.get("key", "")
                out.append({
                    "source": "Open Library (books)",
                    "url": f"https://openlibrary.org{key}" if key else "",
                    "title": f"{title} ({doc.get('first_publish_year', '?')})",
                    "description": ("By " + ", ".join(authors[:4])) if authors else "Book record",
                    "status": "found", "verification": "verified", "category": "publication",
                    "raw_data": {"title": title, "authors": authors,
                                 "year": doc.get("first_publish_year")},
                })
            return out
        except Exception as exc:
            logger.debug("openlibrary_books_failed error=%s", exc)
            return []

    def _openlibrary_authors(self, name: str) -> list[dict]:
        """Open Library authors (keyless) — author authority records for a name."""
        from urllib.parse import quote
        try:
            resp = httpx.get(f"https://openlibrary.org/search/authors.json?q={quote(name)}",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for doc in (resp.json() or {}).get("docs", [])[:4]:
                aname = doc.get("name")
                if not aname:
                    continue
                key = doc.get("key", "")
                out.append({
                    "source": "Open Library (authors)",
                    "url": f"https://openlibrary.org/authors/{key}" if key else "",
                    "title": f"Author: {aname}",
                    "description": (f"Top work: {doc.get('top_work', '?')} | "
                                    f"Works: {doc.get('work_count', '?')} | "
                                    f"Also: {', '.join((doc.get('alternate_names') or [])[:3])}"),
                    "status": "found", "verification": "verified", "category": "entity",
                    "raw_data": {"name": aname, "key": key, "work_count": doc.get("work_count"),
                                 "top_work": doc.get("top_work"),
                                 "alternate_names": doc.get("alternate_names", [])},
                })
            return out
        except Exception as exc:
            logger.debug("openlibrary_authors_failed error=%s", exc)
            return []

    # ---- Social / dev profiles (username + keyword/person) ----------- #
    def _bluesky_search(self, query: str) -> list[dict]:
        """Bluesky (AT Protocol public AppView, keyless) — find accounts by query."""
        from urllib.parse import quote
        try:
            resp = httpx.get(
                f"https://public.api.bsky.app/xrpc/app.bsky.actor.searchActors?q={quote(query)}&limit=6",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for a in (resp.json() or {}).get("actors", [])[:6]:
                handle = a.get("handle")
                if not handle:
                    continue
                out.append({
                    "source": "Bluesky",
                    "url": f"https://bsky.app/profile/{handle}",
                    "title": f"Bluesky: {a.get('displayName') or handle} (@{handle})",
                    "description": (a.get("description") or "")[:200],
                    "status": "found", "verification": "candidate_review", "category": "social",
                    "raw_data": {"handle": handle, "did": a.get("did"),
                                 "display_name": a.get("displayName")},
                })
            return out
        except Exception as exc:
            logger.debug("bluesky_search_failed error=%s", exc)
            return []

    def _bluesky_profile(self, username: str) -> list[dict]:
        """Bluesky profile (keyless) — resolves <username>.bsky.app and the raw
        handle to an AT-Protocol account."""
        from urllib.parse import quote
        u = username.strip().lstrip("@")
        candidates = ([u] if "." in u else []) + [f"{u}.bsky.app"]
        for actor in candidates:
            try:
                resp = httpx.get(
                    f"https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={quote(actor)}",
                    timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
                if resp.status_code != 200:
                    continue
                d = resp.json() or {}
                handle = d.get("handle")
                if not handle:
                    continue
                return [{
                    "source": "Bluesky",
                    "url": f"https://bsky.app/profile/{handle}",
                    "title": f"Bluesky: {d.get('displayName') or handle} (@{handle})",
                    "description": (f"{(d.get('description') or '')[:160]} | "
                                    f"Followers: {d.get('followersCount', '?')} | "
                                    f"Posts: {d.get('postsCount', '?')}"),
                    "status": "found", "verification": "verified", "category": "social",
                    "raw_data": {"handle": handle, "did": d.get("did"),
                                 "followers": d.get("followersCount"),
                                 "posts": d.get("postsCount")},
                }]
            except Exception as exc:
                logger.debug("bluesky_profile_failed actor=%s error=%s", actor, exc)
                continue
        return []

    def _devto_user(self, username: str) -> list[dict]:
        """Dev.to / Forem (keyless) — developer profile by username."""
        from urllib.parse import quote
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://dev.to/api/users/by_username?url={quote(u)}",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if not d.get("username"):
                return []
            links = []
            if d.get("github_username"):
                links.append(f"github:{d['github_username']}")
            if d.get("twitter_username"):
                links.append(f"twitter:{d['twitter_username']}")
            return [{
                "source": "Dev.to",
                "url": f"https://dev.to/{d['username']}",
                "title": f"Dev.to: {d.get('name') or d['username']}",
                "description": ((d.get("summary") or "")[:160]
                                + (f" | {' '.join(links)}" if links else "")),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"username": d["username"], "name": d.get("name"),
                             "github": d.get("github_username"),
                             "twitter": d.get("twitter_username")},
            }]
        except Exception as exc:
            logger.debug("devto_failed error=%s", exc)
            return []

    def _telegram_public(self, username: str) -> list[dict]:
        """Telegram public (keyless) — detects a public t.me/<username> channel or
        user via its preview page (existence + title/bio)."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://t.me/{u}", timeout=_TIMEOUT,
                             headers={"User-Agent": "Mozilla/5.0 (ONIX-OSINT)"},
                             follow_redirects=True)
            if resp.status_code != 200:
                return []
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "lxml")
            title_el = soup.select_one(".tgme_page_title")
            if not title_el:
                return []  # no public preview -> treat as not found
            desc_el = soup.select_one(".tgme_page_description")
            extra_el = soup.select_one(".tgme_page_extra")
            title = title_el.get_text(strip=True)
            return [{
                "source": "Telegram",
                "url": f"https://t.me/{u}",
                "title": f"Telegram: {title} (@{u})",
                "description": ((desc_el.get_text(strip=True)[:160] if desc_el else "")
                                + (f" | {extra_el.get_text(strip=True)}" if extra_el else "")),
                "status": "found", "verification": "candidate_review", "category": "social",
                "raw_data": {"username": u, "title": title,
                             "info": extra_el.get_text(strip=True) if extra_el else ""},
            }]
        except Exception as exc:
            logger.debug("telegram_failed error=%s", exc)
            return []

    def _lichess_user(self, username: str) -> list[dict]:
        """Lichess (keyless) — chess profile by username."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://lichess.org/api/user/{u}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if not d.get("username") or d.get("closed"):
                return []
            perfs = d.get("perfs") or {}
            rated = {k: v.get("rating") for k, v in perfs.items()
                     if isinstance(v, dict) and v.get("games")}
            top = sorted(rated.items(), key=lambda kv: kv[1] or 0, reverse=True)[:3]
            return [{
                "source": "Lichess",
                "url": d.get("url") or f"https://lichess.org/@/{d['username']}",
                "title": f"Lichess: {d['username']}",
                "description": ("Ratings: " + ", ".join(f"{k} {v}" for k, v in top)
                                if top else "Chess account"),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"username": d["username"], "ratings": rated,
                             "created_at": d.get("createdAt")},
            }]
        except Exception as exc:
            logger.debug("lichess_failed error=%s", exc)
            return []

    def _duolingo_user(self, username: str) -> list[dict]:
        """Duolingo (keyless JSON API) — language-learning profile: languages
        being learned, streak, account creation. Strong identity signal."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get("https://www.duolingo.com/2017-06-30/users",
                             params={"username": u}, timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            users = (resp.json() or {}).get("users") or []
            if not users:
                return []
            d = users[0]
            langs = sorted({c.get("title", "") for c in (d.get("courses") or [])
                            if c.get("title")})
            bits = []
            if langs:
                bits.append("learning " + ", ".join(langs[:5]))
            if d.get("streak"):
                bits.append(f"{d['streak']}-day streak")
            return [{
                "source": "Duolingo",
                "url": f"https://www.duolingo.com/profile/{u}",
                "title": f"Duolingo: {d.get('username', u)}",
                "description": ("; ".join(bits) or "Language-learning account")
                               + (f" — name: {d['name']}" if d.get("name") else ""),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"username": d.get("username"), "name": d.get("name"),
                             "languages": langs, "streak": d.get("streak"),
                             "creation_date": d.get("creationDate")},
            }]
        except Exception as exc:
            logger.debug("duolingo_failed error=%s", exc)
            return []

    def _scratch_user(self, username: str) -> list[dict]:
        """Scratch (MIT, keyless API) — join date, country, bio."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://api.scratch.mit.edu/users/{u}",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if not d.get("username"):
                return []
            prof = d.get("profile") or {}
            bits = []
            if prof.get("country"):
                bits.append(f"country: {prof['country']}")
            if (d.get("history") or {}).get("joined"):
                bits.append(f"joined {d['history']['joined'][:10]}")
            return [{
                "source": "Scratch",
                "url": f"https://scratch.mit.edu/users/{u}/",
                "title": f"Scratch: {d['username']}",
                "description": "; ".join(bits) or "Scratch account",
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"username": d["username"], "country": prof.get("country"),
                             "joined": (d.get("history") or {}).get("joined"),
                             "bio": (prof.get("bio") or "")[:300]},
            }]
        except Exception as exc:
            logger.debug("scratch_failed error=%s", exc)
            return []

    def _codeforces_user(self, username: str) -> list[dict]:
        """Codeforces (keyless API) — competitive-programming rating, rank,
        organization, country, registration date."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get("https://codeforces.com/api/user.info",
                             params={"handles": u}, timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            body = resp.json() or {}
            if body.get("status") != "OK" or not body.get("result"):
                return []
            d = body["result"][0]
            bits = []
            if d.get("rank"):
                bits.append(f"rank: {d['rank']} ({d.get('rating', '?')})")
            if d.get("organization"):
                bits.append(f"org: {d['organization']}")
            if d.get("country"):
                bits.append(f"country: {d['country']}")
            return [{
                "source": "Codeforces",
                "url": f"https://codeforces.com/profile/{d.get('handle', u)}",
                "title": f"Codeforces: {d.get('handle', u)}",
                "description": "; ".join(bits) or "Competitive-programming account",
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {k: d.get(k) for k in
                             ("handle", "rating", "maxRating", "rank", "organization",
                              "country", "city", "registrationTimeSeconds")},
            }]
        except Exception as exc:
            logger.debug("codeforces_failed error=%s", exc)
            return []

    def _stackexchange_search(self, keyword: str) -> list[dict]:
        """StackExchange (keyless quota API) — questions matching the keyword."""
        try:
            resp = httpx.get("https://api.stackexchange.com/2.3/search/advanced",
                             params={"q": keyword, "site": "stackoverflow",
                                     "pagesize": 5, "order": "desc", "sort": "relevance"},
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for it in (resp.json() or {}).get("items", [])[:5]:
                if not it.get("title"):
                    continue
                out.append({
                    "source": "StackExchange",
                    "url": it.get("link", ""),
                    "title": f"StackOverflow: {it['title'][:90]}",
                    "description": f"score {it.get('score', 0)}, "
                                   f"{it.get('answer_count', 0)} answer(s); "
                                   f"by {(it.get('owner') or {}).get('display_name', '?')}",
                    "status": "found", "verification": "verified", "category": "web",
                    "raw_data": {"question_id": it.get("question_id"),
                                 "tags": it.get("tags"),
                                 "owner": (it.get("owner") or {}).get("display_name")},
                })
            return out
        except Exception as exc:
            logger.debug("stackexchange_search_failed error=%s", exc)
            return []

    def _itunes_search(self, term: str, media: str, label: str) -> list[dict]:
        """iTunes Search API (keyless) — podcasts / music / apps matching a term."""
        try:
            resp = httpx.get("https://itunes.apple.com/search",
                             params={"term": term, "media": media, "limit": 5},
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for it in (resp.json() or {}).get("results", [])[:5]:
                name = it.get("trackName") or it.get("collectionName") or it.get("artistName")
                if not name:
                    continue
                artist = it.get("artistName", "")
                out.append({
                    "source": label,
                    "url": it.get("trackViewUrl") or it.get("collectionViewUrl")
                           or it.get("artistLinkUrl", ""),
                    "title": f"{label}: {name[:80]}",
                    "description": (f"by {artist}; " if artist and artist != name else "")
                                   + (it.get("primaryGenreName") or media),
                    "status": "found", "verification": "verified", "category": "media",
                    "raw_data": {"kind": it.get("kind") or it.get("wrapperType"),
                                 "artist": artist,
                                 "released": it.get("releaseDate", "")[:10]},
                })
            return out
        except Exception as exc:
            logger.debug("itunes_failed error=%s", exc)
            return []

    def _codeberg_user(self, username: str) -> list[dict]:
        """Codeberg / Gitea (keyless) — code-hosting profile by username."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://codeberg.org/api/v1/users/{u}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0", "Accept": "application/json"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            login = d.get("login")
            if not login:
                return []
            tail = d.get("location") or d.get("website") or ""
            return [{
                "source": "Codeberg",
                "url": d.get("html_url") or f"https://codeberg.org/{login}",
                "title": f"Codeberg: {d.get('full_name') or login}",
                "description": (f"Followers: {d.get('followers_count', '?')} | "
                                f"Joined: {(d.get('created') or '')[:10]}"
                                + (f" | {tail}" if tail else "")),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"login": login, "full_name": d.get("full_name"),
                             "created": d.get("created"), "id": d.get("id"),
                             "followers": d.get("followers_count")},
            }]
        except Exception as exc:
            logger.debug("codeberg_failed error=%s", exc)
            return []

    # ---- keyword: package / encyclopedia ----------------------------- #
    def _npm_search(self, keyword: str) -> list[dict]:
        """npm registry search (keyless) — packages matching a term."""
        from urllib.parse import quote
        try:
            resp = httpx.get(f"https://registry.npmjs.org/-/v1/search?text={quote(keyword)}&size=6",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for obj in (resp.json() or {}).get("objects", [])[:6]:
                pkg = obj.get("package") or {}
                name = pkg.get("name")
                if not name:
                    continue
                pub = (pkg.get("publisher") or {}).get("username", "")
                out.append({
                    "source": "npm (search)",
                    "url": (pkg.get("links") or {}).get("npm") or f"https://www.npmjs.com/package/{name}",
                    "title": f"npm: {name} v{pkg.get('version', '?')}",
                    "description": (pkg.get("description") or "")[:180] + (f" — by {pub}" if pub else ""),
                    "status": "found", "verification": "verified", "category": "package",
                    "raw_data": {"name": name, "version": pkg.get("version"), "publisher": pub},
                })
            return out
        except Exception as exc:
            logger.debug("npm_search_failed error=%s", exc)
            return []

    def _wikipedia_opensearch(self, keyword: str) -> list[dict]:
        """Wikipedia OpenSearch (keyless) — fast title suggestions for a term.
        Uses a descriptive UA (Wikimedia rejects blank/browser UAs with 403)."""
        from urllib.parse import quote
        try:
            resp = httpx.get(
                f"https://en.wikipedia.org/w/api.php?action=opensearch&search={quote(keyword)}&limit=6&format=json",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint) python-httpx"})
            if resp.status_code != 200:
                return []
            data = resp.json() or []
            if len(data) < 4:
                return []
            titles, descs, urls = data[1], data[2], data[3]
            out = []
            for i, title in enumerate(titles[:6]):
                url = urls[i] if i < len(urls) else ""
                desc = descs[i] if i < len(descs) else ""
                out.append({
                    "source": "Wikipedia (opensearch)", "url": url,
                    "title": f"Wikipedia: {title}",
                    "description": desc or url,
                    "status": "found", "verification": "verified", "category": "entity",
                    "raw_data": {"title": title, "url": url},
                })
            return out
        except Exception as exc:
            logger.debug("wikipedia_opensearch_failed error=%s", exc)
            return []

    # ---- email: domain auth posture ---------------------------------- #
    def _email_dns_auth(self, email: str) -> list[dict]:
        """Email-domain auth posture (keyless DNS) — SPF + DMARC presence/policy,
        a strong signal of how legitimately the domain sends mail."""
        domain = email.split("@", 1)[1].strip().lower() if "@" in email else ""
        if not domain:
            return []
        try:
            import dns.resolver
        except Exception:
            return []

        def _txt(name):
            try:
                out = []
                for r in dns.resolver.resolve(name, "TXT", lifetime=_TIMEOUT):
                    if hasattr(r, "strings"):
                        out.append(b"".join(r.strings).decode("utf-8", "ignore"))
                    else:
                        out.append(str(r).strip('"'))
                return out
            except Exception:
                return []

        spf = next((t for t in _txt(domain) if t.lower().startswith("v=spf1")), "")
        dmarc = next((t for t in _txt(f"_dmarc.{domain}") if "v=dmarc1" in t.lower()), "")
        if not spf and not dmarc:
            return []
        policy = ""
        if dmarc:
            m = re.search(r"\bp=(\w+)", dmarc)
            policy = m.group(1) if m else ""
        bits = [f"SPF: {'present' if spf else 'MISSING'}",
                f"DMARC: {('p=' + policy) if policy else ('present' if dmarc else 'MISSING')}"]
        return [{
            "source": "Email DNS Auth", "url": "",
            "title": f"{domain}: mail auth — {'; '.join(bits)}",
            "description": f"SPF: {spf[:120] or 'none'} | DMARC: {dmarc[:120] or 'none'}",
            "status": "found", "verification": "verified", "category": "email",
            "raw_data": {"domain": domain, "spf": spf, "dmarc": dmarc, "dmarc_policy": policy},
        }]

    # ---- crypto: BTC corroboration ----------------------------------- #
    def _blockstream_btc(self, address: str) -> list[dict]:
        """Blockstream.info (keyless) — BTC address balance + tx count
        (corroborates blockchain.info / mempool.space)."""
        if not re.match(r"^(bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$", address):
            return []
        try:
            resp = httpx.get(f"https://blockstream.info/api/address/{address}",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            cs = (resp.json() or {}).get("chain_stats") or {}
            funded = cs.get("funded_txo_sum", 0) or 0
            spent = cs.get("spent_txo_sum", 0) or 0
            balance_btc = (funded - spent) / 1e8
            tx_count = cs.get("tx_count", 0) or 0
            return [{
                "source": "Blockstream.info",
                "url": f"https://blockstream.info/address/{address}",
                "title": f"BTC {address[:10]}…: {balance_btc:.8f} BTC, {tx_count} tx",
                "description": (f"Balance: {balance_btc:.8f} BTC | Received: {funded / 1e8:.8f} | "
                                f"Spent: {spent / 1e8:.8f} | Tx count: {tx_count}"),
                "status": "found", "verification": "verified", "category": "crypto",
                "raw_data": {"balance_btc": balance_btc, "received_btc": funded / 1e8,
                             "spent_btc": spent / 1e8, "tx_count": tx_count},
            }]
        except Exception as exc:
            logger.debug("blockstream_btc_failed error=%s", exc)
            return []

    # ---- domain: thorough CT enumeration ----------------------------- #
    def _crtsh(self, domain: str) -> list[dict]:
        """crt.sh (keyless) — Certificate Transparency subdomain enumeration
        (more exhaustive than certSpotter; slower, best-effort)."""
        from urllib.parse import quote
        try:
            resp = httpx.get(f"https://crt.sh/?q={quote(domain)}&output=json",
                             timeout=_TIMEOUT + 8, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            subs = set()
            for row in resp.json() or []:
                for nm in (row.get("name_value") or "").split("\n"):
                    nm = nm.strip().lstrip("*.").lower()
                    if nm.endswith(domain) and nm != domain:
                        subs.add(nm)
            if not subs:
                return []
            out = []
            for sub in sorted(subs)[:25]:
                out.append({
                    "source": "crt.sh", "url": f"https://{sub}",
                    "title": sub,
                    "description": f"Subdomain of {domain} (Certificate Transparency).",
                    "status": "found", "verification": "verified", "category": "subdomain",
                    "raw_data": {"subdomain": sub},
                })
            return out
        except Exception as exc:
            logger.debug("crtsh_failed error=%s", exc)
            return []

    # ================================================================== #
    # Source expansion wave 2 (all probed live + keyless before wiring)
    # ================================================================== #

    # ---- username: code / dev / community profiles ------------------- #
    def _dockerhub_user(self, username: str) -> list[dict]:
        """Docker Hub (keyless) — container-registry profile by username."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://hub.docker.com/v2/users/{u}/", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            login = d.get("username")
            if not login:
                return []
            return [{
                "source": "Docker Hub",
                "url": d.get("profile_url") or f"https://hub.docker.com/u/{login}",
                "title": f"Docker Hub: {d.get('full_name') or login}",
                "description": (f"Joined: {(d.get('date_joined') or '')[:10]}"
                                + (f" | {d.get('location')}" if d.get('location') else "")
                                + (f" | {d.get('company')}" if d.get('company') else "")),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"username": login, "full_name": d.get("full_name"),
                             "date_joined": d.get("date_joined")},
            }]
        except Exception as exc:
            logger.debug("dockerhub_failed error=%s", exc)
            return []

    def _steam_user(self, username: str) -> list[dict]:
        """Steam community (keyless) — resolves a vanity URL to a profile + SteamID64."""
        import xml.etree.ElementTree as ET
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://steamcommunity.com/id/{u}?xml=1", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200 or "<steamID64>" not in resp.text:
                return []
            root = ET.fromstring(resp.text)
            sid64 = root.findtext("steamID64") or ""
            if not sid64:
                return []
            name = root.findtext("steamID") or u
            state = root.findtext("stateMessage") or ""
            return [{
                "source": "Steam",
                "url": f"https://steamcommunity.com/id/{u}",
                "title": f"Steam: {name}",
                "description": f"SteamID64: {sid64}" + (f" | {state}" if state else ""),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"steamid64": sid64, "name": name,
                             "location": root.findtext("location") or ""},
            }]
        except Exception as exc:
            logger.debug("steam_failed error=%s", exc)
            return []

    def _wikipedia_user(self, username: str) -> list[dict]:
        """Wikipedia (keyless) — editor account (edit count + registration date)."""
        from urllib.parse import quote
        u = username.strip().lstrip("@").replace(" ", "_")
        try:
            resp = httpx.get(
                "https://en.wikipedia.org/w/api.php?action=query&list=users"
                f"&ususers={quote(u)}&usprop=editcount|registration|groups&format=json",
                timeout=_TIMEOUT,
                headers={"User-Agent": "ONIX-OSINT/2.0 (+https://github.com/onix-osint) python-httpx"})
            if resp.status_code != 200:
                return []
            users = ((resp.json() or {}).get("query") or {}).get("users") or []
            if not users:
                return []
            us = users[0]
            if "missing" in us or "invalid" in us or not us.get("userid"):
                return []
            return [{
                "source": "Wikipedia (user)",
                "url": f"https://en.wikipedia.org/wiki/User:{quote(u)}",
                "title": f"Wikipedia editor: {us.get('name')}",
                "description": (f"Edits: {us.get('editcount', '?')} | "
                                f"Registered: {(us.get('registration') or '')[:10]}"),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"name": us.get("name"), "editcount": us.get("editcount"),
                             "registration": us.get("registration"), "groups": us.get("groups", [])},
            }]
        except Exception as exc:
            logger.debug("wikipedia_user_failed error=%s", exc)
            return []

    def _gitea_user(self, username: str) -> list[dict]:
        """gitea.com public instance (keyless) — code-hosting profile by username."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://gitea.com/api/v1/users/{u}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0", "Accept": "application/json"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            login = d.get("login")
            if not login:
                return []
            return [{
                "source": "Gitea",
                "url": d.get("html_url") or f"https://gitea.com/{login}",
                "title": f"Gitea: {d.get('full_name') or login}",
                "description": (f"Followers: {d.get('followers_count', '?')} | "
                                f"Joined: {(d.get('created') or '')[:10]}"),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"login": login, "id": d.get("id"), "created": d.get("created")},
            }]
        except Exception as exc:
            logger.debug("gitea_failed error=%s", exc)
            return []

    def _gravatar_username(self, username: str) -> list[dict]:
        """Gravatar profile by username (distinct from the email-hash lookup)."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://en.gravatar.com/{u}.json", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            entry = ((resp.json() or {}).get("entry") or [{}])[0]
            if not entry:
                return []
            name = entry.get("displayName") or u
            accounts = [a.get("shortname") or a.get("name") for a in entry.get("accounts", [])]
            accounts = [a for a in accounts if a]
            return [{
                "source": "Gravatar (username)",
                "url": entry.get("profileUrl") or f"https://gravatar.com/{u}",
                "title": f"Gravatar: {name}",
                "description": ((entry.get("aboutMe", "") or "")[:120]
                                + (f" | Accounts: {', '.join(accounts)}" if accounts else "")),
                "status": "found", "verification": "verified", "category": "identity",
                "raw_data": {"display_name": name, "accounts": accounts,
                             "location": entry.get("currentLocation", "")},
            }]
        except Exception as exc:
            logger.debug("gravatar_username_failed error=%s", exc)
            return []

    def _myanimelist_user(self, username: str) -> list[dict]:
        """MyAnimeList via Jikan (keyless) — anime-community profile by username."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://api.jikan.moe/v4/users/{u}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = (resp.json() or {}).get("data") or {}
            if not d.get("username"):
                return []
            return [{
                "source": "MyAnimeList",
                "url": d.get("url") or f"https://myanimelist.net/profile/{u}",
                "title": f"MyAnimeList: {d.get('username')}",
                "description": (f"Joined: {(d.get('joined') or '')[:10]} | "
                                f"Last online: {(d.get('last_online') or '')[:10]}"
                                + (f" | {d.get('location')}" if d.get('location') else "")),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"username": d.get("username"), "joined": d.get("joined"),
                             "location": d.get("location")},
            }]
        except Exception as exc:
            logger.debug("myanimelist_failed error=%s", exc)
            return []

    def _launchpad_user(self, username: str) -> list[dict]:
        """Launchpad (keyless) — Ubuntu/Canonical developer profile by username."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(f"https://api.launchpad.net/1.0/~{u}", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            name = d.get("name")
            if not name:
                return []
            return [{
                "source": "Launchpad",
                "url": d.get("web_link") or f"https://launchpad.net/~{name}",
                "title": f"Launchpad: {d.get('display_name') or name}",
                "description": ((d.get("description") or "")[:140]
                                + (f" | Karma: {d.get('karma')}" if d.get("karma") is not None else "")),
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"name": name, "display_name": d.get("display_name"),
                             "created": d.get("date_created")},
            }]
        except Exception as exc:
            logger.debug("launchpad_failed error=%s", exc)
            return []

    def _wordpress_user(self, username: str) -> list[dict]:
        """WordPress.com (keyless) — a <username>.wordpress.com site, if it exists."""
        u = username.strip().lstrip("@")
        try:
            resp = httpx.get(
                f"https://public-api.wordpress.com/rest/v1.1/sites/{u}.wordpress.com",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if not d.get("ID"):
                return []
            return [{
                "source": "WordPress.com",
                "url": d.get("URL") or f"https://{u}.wordpress.com",
                "title": f"WordPress.com: {d.get('name') or u}",
                "description": (d.get("description") or "")[:160] or f"Blog at {u}.wordpress.com",
                "status": "found", "verification": "verified", "category": "social",
                "raw_data": {"name": d.get("name"), "url": d.get("URL"),
                             "subscribers": d.get("subscribers_count")},
            }]
        except Exception as exc:
            logger.debug("wordpress_failed error=%s", exc)
            return []

    # ---- ip: extra geolocation --------------------------------------- #
    def _ipapi_co(self, ip: str) -> list[dict]:
        """ipapi.co (keyless) — IP geolocation + ASN/org (corroborates other geo)."""
        try:
            resp = httpx.get(f"https://ipapi.co/{ip}/json/", timeout=_TIMEOUT,
                             headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if d.get("error") or not d.get("ip"):
                return []
            city = d.get("city", "") or ""
            country = d.get("country_name", "") or ""
            org = d.get("org", "") or ""
            return [{
                "source": "ipapi.co", "url": "",
                "title": f"{ip}: {(city + ', ') if city else ''}{country}",
                "description": (f"{d.get('region', '')} {country} | ASN: {d.get('asn', 'n/a')} | "
                                f"Org: {org or 'n/a'} | Lat/Lon: {d.get('latitude', '?')},{d.get('longitude', '?')}"),
                "status": "found", "verification": "verified", "category": "infrastructure",
                "raw_data": {"city": city, "region": d.get("region"), "country": country,
                             "country_code": d.get("country_code"), "asn": d.get("asn"),
                             "org": org, "latitude": d.get("latitude"), "longitude": d.get("longitude")},
            }]
        except Exception as exc:
            logger.debug("ipapi_co_failed error=%s", exc)
            return []

    # ---- domain: threat + company breaches --------------------------- #
    def _otx_domain(self, domain: str) -> list[dict]:
        """AlienVault OTX (keyless) — threat-intel pulses referencing a domain."""
        try:
            resp = httpx.get(
                f"https://otx.alienvault.com/api/v1/indicators/domain/{domain}/general",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            pi = (resp.json() or {}).get("pulse_info") or {}
            count = pi.get("count") or 0
            if not count:
                return []
            pulses = [p.get("name", "") for p in (pi.get("pulses") or [])][:5]
            return [{
                "source": "AlienVault OTX (domain)",
                "url": f"https://otx.alienvault.com/indicator/domain/{domain}",
                "title": f"{domain}: in {count} threat pulse(s)",
                "description": "Threat pulses: " + ("; ".join(p for p in pulses if p) or "n/a"),
                "status": "found", "verification": "verified", "category": "threat",
                "confidence": 65, "raw_data": {"pulse_count": count, "pulses": pulses},
            }]
        except Exception as exc:
            logger.debug("otx_domain_failed error=%s", exc)
            return []

    def _xon_domain(self, domain: str) -> list[dict]:
        """XposedOrNot (keyless) — known breaches that hit this domain/company."""
        try:
            resp = httpx.get(f"https://api.xposedornot.com/v1/breaches?domain={domain}",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            breaches = (resp.json() or {}).get("exposedBreaches") or []
            if not breaches:
                return []
            out = []
            for b in breaches[:8]:
                bid = b.get("breachID") or b.get("breach") or ""
                if not bid:
                    continue
                out.append({
                    "source": "XposedOrNot (domain)",
                    "url": f"https://xposedornot.com/domain/{domain}",
                    "title": f"Breach affecting {domain}: {bid}",
                    "description": (f"Breached: {(b.get('breachedDate') or '')[:10]} | "
                                    f"Industry: {b.get('industry', '?')} | "
                                    f"Records: {b.get('exposedRecords') or b.get('xposed_records') or '?'}"),
                    "status": "found", "verification": "verified", "category": "breach",
                    "raw_data": {"breach": bid, "date": b.get("breachedDate"),
                                 "industry": b.get("industry")},
                })
            return out
        except Exception as exc:
            logger.debug("xon_domain_failed error=%s", exc)
            return []

    # ---- keyword: biomedical literature ------------------------------ #
    def _europepmc(self, keyword: str) -> list[dict]:
        """Europe PMC (keyless) — biomedical & life-sciences literature search."""
        from urllib.parse import quote
        try:
            resp = httpx.get(
                "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
                f"?query={quote(keyword)}&format=json&pageSize=6",
                timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            results = ((resp.json() or {}).get("resultList") or {}).get("result") or []
            out = []
            for r in results[:6]:
                title = r.get("title")
                if not title:
                    continue
                doi = r.get("doi", "")
                pmid = r.get("pmid") or r.get("id", "")
                url = (f"https://doi.org/{doi}" if doi
                       else f"https://europepmc.org/article/{r.get('source', 'MED')}/{pmid}")
                out.append({
                    "source": "Europe PMC", "url": url,
                    "title": f"{title} ({r.get('pubYear', '?')})",
                    "description": (r.get("authorString", "") or "")[:160],
                    "status": "found", "verification": "verified", "category": "publication",
                    "raw_data": {"title": title, "year": r.get("pubYear"),
                                 "authors": r.get("authorString"), "doi": doi, "pmid": pmid},
                })
            return out
        except Exception as exc:
            logger.debug("europepmc_failed error=%s", exc)
            return []

    # ---- person: researchers ----------------------------------------- #
    def _openalex_authors(self, name: str) -> list[dict]:
        """OpenAlex (keyless) — scholarly author profiles for a name."""
        from urllib.parse import quote
        try:
            resp = httpx.get(f"https://api.openalex.org/authors?search={quote(name)}&per-page=5",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            out = []
            for a in (resp.json() or {}).get("results", [])[:5]:
                dn = a.get("display_name")
                if not dn:
                    continue
                inst = ""
                for k in ("last_known_institutions", "affiliations"):
                    v = a.get(k)
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        inst = (v[0].get("display_name")
                                or (v[0].get("institution") or {}).get("display_name") or "")
                        break
                out.append({
                    "source": "OpenAlex (authors)",
                    "url": a.get("id") or a.get("orcid") or "",
                    "title": f"Researcher: {dn}",
                    "description": (f"Works: {a.get('works_count', '?')} | "
                                    f"Citations: {a.get('cited_by_count', '?')}"
                                    + (f" | {inst}" if inst else "")),
                    "status": "found", "verification": "verified", "category": "entity",
                    "raw_data": {"name": dn, "works_count": a.get("works_count"),
                                 "cited_by_count": a.get("cited_by_count"),
                                 "orcid": a.get("orcid"), "institution": inst},
                })
            return out
        except Exception as exc:
            logger.debug("openalex_authors_failed error=%s", exc)
            return []

    # ---- crypto: more chains ----------------------------------------- #
    def _blockcypher(self, address: str, coin: str) -> list[dict]:
        """BlockCypher (keyless) — balance + tx count for a BTC/LTC/DOGE address."""
        unit = {"btc": "BTC", "ltc": "LTC", "doge": "DOGE"}.get(coin, coin.upper())
        try:
            resp = httpx.get(f"https://api.blockcypher.com/v1/{coin}/main/addrs/{address}/balance",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if "balance" not in d:
                return []
            bal = (d.get("balance") or 0) / 1e8
            recv = (d.get("total_received") or 0) / 1e8
            n_tx = d.get("n_tx", 0)
            return [{
                "source": "BlockCypher",
                "url": f"https://live.blockcypher.com/{coin}/address/{address}/",
                "title": f"{unit} {address[:10]}…: {bal:.8f} {unit}, {n_tx} tx",
                "description": (f"Balance: {bal:.8f} {unit} | Received: {recv:.8f} {unit} | "
                                f"Tx count: {n_tx}"),
                "status": "found", "verification": "verified", "category": "crypto",
                "raw_data": {"coin": unit, "balance": bal, "received": recv, "tx_count": n_tx},
            }]
        except Exception as exc:
            logger.debug("blockcypher_failed error=%s", exc)
            return []

    def _tronscan(self, address: str) -> list[dict]:
        """Tronscan (keyless) — TRX balance + token count for a TRON address."""
        try:
            resp = httpx.get(f"https://apilist.tronscanapi.com/api/account?address={address}",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if not d or (d.get("balance") is None and not d.get("trc20token_balances")):
                return []
            trx = (d.get("balance") or 0) / 1e6
            tokens = d.get("trc20token_balances") or []
            txn = d.get("totalTransactionCount") or d.get("transactions") or 0
            return [{
                "source": "Tronscan",
                "url": f"https://tronscan.org/#/address/{address}",
                "title": f"TRON {address[:10]}…: {trx:,.6f} TRX, {len(tokens)} token(s)",
                "description": (f"Balance: {trx:,.6f} TRX | TRC20 tokens: {len(tokens)} | "
                                f"Transactions: {txn}"),
                "status": "found", "verification": "verified", "category": "crypto",
                "raw_data": {"trx_balance": trx, "token_count": len(tokens), "transactions": txn},
            }]
        except Exception as exc:
            logger.debug("tronscan_failed error=%s", exc)
            return []

    def _username_sites(self, username: str) -> list[dict]:
        """Sherlock-style existence sweep over `_USERNAME_SITES` (concurrent).
        Each site returns 200 for a real handle and a clean 404 otherwise, so a
        200 is a reliable existence signal — surfaced as a 'candidate' lead."""
        u = username.strip().lstrip("@")
        if not u:
            return []
        from concurrent.futures import ThreadPoolExecutor

        def _check(item: tuple[str, str]):
            name, tpl = item
            url = tpl.format(u=u)
            try:
                r = httpx.get(url, timeout=5, follow_redirects=True,
                              headers={"User-Agent": "Mozilla/5.0 (ONIX-OSINT)"})
                if r.status_code == 200:
                    return {
                        "source": name, "url": url,
                        "title": f"{name}: profile for '{u}'",
                        "description": f"A public {name} profile responds for this username (candidate — verify).",
                        "status": "found", "verification": "candidate_review",
                        "category": "social_candidate",
                        "raw_data": {"site": name, "username": u},
                    }
            except Exception:
                return None
            return None

        out: list[dict] = []
        with ThreadPoolExecutor(max_workers=min(40, len(self._USERNAME_SITES))) as ex:
            for r in ex.map(_check, self._USERNAME_SITES):
                if r:
                    out.append(r)
        return out

    def _ethplorer(self, address: str) -> list[dict]:
        """Ethplorer (keyless 'freekey') — full ERC-20 token portfolio + tx count
        for an Ethereum address. Turns crypto search from a bare balance into a
        real holdings view (which tokens, how much, USD value)."""
        if not re.match(r"^0x[0-9a-fA-F]{40}$", address):
            return []
        try:
            resp = httpx.get(f"https://api.ethplorer.io/getAddressInfo/{address}?apiKey=freekey",
                             timeout=_TIMEOUT, headers={"User-Agent": "ONIX-OSINT/2.0"})
            if resp.status_code != 200:
                return []
            d = resp.json() or {}
            if d.get("error"):
                return []
            eth_bal = (d.get("ETH") or {}).get("balance") or 0
            txs = d.get("countTxs") or 0
            tokens = d.get("tokens") or []
            holdings = []
            for t in tokens:
                info = t.get("tokenInfo") or {}
                dec_raw = str(info.get("decimals") or "0")
                dec = int(dec_raw) if dec_raw.isdigit() else 0
                try:
                    amt = int(t.get("rawBalance") or 0) / (10 ** dec) if dec else float(t.get("balance") or 0)
                except Exception:
                    amt = 0
                price = info.get("price") if isinstance(info.get("price"), dict) else {}
                rate = price.get("rate") if price else None
                usd = (amt * rate) if rate else None
                holdings.append({"symbol": info.get("symbol") or "?", "name": info.get("name"),
                                 "amount": amt, "usd": usd})
            holdings.sort(key=lambda h: (h["usd"] or 0), reverse=True)
            total_usd = sum(h["usd"] for h in holdings if h["usd"])
            top = ", ".join(f"{h['symbol']}" + (f" (~${h['usd']:,.0f})" if h["usd"] else "")
                            for h in holdings[:6])
            return [{
                "source": "Ethplorer",
                "url": f"https://ethplorer.io/address/{address}",
                "title": f"ETH portfolio: {eth_bal:.4f} ETH + {len(tokens)} token(s), {txs} txs",
                "description": (f"Holds {len(tokens)} ERC-20 token(s)"
                                + (f" worth ~${total_usd:,.0f}" if total_usd else "")
                                + (f". Top: {top}" if top else "") + f". Total txs: {txs}."),
                "status": "found", "verification": "verified", "category": "crypto",
                "raw_data": {"eth_balance": eth_bal, "tx_count": txs, "token_count": len(tokens),
                             "total_token_usd": total_usd, "tokens": holdings[:25]},
            }]
        except Exception as exc:
            logger.debug("ethplorer_failed error=%s", exc)
            return []

    def _evm_balances(self, address: str) -> list[dict]:
        """Multi-chain EVM balances (keyless public RPCs). For a 0x address,
        query eth_getBalance across many chains concurrently and surface the
        ones with a non-zero balance — a real cross-chain activity map."""
        if not re.match(r"^0x[0-9a-fA-F]{40}$", address):
            return []
        from concurrent.futures import ThreadPoolExecutor
        payload = {"jsonrpc": "2.0", "method": "eth_getBalance",
                   "params": [address, "latest"], "id": 1}

        def _q(chain: tuple[str, str, str, str]):
            name, rpc, sym, explorer = chain
            try:
                r = httpx.post(rpc, json=payload, timeout=8,
                               headers={"User-Agent": "ONIX-OSINT/2.0",
                                        "Content-Type": "application/json"})
                if r.status_code != 200:
                    return None
                res = (r.json() or {}).get("result")
                if not res:
                    return None
                bal = int(res, 16) / 1e18
                if bal <= 0:
                    return None
                return {
                    "source": name, "url": explorer.format(address),
                    "title": f"{name}: {bal:.6f} {sym}",
                    "description": f"Address holds {bal:.6f} {sym} on {name} (EVM chain).",
                    "status": "found", "verification": "verified", "category": "crypto",
                    "raw_data": {"chain": name, "balance": bal, "symbol": sym},
                }
            except Exception:
                return None

        out: list[dict] = []
        with ThreadPoolExecutor(max_workers=min(16, len(self._EVM_CHAINS))) as ex:
            for r in ex.map(_q, self._EVM_CHAINS):
                if r:
                    out.append(r)
        return out

    def _browser_username_sites(self, username: str) -> list[dict]:
        """Opt-in headless-browser sweep for JS-SPA platforms (TikTok, Instagram,
        Twitch, X, …) that keyless HTTP can't resolve. Off unless ONIX_BROWSER_SWEEP
        is enabled AND Playwright + Chromium are installed; empty otherwise."""
        if os.environ.get("ONIX_BROWSER_SWEEP", "").strip().lower() not in ("1", "true", "yes", "on"):
            return []
        try:
            from core.collectors.browser_username import BrowserUsernameChecker
            if not BrowserUsernameChecker.available():
                return []
            return BrowserUsernameChecker().check(username)
        except Exception as exc:
            logger.debug("browser_username_failed error=%s", exc)
            return []

    def _username_sites_soft(self, username: str) -> list[dict]:
        """Soft-404 existence sweep: GET the body (browser UA) and treat the
        profile as present when the site's not-found marker is ABSENT. Surfaced
        as 'candidate' leads (slightly higher false-positive risk than the
        clean-404 sweep, so clearly labelled)."""
        u = username.strip().lstrip("@")
        if not u:
            return []
        from concurrent.futures import ThreadPoolExecutor
        ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120 Safari/537.36")

        def _check(item: tuple[str, str, str]):
            name, tpl, marker = item
            url = tpl.format(u=u)
            try:
                r = httpx.get(url, timeout=8, follow_redirects=True, headers={"User-Agent": ua})
                if r.status_code == 200 and marker.lower() not in r.text.lower():
                    return {
                        "source": name, "url": url,
                        "title": f"{name}: profile for '{u}'",
                        "description": f"A public {name} profile appears to exist (soft-detection candidate — verify).",
                        "status": "found", "verification": "candidate_review",
                        "category": "social_candidate",
                        "raw_data": {"site": name, "username": u, "detection": "soft_404"},
                    }
            except Exception:
                return None
            return None

        out: list[dict] = []
        with ThreadPoolExecutor(max_workers=min(8, len(self._USERNAME_SITES_SOFT))) as ex:
            for r in ex.map(_check, self._USERNAME_SITES_SOFT):
                if r:
                    out.append(r)
        return out

    def _safe(self, fn, source: str, category: str) -> list[dict]:
        try:
            return self._normalize(fn() or [], source, category)
        except Exception as exc:
            logger.debug("collector_failed source=%s error=%s", source, exc)
            return []

    def _safe_async(self, coro):
        try:
            return _run_async(coro)
        except Exception as exc:
            logger.debug("async_collector_failed error=%s", exc)
            return []

    @staticmethod
    def _normalize(rows, default_source: str, default_category: str) -> list[dict]:
        """Ensure heterogeneous collector output is a list of result dicts that
        the search pipeline will actually surface."""
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list):
            return []
        out = []
        for r in rows:
            if not isinstance(r, dict) or r.get("error"):
                continue
            r.setdefault("source", default_source)
            r.setdefault("category", default_category)
            r.setdefault("status", "found")
            # Make sure free leads survive the confidence gate as discovery items.
            r.setdefault("verification", "discovery_search")
            if not r.get("title"):
                r["title"] = f"{r.get('source')}: {r.get('url') or default_category}"
            out.append(r)
        return out

    @staticmethod
    def _cap(rows: list[dict], n: int) -> list[dict]:
        return rows[:n]

    @staticmethod
    def _host_of(url: str) -> str:
        from urllib.parse import urlparse

        try:
            host = urlparse(url if "://" in url else f"http://{url}").netloc
            return host[4:] if host.startswith("www.") else host
        except Exception:
            return url
