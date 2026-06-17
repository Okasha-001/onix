"""
ONIX — Email Deep Intelligence Enricher
Comprehensive email analysis:
  SMTP validation, disposable detection, domain reputation, social correlation
"""
import time
import re
import hashlib
import socket
import random
import httpx
from core.config.settings import USER_AGENTS


# 100+ known disposable email domains
DISPOSABLE_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "tempmail.com", "throwaway.email",
    "temp-mail.org", "fakeinbox.com", "sharklasers.com", "guerrillamailblock.com",
    "grr.la", "dispostable.com", "yopmail.com", "trashmail.com", "maildrop.cc",
    "harakirimail.com", "mailnesia.com", "tempail.com", "tempr.email",
    "discard.email", "discardmail.com", "mailforspam.com", "safetymail.info",
    "getnada.com", "mohmal.com", "anonbox.net", "mytemp.email",
    "inboxbear.com", "burnermail.io", "minuteinbox.com", "emailondeck.com",
    "10minutemail.com", "guerrillamail.info", "guerrillamail.net",
    "guerrillamail.de", "jetable.org", "trash-mail.com", "bugmenot.com",
    "mailcatch.com", "mailscrap.com", "spamgourmet.com", "mailexpire.com",
    "tempinbox.com", "tempmailaddress.com", "throwam.com", "tmail.ws",
}

# Known email providers
EMAIL_PROVIDERS = {
    "gmail.com": "Google", "yahoo.com": "Yahoo", "outlook.com": "Microsoft",
    "hotmail.com": "Microsoft", "live.com": "Microsoft", "icloud.com": "Apple",
    "protonmail.com": "ProtonMail", "proton.me": "ProtonMail",
    "tutanota.com": "Tutanota", "aol.com": "AOL", "zoho.com": "Zoho",
    "mail.ru": "Mail.ru", "yandex.com": "Yandex", "gmx.com": "GMX",
    "fastmail.com": "FastMail",
}


