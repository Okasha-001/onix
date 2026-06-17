EMAIL_SOURCES = {
    "hibp": {
        "url": "https://haveibeenpwned.com/api/v3/breachedaccount/{email}",
        "headers": {"hibp-api-key": "{api_key}", "Accept": "application/json"},
        "requires_key": True,
        "reliability": 0.99,
        "description": "Have I Been Pwned breach database"
    },
    "gravatar": {
        "url": "https://www.gravatar.com/{md5_hash}.json",
        "requires_key": False,
        "reliability": 0.85,
        "description": "Gravatar public profile"
    },
    "github_email": {
        "url": "https://api.github.com/search/users?q={email}+in:email",
        "headers": {"Accept": "application/vnd.github+json"},
        "requires_key": False,  # optional for higher rate limit
        "reliability": 0.90
    },
    "emailrep": {
        "url": "https://emailrep.io/{email}",
        "headers": {"Key": "{api_key}", "Accept": "application/json"},
        "requires_key": False,  # works without key but limited
        "reliability": 0.80
    },
    "domain_intel": {
        # DNS/MX/WHOIS checks — no API key needed
        "type": "local_dns",
        "reliability": 0.95
    }
}

def analyze_email(email: str, api_keys: dict) -> list:
    from core.engine.orchestrator import ReconResult, ResultStatus
    results = []
    
    # 1. Domain intelligence (always works, no key needed)
    results.extend(_check_domain_intel(email))
    
    # 2. Gravatar (free, no key)
    results.extend(_check_gravatar(email))
    
    # 3. GitHub (free, optional key)
    results.extend(_check_github(email, api_keys.get("github", "")))
    
    # 4. EmailRep (free tier available)
    results.extend(_check_emailrep(email, api_keys.get("emailrep", "")))
    
    # 5. Breach check — HIBP if keyed, otherwise free XposedOrNot fallback
    hibp_key = api_keys.get("hibp", "") or api_keys.get("haveibeenpwned", "")
    if hibp_key:
        results.extend(_check_hibp(email, hibp_key))
    else:
        results.extend(_check_xposedornot(email))

    # 6. Safe account-discovery plan. This never checks private account-recovery flows and
    # never treats username-derived profiles as email ownership evidence.
    try:
        from core.engine.account_discovery import EmailAccountDiscovery
        discovery = EmailAccountDiscovery()
        plan = discovery.discovery_plan(email)
        candidates = discovery.username_candidates(email)
        if candidates:
            results.append(ReconResult(
                source="Account Discovery Plan",
                status=ResultStatus.UNKNOWN,
                title=f"Candidate usernames: {', '.join(candidates[:5])}",
                description=(
                    "Derived from the email local part. These are leads only; "
                    "they do not prove that any public account uses this email."
                ),
                confidence=0.0,
                source_reliability=0.7,
                evidence=[{"type": "candidate_only", "candidates": candidates}],
                raw_data={"manual_review_steps": plan},
            ))
    except Exception as e:
        results.append(ReconResult(
            source="Account Discovery Plan",
            status=ResultStatus.ERROR,
            title="Account discovery planning error",
            description=str(e),
            confidence=0.0
        ))
        
    return results

def _check_domain_intel(email: str) -> list:
    """Check MX, SPF, DMARC records for the email domain."""
    import dns.resolver
    from core.engine.orchestrator import ReconResult, ResultStatus
    domain = email.split("@")[1]
    results = []
    
    for record_type in ["MX", "TXT"]:
        try:
            answers = dns.resolver.resolve(domain, record_type, lifetime=5)
            records = [str(r) for r in answers]
            results.append(ReconResult(
                source=f"DNS {record_type}",
                status=ResultStatus.FOUND,
                title=f"{domain} {record_type} records",
                description="\n".join(records[:5]),
                confidence=0.95,
                source_reliability=0.95
            ))
        except Exception as e:
            results.append(ReconResult(
                source=f"DNS {record_type}",
                status=ResultStatus.ERROR,
                title=f"DNS lookup failed: {str(e)[:50]}",
                confidence=0.0
            ))
    return results

def _check_gravatar(email: str) -> list:
    import hashlib
    import httpx
    from core.engine.orchestrator import ReconResult, ResultStatus
    md5_hash = hashlib.md5(email.lower().encode('utf-8')).hexdigest()
    url = f"https://www.gravatar.com/{md5_hash}.json"
    results = []
    try:
        response = httpx.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            entry = data.get("entry", [])[0]
            display_name = entry.get("displayName", "")
            profile_url = entry.get("profileUrl", "")
            results.append(ReconResult(
                source="Gravatar",
                status=ResultStatus.FOUND,
                title=f"Profile: {display_name}",
                url=profile_url,
                confidence=0.85,
                source_reliability=0.85
            ))
        else:
            results.append(ReconResult(source="Gravatar", status=ResultStatus.NOT_FOUND, title="No profile found"))
    except Exception as e:
        results.append(ReconResult(source="Gravatar", status=ResultStatus.ERROR, title=str(e)[:50]))
    return results

