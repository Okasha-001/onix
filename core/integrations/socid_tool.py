"""socid_extractor — pull hidden IDs / profile fields from a profile URL. Free."""
from __future__ import annotations

from core.integrations.base import Integration


class SocidTool(Integration):
    name = "socid_extractor (profile IDs)"
    pip_name = "socid_extractor"
    module_name = "socid_extractor"
    categories = {"url"}

    def run(self, query: str) -> list[dict]:
        import socid_extractor

        url = query.strip()
        if not url.startswith("http"):
            return []
        try:
            info = socid_extractor.parse(url, timeout=8)
        except Exception:
            return []
        if not info:
            return [self._result("No embedded identifiers found", status="not_found", confidence=0)]
        fields = ", ".join(f"{k}={v}" for k, v in list(info.items())[:8])
        return [self._result(
            f"Extracted {len(info)} identifier(s) from page",
            url=url,
            description=fields[:300],
            verification="socid_extracted", confidence=75,
            extra=dict(info),
        )]
