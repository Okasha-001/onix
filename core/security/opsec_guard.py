"""
ONIX — Anti-Trapper & Canary Token Safeguards
==============================================
Protects the investigator's anonymity by analyzing target webpage HTML local-only
BEFORE fetching it over active networks. It scans for tracking web beacons,
Canary Token domains, and user fingerprinters, sending warning alerts to the
Runtime Console.
"""
import re
import logging
import time
import random
from urllib.parse import urlparse
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class OpSecGuard:
    """Scans and filters HTML content for tracking beacons and canary traps before network download."""

    # Common canary/tracking domains to flag
    SUSPICIOUS_DOMAINS = [
        "canarytokens.com",
        "canarytokens.org",
        "iplogger.org",
        "iplogger.com",
        "grabify.link",
        "blasze.com",
        "ps3cf.com",
        "clickmeter.com",
    ]

    @staticmethod
    def scan_html(html_content: str, source_url: str = "") -> List[Dict[str, Any]]:
        """
        Scan HTML content for tracking scripts, pixels, or Canary traps.
        
        Args:
            html_content: Standalone HTML string.
            source_url: The URL where the HTML was fetched from.
            
        Returns:
            List of detected OpSec threats/warnings.
        """
        warnings = []
        if not html_content:
            return warnings

        # 1. Check for Canary and Tracker Domains
        for domain in OpSecGuard.SUSPICIOUS_DOMAINS:
            pattern = re.compile(rf'https?://[a-zA-Z0-9\.\-_]*{re.escape(domain)}[a-zA-Z0-9/\?\=\-_]*', re.IGNORECASE)
            matches = pattern.findall(html_content)
            for match in matches:
                warnings.append({
                    "type": "canary_trap",
                    "severity": "critical",
                    "detail": f"Canary token/tracking link detected: '{match}'",
                    "msg": f"⚠️ OPSEC WARNING: Suspicious Canary Trap domain ({domain}) detected in HTML code! URL: {match}"
                })

        # 2. Check for invisible tracking pixels (Web Beacons)
        # e.g., <img src="..." width="1" height="1"> or styles that hide images
        pixel_pattern = re.compile(
            r'<img\s+[^>]*src=["\']([^"\']+)["\'][^>]*(?:width=["\']1["\']|height=["\']1["\'])', 
            re.IGNORECASE
        )
        pixel_matches = pixel_pattern.findall(html_content)
        for pm in pixel_matches:
            # Skip standard placeholders or blank tracking checks if they are benign
            if any(d in pm for d in OpSecGuard.SUSPICIOUS_DOMAINS) or "track" in pm or "pixel" in pm:
                warnings.append({
                    "type": "tracking_pixel",
                    "severity": "high",
                    "detail": f"Tracking Web Beacon detected: '{pm}'",
                    "msg": f"⚠️ OPSEC WARNING: Invisible 1x1 tracking pixel detected: '{pm}'"
                })

        # 3. Check for Fingerprinting or Canvas rendering code
        fingerprint_keywords = [
            "canvas.getContext('2d')",
            "getImageData",
            "devicePixelRatio",
            "screen.colorDepth",
            "navigator.plugins",
        ]
        
        detected_keywords = []
        for kw in fingerprint_keywords:
            if kw in html_content:
                detected_keywords.append(kw)
                
        if len(detected_keywords) >= 3:
            warnings.append({
                "type": "browser_fingerprinting",
                "severity": "medium",
                "detail": f"Fingerprinting signatures found: {detected_keywords}",
                "msg": f"⚠️ OPSEC ALERT: The target page contains browser fingerprinting hooks: {detected_keywords}"
            })

        return warnings

    @staticmethod
    def guarded_client(timeout: int = 15, verify_ssl: bool = True, use_tor: bool = False):
        from core.security.proxy_manager import ProxyManager
        time.sleep(random.uniform(0.15, 0.75))
        return ProxyManager(use_tor=use_tor).get_client(timeout=timeout, verify_ssl=verify_ssl)

    @staticmethod
    def guarded_async_client(timeout: int = 15, verify_ssl: bool = True, use_tor: bool = False):
        from core.security.proxy_manager import ProxyManager
        return ProxyManager(use_tor=use_tor).get_async_client(timeout=timeout, verify_ssl=verify_ssl)

    @staticmethod
    def dns_precheck(url: str) -> Dict[str, Any]:
        host = urlparse(url).hostname or url
        from core.security.dns_leak_resolver import DNSLeakResolver
        return DNSLeakResolver().resolve(host)