def _check_github(email: str, api_key: str) -> list:
    import httpx
    from core.engine.orchestrator import ReconResult, ResultStatus
    url = f"https://api.github.com/search/users?q={email}+in:email"
    headers = {"Accept": "application/vnd.github+json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    results = []
    try:
        response = httpx.get(url, headers=headers, timeout=5)
        if response.status_code == 200:
            data = response.json()
            items = data.get("items", [])
            if items:
                for item in items[:3]:
                    results.append(ReconResult(
                        source="GitHub",
                        status=ResultStatus.FOUND,
                        title=f"User: {item.get('login')}",
                        url=item.get("html_url", ""),
                        confidence=0.90,
                        source_reliability=0.90
                    ))
            else:
                results.append(ReconResult(source="GitHub", status=ResultStatus.NOT_FOUND, title="No users found"))
        elif response.status_code == 403:
            results.append(ReconResult(source="GitHub", status=ResultStatus.RATE_LIMITED, title="Rate limited by GitHub API"))
        else:
            results.append(ReconResult(source="GitHub", status=ResultStatus.ERROR, title=f"HTTP {response.status_code}"))
    except Exception as e:
        results.append(ReconResult(source="GitHub", status=ResultStatus.ERROR, title=str(e)[:50]))
    return results

def _check_emailrep(email: str, api_key: str) -> list:
    import httpx
    from core.engine.orchestrator import ReconResult, ResultStatus
    url = f"https://emailrep.io/{email}"
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Key"] = api_key
    results = []
    try:
        response = httpx.get(url, headers=headers, timeout=5)
        if response.status_code == 200:
            data = response.json()
            reputation = data.get("reputation", "unknown")
            suspicious = data.get("suspicious", False)
            results.append(ReconResult(
                source="EmailRep",
                status=ResultStatus.FOUND,
                title=f"Reputation: {reputation}",
                description=f"Suspicious: {suspicious}",
                confidence=0.80,
                source_reliability=0.80
            ))
        elif response.status_code == 401:
            results.append(ReconResult(source="EmailRep", status=ResultStatus.ERROR, title="Invalid API Key"))
        elif response.status_code == 429:
            results.append(ReconResult(source="EmailRep", status=ResultStatus.RATE_LIMITED, title="Rate Limited"))
    except Exception as e:
        results.append(ReconResult(source="EmailRep", status=ResultStatus.ERROR, title=str(e)[:50]))
    return results

def _http_get(url: str, **kwargs):
    from core.engine.external_apis import _http_client

    with _http_client(kwargs.pop("timeout", 5)) as client:
        return client.get(url, **kwargs)


def _check_xposedornot(email: str) -> list:
    from core.engine.orchestrator import ReconResult, ResultStatus

    results = []
    try:
        response = _http_get(f"https://api.xposedornot.com/v1/check-email/{email}", timeout=8)
        if response.status_code == 200:
            data = response.json()
            breaches = data.get("breaches") or data.get("Breaches") or []
            if isinstance(breaches, list) and breaches and isinstance(breaches[0], list):
                breaches = breaches[0]
            names = [
                b if isinstance(b, str) else b.get("name", b.get("Name", ""))
                for b in breaches[:10]
            ]
            if names:
                results.append(ReconResult(
                    source="XposedOrNot (Free)",
                    status=ResultStatus.FOUND,
                    title=f"Found in {len(names)} breach source(s)",
                    description=", ".join(names),
                    confidence=0.75,
                    source_reliability=0.75,
                ))
            else:
                results.append(ReconResult(
                    source="XposedOrNot (Free)",
                    status=ResultStatus.NOT_FOUND,
                    title="No breaches found (free check)",
                    confidence=0.7,
                    source_reliability=0.75,
                ))
        elif response.status_code == 404:
            results.append(ReconResult(
                source="XposedOrNot (Free)",
                status=ResultStatus.NOT_FOUND,
                title="No breaches found (free check)",
                confidence=0.7,
                source_reliability=0.75,
            ))
        else:
            results.append(ReconResult(
                source="XposedOrNot (Free)",
                status=ResultStatus.UNKNOWN,
                title=f"Breach check unavailable (HTTP {response.status_code})",
                confidence=0.0,
                source_reliability=0.5,
            ))
    except Exception as exc:
        results.append(ReconResult(
            source="XposedOrNot (Free)",
            status=ResultStatus.ERROR,
            title=str(exc)[:80],
            confidence=0.0,
            source_reliability=0.5,
        ))
    results.append(ReconResult(
        source="HaveIBeenPwned",
        status=ResultStatus.UNKNOWN,
        title="Optional: add HIBP API key in Settings for authoritative breach data",
        confidence=0.0,
        source_reliability=0.99,
    ))
    return results


def _check_hibp(email: str, api_key: str) -> list:
    from core.engine.orchestrator import ReconResult, ResultStatus
    url = f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}"
    headers = {"hibp-api-key": api_key, "Accept": "application/json"}
    results = []
    try:
        response = _http_get(url, headers=headers, timeout=5)
        if response.status_code == 200:
            breaches = response.json()
            results.append(ReconResult(
                source="HaveIBeenPwned",
                status=ResultStatus.FOUND,
                title=f"Found in {len(breaches)} breaches",
                description=", ".join([b.get("Name", "") for b in breaches[:5]]),
                confidence=0.99,
                source_reliability=0.99
            ))
        elif response.status_code == 404:
            results.append(ReconResult(source="HaveIBeenPwned", status=ResultStatus.NOT_FOUND, title="No breaches found"))
        elif response.status_code == 401:
            results.append(ReconResult(source="HaveIBeenPwned", status=ResultStatus.ERROR, title="Invalid API Key"))
        elif response.status_code == 429:
            results.append(ReconResult(source="HaveIBeenPwned", status=ResultStatus.RATE_LIMITED, title="Rate Limited"))
    except Exception as e:
        results.append(ReconResult(source="HaveIBeenPwned", status=ResultStatus.ERROR, title=str(e)[:50]))
    return results
