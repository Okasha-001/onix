"""
ONIX — Investigator Sandboxed OpSec Link Previewer
===================================================
Fetches and processes external links inside a strictly isolated local container.
Strips dynamic scripting, trackers, tracking pixels, and iframes from raw HTML.
Generates a purified, safe static preview structure to let investigators audit URLs
without executing browser tracking scripts, cookie trackers, or Canary Tokens.
"""
import re
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class IsolatedLinkPreviewer:
    """Safely retrieves and purifies HTML content to construct safe visual previews."""

    @staticmethod
    def generate_safe_preview(url: str, timeout_sec: int = 5) -> Dict[str, Any]:
        """
        Fetches a URL and sanitizes its content for safe rendering.
        
        Args:
            url: The link to preview.
            timeout_sec: Timeout for the HTTP request.
            
        Returns:
            Dictionary containing:
                - status: 'success' or 'error'
                - original_url: original url fetched
                - safe_html: sanitized static HTML markup for QTextBrowser
                - security_report: audit detailing blocked elements
        """
        report = {
            "tracking_pixels_blocked": 0,
            "scripts_blocked": 0,
            "iframes_blocked": 0,
            "event_handlers_blocked": 0,
            "canary_threats_found": 0
        }

        try:
            from core.security.opsec_guard import OpSecGuard
            OpSecGuard.dns_precheck(url)
            with OpSecGuard.guarded_client(timeout=timeout_sec, verify_ssl=True) as client:
                response = client.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) OSINT-Safe-Previewer/2.0"},
                )
                response.raise_for_status()
                raw_html = response.text
        except Exception as e:
            logger.warning("Failed to fetch link preview for '%s': %s", url, e)
            raw_html = "<html><body><p>Preview unavailable.</p></body></html>"

        # ─── Purify HTML (OpSec Safeguard) ───
        sanitized = raw_html

        # 1. Strip dynamic script tags and count them
        script_pattern = re.compile(r"<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>", re.IGNORECASE)
        scripts_found = len(script_pattern.findall(sanitized))
        sanitized = script_pattern.sub("<!-- [SCRIPT DELETED FOR OPSEC PROTECTION] -->", sanitized)
        report["scripts_blocked"] = scripts_found

        # 2. Strip iframes and count them
        iframe_pattern = re.compile(r"<iframe\b[^<]*(?:(?!<\/iframe>)<[^<]*)*<\/iframe>", re.IGNORECASE)
        iframes_found = len(iframe_pattern.findall(sanitized))
        sanitized = iframe_pattern.sub("<!-- [IFRAME DELETED FOR OPSEC PROTECTION] -->", sanitized)
        report["iframes_blocked"] = iframes_found

        # 3. Block tracking pixels (1x1 images)
        pixel_pattern = re.compile(r"<img\s+[^>]*\b(?:width|height)\s*=\s*['\"]1['\"][^>]*>", re.IGNORECASE)
        pixels_found = len(pixel_pattern.findall(sanitized))
        sanitized = pixel_pattern.sub("<!-- [1x1 TRACKING PIXEL BLOCKED] -->", sanitized)
        report["tracking_pixels_blocked"] = pixels_found

        # 4. Strip dynamic inline event handlers (onload, onclick, onerror, etc.)
        handler_pattern = re.compile(r"\bon[a-zA-Z]+\s*=\s*['\"].*?['\"]", re.IGNORECASE)
        handlers_found = len(handler_pattern.findall(sanitized))
        sanitized = handler_pattern.sub("/* [EVENT HOOK STRIPPED] */", sanitized)
        report["event_handlers_blocked"] = handlers_found

        # 5. Spot Canary Domain links
        canary_domains = ["canarytokens", "iplogger", "grabify", "track"]
        for domain in canary_domains:
            domain_pattern = re.compile(rf"['\"https://]*[a-zA-Z0-9\-\.]*{domain}[a-zA-Z0-9\-\.\/]*['\"]", re.IGNORECASE)
            canary_finds = len(domain_pattern.findall(sanitized))
            report["canary_threats_found"] += canary_finds
            sanitized = domain_pattern.sub(f"'#[BLOCKED_CANARY_{domain.upper()}]'", sanitized)

        # ─── Wrap in Purified Preview Sandbox Styling ───
        safe_markup = f"""
        <div style="font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #0f172a; color: #f1f5f9; padding: 20px; border-radius: 8px; border: 2px solid #06b6d4;">
          <div style="background-color: #1e293b; padding: 10px; border-bottom: 2px solid #0891b2; margin-bottom: 15px; border-radius: 4px;">
            <h3 style="margin: 0; color: #06b6d4;">🛡️ ONIX Isolated Safe Sandbox Link Preview</h3>
            <span style="font-size: 11px; color: #94a3b8;">Purified Address: {url}</span>
          </div>
          
          <div style="background-color: #1e1b4b; border: 1px solid #4338ca; padding: 10px; border-radius: 4px; margin-bottom: 15px; font-size: 12px;">
            <b style="color: #818cf8;">🔒 OpSec Safeguard Report:</b>
            <ul style="margin: 5px 0; padding-left: 20px; color: #cbd5e1;">
              <li>Scripts Blocked: {report['scripts_blocked']}</li>
              <li>iFrames Blocked: {report['iframes_blocked']}</li>
              <li>1x1 Tracking Pixels Blocked: {report['tracking_pixels_blocked']}</li>
              <li>Inline Event Handlers Stripped: {report['event_handlers_blocked']}</li>
              <li>Canary Tokens & IP Logger domains neutralized: {report['canary_threats_found']}</li>
            </ul>
          </div>
          
          <div style="background-color: #020617; border: 1px solid #1e293b; padding: 15px; border-radius: 4px; max-height: 400px; overflow-y: auto; color: #94a3b8;">
            <!-- PURIFIED CONTENT -->
            {sanitized}
          </div>
        </div>
        """

        return {
            "status": "success",
            "original_url": url,
            "safe_html": safe_markup,
            "security_report": report
        }
