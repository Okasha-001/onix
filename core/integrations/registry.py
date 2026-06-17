"""
ONIX integration registry — the single place engines call to enrich a search
with external OSINT tools.

Engines never import a tool directly. They call::

    from core.integrations.registry import run_integrations
    extra = run_integrations("phone", "+201234567890")

which runs every *applicable, installed* tool and returns standard result dicts.
Unavailable tools are skipped silently (or surfaced once, see include_unavailable).
"""
from __future__ import annotations

import logging

from core.integrations.base import Integration, applicable
from core.integrations.phone_tool import PhoneNumbersTool
from core.integrations.ignorant_tool import IgnorantTool
from core.integrations.maigret_tool import MaigretTool
from core.integrations.snscrape_tool import SnscrapeTool
from core.integrations.instaloader_tool import InstaloaderTool
from core.integrations.ytdlp_tool import YtDlpTool
from core.integrations.wayback_tool import WaybackTool
from core.integrations.exif_tool import ExifTool
from core.integrations.socid_tool import SocidTool
from core.integrations.dnstwist_tool import DnstwistTool
from core.integrations.domain_harvester_tool import DomainHarvesterTool

logger = logging.getLogger(__name__)

# Order matters: cheap/offline tools first. Every tool here works WITHOUT any API
# key — none sit idle waiting for credentials.
_INTEGRATIONS: list[Integration] = [
    PhoneNumbersTool(),      # phone (offline)
    ExifTool(),              # image (offline)
    IgnorantTool(),          # phone -> accounts
    InstaloaderTool(),       # instagram profile
    MaigretTool(),           # username -> thousands of sites
    SnscrapeTool(),          # social mentions
    YtDlpTool(),             # video / channels
    WaybackTool(),           # historical snapshots
    DnstwistTool(),          # domain -> typosquats / look-alikes
    DomainHarvesterTool(),   # domain -> subdomains / hosts / emails (free sources)
    SocidTool(),             # profile id extraction from URL
]


def all_integrations() -> list[Integration]:
    return list(_INTEGRATIONS)


def status() -> list[dict]:
    """For the Data Sources / settings UI: which tools are on."""
    return [{"name": i.name, "categories": sorted(i.categories),
             "available": i.available(), "pip": i.pip_name} for i in _INTEGRATIONS]


def run_integrations(search_type: str, query: str,
                     emit=None, include_unavailable: bool = False) -> list[dict]:
    """Run all applicable installed tools for a search type.

    emit: optional callback(dict) to stream each result live.
    include_unavailable: if True, also emit a one-line note for tools not installed.
    """
    results: list[dict] = []
    for tool in applicable(_INTEGRATIONS, search_type):
        if not tool.available() and not include_unavailable:
            continue
        for r in tool.safe_run(query):
            if r.get("verification") == "tool_not_installed" and not include_unavailable:
                continue
            results.append(r)
            if emit:
                try:
                    emit(r)
                except Exception:
                    pass
    return results