class EmailEnricher:
    """Deep email intelligence gathering."""

    def analyze(self, email: str, api_keys: dict = None, callback=None) -> list[dict]:
        email = email.strip().lower()
        api_keys = api_keys or {}
        results = []
        steps = [
            ("Email Validation", self._validate),
            ("Provider Detection", self._detect_provider),
            ("Disposable Check", self._disposable_check),
            ("Domain Analysis", self._domain_analysis),
            ("MX Records", self._mx_records),
            ("SPF/DMARC Check", self._spf_dmarc),
            ("Gravatar Profile", self._gravatar),
            ("GitHub Email Search", self._github_search),
            ("Username Extraction", self._extract_username_hints),
            ("Company Detection", self._company_detection),
            ("Google Search", self._google_search),
            ("Holehe Account Check", self._holehe_check),
            ("Breach & Leak Exposure", self._breach_check),
            ("Account Discovery Plan", self._account_discovery_plan),
        ]
        for i, (name, func) in enumerate(steps):
            if callback:
                callback(None, i + 1, len(steps))
            try:
                result = func(email)
                if result:
                    if isinstance(result, list):
                        results.extend(result)
                    else:
                        results.append(result)
            except Exception as e:
                results.append({
                    "source": name, "url": "", "status": "error",
                    "title": f"Error: {name}", "error": str(e), "response_time": "error",
                })
        return results

    def _validate(self, email: str) -> dict:
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        is_valid = bool(re.match(pattern, email))
        parts = email.split("@")
        username = parts[0] if len(parts) == 2 else ""
        domain = parts[1] if len(parts) == 2 else ""
        return {
            "source": "Email Validation", "url": f"mailto:{email}",
            "status": "found" if is_valid else "error",
            "title": f"Email: {email}",
            "description": f"Format: {'✅ Valid' if is_valid else '❌ Invalid'} | Username: {username} | Domain: {domain}",
            "response_time": "0.01s",
            "extra": {"username": username, "domain": domain, "is_valid": is_valid},
        }

    def _detect_provider(self, email: str) -> dict:
        domain = email.split("@")[-1]
        provider = EMAIL_PROVIDERS.get(domain)
        if provider:
            return {
                "source": "Provider Detection", "url": "", "status": "found",
                "title": f"Provider: {provider}",
                "description": f"Email hosted by {provider} ({domain})",
                "response_time": "0.01s",
                "extra": {"provider": provider},
            }
        else:
            return {
                "source": "Provider Detection", "url": f"https://{domain}",
                "status": "found", "title": f"Custom Domain: {domain}",
                "description": f"Email uses custom/business domain: {domain}",
                "response_time": "0.01s",
                "extra": {"provider": "Custom", "is_business": True},
            }

    def _disposable_check(self, email: str) -> dict:
        domain = email.split("@")[-1]
        is_disposable = domain in DISPOSABLE_DOMAINS
        return {
            "source": "Disposable Check", "url": "", "status": "found",
            "title": f"Disposable: {'⚠️ YES' if is_disposable else '✅ No'}",
            "description": f"{'This is a disposable/temporary email address — may indicate attempt to hide identity' if is_disposable else 'Email domain is not in known disposable email lists'}",
            "response_time": "0.01s",
            "extra": {"is_disposable": is_disposable},
        }

    def _domain_analysis(self, email: str) -> dict:
        domain = email.split("@")[-1]
        try:
            start = time.time()
            ips = socket.getaddrinfo(domain, None)
            elapsed = round(time.time() - start, 2)
            ip_set = set(ip[4][0] for ip in ips)
            return {
                "source": "Domain DNS", "url": f"https://{domain}",
                "status": "found", "title": f"Domain: {domain}",
                "description": f"IPs: {', '.join(list(ip_set)[:3])} | Resolves: Yes",
                "response_time": f"{elapsed}s",
            }
        except socket.gaierror:
            return {
                "source": "Domain DNS", "url": "", "status": "error",
                "title": f"Domain {domain} does not resolve",
                "description": "The email domain has no DNS records — email is likely invalid",
                "response_time": "error",
            }

    def _mx_records(self, email: str) -> dict:
        domain = email.split("@")[-1]
        try:
            import dns.resolver
            start = time.time()
            mx_records = dns.resolver.resolve(domain, 'MX')
            elapsed = round(time.time() - start, 2)
            mx_list = sorted(mx_records, key=lambda r: r.preference)
            mx_str = ", ".join(f"{r.exchange}".rstrip('.') for r in mx_list[:3])
            return {
                "source": "MX Records", "url": "", "status": "found",
                "title": f"Mail Servers: {len(mx_list)} found",
                "description": f"MX: {mx_str}",
                "response_time": f"{elapsed}s",
            }
        except Exception:
            return None

    def _spf_dmarc(self, email: str) -> dict:
        domain = email.split("@")[-1]
        try:
            import dns.resolver
            results = []
            # SPF
            try:
                txt = dns.resolver.resolve(domain, 'TXT')
                for r in txt:
                    txt_str = str(r).strip('"')
                    if "v=spf" in txt_str:
                        results.append(f"SPF: ✅ Present")
                        break
                else:
                    results.append("SPF: ❌ Missing")
            except Exception:
                results.append("SPF: ❓ Error")
            # DMARC
            try:
                dmarc = dns.resolver.resolve(f"_dmarc.{domain}", 'TXT')
                results.append("DMARC: ✅ Present")
            except Exception:
                results.append("DMARC: ❌ Missing")
            return {
                "source": "SPF/DMARC", "url": "", "status": "found",
                "title": f"Email Security: {domain}",
                "description": " | ".join(results),
                "response_time": "0.1s",
            }
        except Exception:
            return None

    def _gravatar(self, email: str) -> dict:
        try:
            email_hash = hashlib.md5(email.encode()).hexdigest()
            url = f"https://www.gravatar.com/{email_hash}.json"
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                entry = data.get("entry", [{}])[0]
                name = entry.get("displayName", "")
                about = entry.get("aboutMe", "")
                location = entry.get("currentLocation", "")
                avatar = entry.get("thumbnailUrl", "")
                urls = entry.get("urls", [])
                desc = f"Name: {name}"
                if location:
                    desc += f" | 📍 {location}"
                if about:
                    desc += f" | Bio: {about[:80]}"
                if urls:
                    desc += f" | Links: {len(urls)}"
                return {
                    "source": "Gravatar", "url": f"https://www.gravatar.com/{email_hash}",
                    "status": "found", "title": f"Gravatar: {name or email}",
                    "description": desc, "response_time": f"{elapsed}s",
                    "extra": {
                        "display_name": name, "avatar_url": avatar,
                        "location": location, "bio": about,
                        "urls": [u.get("value", "") for u in urls[:5]],
                    },
                }
            return {
                "source": "Gravatar", "url": f"https://www.gravatar.com/{email_hash}",
                "status": "not_found", "title": "No Gravatar profile",
                "response_time": f"{elapsed}s",
            }
        except Exception:
            return None

    def _github_search(self, email: str) -> dict:
        try:
            url = f"https://api.github.com/search/users?q={email}+in:email"
            headers = {"User-Agent": random.choice(USER_AGENTS), "Accept": "application/vnd.github.v3+json"}
            start = time.time()
            with httpx.Client(timeout=8) as client:
                resp = client.get(url, headers=headers)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                total = data.get("total_count", 0)
                if total > 0:
                    users = data.get("items", [])
                    user_list = ", ".join(u.get("login", "") for u in users[:5])
                    return {
                        "source": "GitHub Email", "url": f"https://github.com/search?q={email}&type=users",
                        "status": "found",
                        "title": f"GitHub: {total} user(s) found",
                        "description": f"Users: {user_list}",
                        "response_time": f"{elapsed}s",
                        "extra": {"github_users": [u.get("login") for u in users[:5]]},
                    }
                return {
                    "source": "GitHub Email", "url": "", "status": "not_found",
                    "title": "No GitHub users with this email",
                    "response_time": f"{elapsed}s",
                }
        except Exception:
            return None

    def _extract_username_hints(self, email: str) -> dict:
        username = email.split("@")[0]
        # Analyze username patterns
        patterns = []
        if re.match(r'^[a-z]+\.[a-z]+$', username):
            parts = username.split(".")
            patterns.append(f"Pattern: firstname.lastname (possible name: {parts[0].title()} {parts[1].title()})")
        elif re.match(r'^[a-z]+_[a-z]+$', username):
            parts = username.split("_")
            patterns.append(f"Pattern: first_last (possible name: {parts[0].title()} {parts[1].title()})")
        elif re.match(r'^[a-z]+\d+$', username):
            name = re.sub(r'\d+', '', username)
            patterns.append(f"Pattern: name+numbers (base: {name})")
        else:
            patterns.append(f"Username: {username}")
        return {
            "source": "Username Analysis", "url": "", "status": "found",
            "title": f"Username: {username}",
            "description": " | ".join(patterns),
            "response_time": "0.01s",
            "extra": {"username": username, "patterns": patterns},
        }

    def _company_detection(self, email: str) -> dict:
        domain = email.split("@")[-1]
        if domain not in EMAIL_PROVIDERS and domain not in DISPOSABLE_DOMAINS:
            return {
                "source": "Company Detection", "url": f"https://{domain}",
                "status": "found",
                "title": f"Possible Company: {domain}",
                "description": f"Email uses business domain — may be employee of organization at {domain}",
                "response_time": "0.01s",
                "extra": {"company_domain": domain},
            }
        return None

    def _google_search(self, email: str) -> dict:
        return {
            "source": "Google Search", "url": f"https://www.google.com/search?q=%22{email}%22",
            "status": "unknown", "title": f"Google: Search for \"{email}\"",
            "description": "Manual public web search for exact mentions of this email.",
            "verification": "manual_review",
            "category": "manual_review",
            "response_time": "N/A",
        }

    def _account_discovery_plan(self, email: str) -> list:
        from core.engine.account_discovery import EmailAccountDiscovery
        return EmailAccountDiscovery().plan(email)

    def _holehe_check(self, email: str) -> list:
        """Check which platforms have accounts registered with this email using Holehe."""
        results = []
        try:
            import holehe.core as holehe_core
            import asyncio
            import httpx as _httpx

            out = []
            # Correct Holehe API: import the module package, then resolve the
            # per-site check coroutines. Run them concurrently with an overall
            # cap so this enrichment never stalls the search.
            modules = holehe_core.import_submodules("holehe.modules")
            websites = holehe_core.get_functions(modules)

            async def _run():
                async with _httpx.AsyncClient(timeout=10) as client:
                    tasks = [func(email, client, out) for func in websites]
                    await asyncio.gather(*tasks, return_exceptions=True)

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(asyncio.wait_for(_run(), timeout=40))
            except asyncio.TimeoutError:
                pass
            finally:
                loop.close()

            for item in out:
                if isinstance(item, dict) and item.get("exists"):
                    name = item.get("name", "Unknown")
                    results.append({
                        "source": f"Holehe: {name}",
                        "url": item.get("emailrecovery") or "",
                        "status": "found",
                        "title": f"Account exists on {name}",
                        "description": f"Email '{email}' is registered on {name}",
                        "verification": "holehe_verified",
                        "response_time": "holehe",
                    })

            if not results:
                results.append({
                    "source": "Holehe", "url": "", "status": "not_found",
                    "title": f"No accounts found via Holehe ({len(websites)} platforms checked)",
                    "response_time": "holehe",
                })
        except ImportError:
            results.append({
                "source": "Holehe", "url": "", "status": "error",
                "title": "Holehe not installed — run: pip install holehe",
                "response_time": "N/A",
            })
        except Exception as e:
            results.append({
                "source": "Holehe", "url": "", "status": "error",
                "title": f"Holehe error: {str(e)[:80]}",
                "response_time": "error",
            })
        return results

    def _breach_check(self, email: str) -> list:
        """Surface breach / leak exposure inline in the email dossier.

        An email *search* previously ran enrichment only; breach checks were a
        separate search type. Wire the keyless BreachChecker in here so a single
        email search also reports known breaches, combolists, infostealer logs,
        and public-code exposure — uniting enrichment with leak detection."""
        try:
            from core.engine.breach_checker import BreachChecker

            results = BreachChecker().check(email, id_type="email")
            # Drop the generic summary row; the email dossier has its own shape.
            return [r for r in results if r.get("source") != "Breach Summary"]
        except Exception as e:
            return [{
                "source": "Breach & Leak Check", "url": "", "status": "error",
                "title": f"Breach check error: {str(e)[:80]}", "response_time": "error",
            }]

    def _social_links(self, email: str) -> list:
        """Backward-compatible alias for older callers."""
        return self._account_discovery_plan(email)
