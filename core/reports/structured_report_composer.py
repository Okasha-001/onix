"""
ONIX — Structured Report Composer
===================================
Generates forensic-grade investigation reports with 8 sections:
  1. Digital Identity Signals
  2. Cross-Platform Digital Footprint
  3. Behavioral Patterns & Themes
  4. Documented Geographic Evidence
  5. Network Relationship Graph
  6. Movement Timeline
  7. Detected Contradictions
  8. Confidence Scores & Investigative Recommendations

Themes supported:
  - "executive": Concise high-level dashboard with identity, footprint, and summary metrics.
  - "court": Ultra-detailed legal dossier containing chain of custody, evidence hashes, replay logs, and case seal.
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from core.schema.confidence_matrix import ConfidenceMatrix

logger = logging.getLogger(__name__)


class StructuredReportComposer:
    """Generates comprehensive investigation reports with multiple themes."""
    
    def __init__(self, case_id: int = None):
        self.case_id = case_id
        self._confidence = ConfidenceMatrix()

    def compose(self, profile: dict = None, results: list[dict] = None,
                evidence: list[dict] = None, contradictions: list[dict] = None,
                locations: list[dict] = None, graph_data: dict = None,
                behavioral: dict = None, timeline: dict = None,
                title: str = "Investigation Report", theme: str = "court") -> dict:
        """Compose a full investigation report data dict."""
        report = {
            "title": title,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "case_id": self.case_id,
            "theme": theme,
            "sections": {},
            "metadata": {
                "version": "3.0",
                "format": "structured",
                "total_evidence": len(evidence or []),
                "total_results": len(results or []),
            },
        }

        # Section 1: Digital Identity Signals
        report["sections"]["digital_identity"] = self._section_identity(
            profile or {}, results or []
        )

        # Section 2: Cross-Platform Digital Footprint
        report["sections"]["digital_footprint"] = self._section_footprint(
            results or []
        )

        # Section 3: Behavioral Patterns & Themes
        report["sections"]["behavioral_patterns"] = self._section_behavioral(
            behavioral or {}, results or []
        )

        # Section 4: Documented Geographic Evidence
        report["sections"]["geographic_evidence"] = self._section_geographic(
            locations or []
        )

        # Section 5: Network Relationship Graph
        report["sections"]["network_graph"] = self._section_graph(
            graph_data or {}
        )

        # Section 6: Movement Timeline
        report["sections"]["timeline"] = self._section_timeline(
            timeline or {}, results or []
        )

        # Section 7: Detected Contradictions
        report["sections"]["contradictions"] = self._section_contradictions(
            contradictions or []
        )

        # Section 8: Confidence & Recommendations
        report["sections"]["confidence"] = self._section_confidence(
            evidence or [], results or []
        )

        return report

    # ═══════════════════════════════════════════
    # Report Sections
    # ═══════════════════════════════════════════

    def _section_identity(self, profile: dict, results: list) -> dict:
        """Section 1: Digital Identity Signals."""
        return {
            "title": "Digital Identity Signals",
            "display_name": profile.get("display_name", "Unknown"),
            "real_name": profile.get("real_name", ""),
            "aliases": profile.get("aliases", []),
            "email": profile.get("email", ""),
            "phone": profile.get("phone", ""),
            "location": profile.get("location", ""),
            "country": profile.get("country", ""),
            "bio": profile.get("bio", ""),
            "avatar_url": profile.get("avatar_url", ""),
            "total_accounts": profile.get("total_accounts", len(results)),
            "languages": profile.get("languages", []),
            "risk_score": profile.get("risk_score", 0),
            "threat_level": profile.get("threat_level", "info"),
        }

    def _section_footprint(self, results: list) -> dict:
        """Section 2: Cross-Platform Digital Footprint."""
        platforms = {}
        for r in results:
            source = r.get("source", "unknown")
            status = r.get("status", "unknown")
            if source not in platforms:
                platforms[source] = {
                    "platform": source,
                    "status": status,
                    "username": r.get("username", ""),
                    "url": r.get("url", ""),
                    "followers": r.get("followers", 0),
                    "bio": r.get("bio", ""),
                }

        active = [p for p in platforms.values()
                  if p["status"] in ("found", "claimed", "active")]
        return {
            "title": "Cross-Platform Digital Footprint",
            "total_platforms_checked": len(results),
            "active_accounts": len(active),
            "platforms": platforms,
            "active_list": active,
        }

    def _section_behavioral(self, behavioral: dict, results: list) -> dict:
        """Section 3: Behavioral Patterns & Themes."""
        return {
            "title": "Behavioral Patterns & Themes",
            "disclaimer": "Observable behavioral indicators only — not psychological assessment",
            "platform_distribution": behavioral.get("platform_distribution", {}),
            "posting_patterns": behavioral.get("posting_patterns", {}),
            "language_analysis": behavioral.get("language_analysis", {}),
            "content_themes": behavioral.get("content_themes", []),
            "digital_footprint_score": behavioral.get("digital_footprint_score", 0),
            "behavioral_indicators": behavioral.get("behavioral_indicators", []),
        }

    def _section_geographic(self, locations: list) -> dict:
        """Section 4: Documented Geographic Evidence."""
        verified = [l for l in locations if l.get("layer") == "verified"]
        exif = [l for l in locations if l.get("layer") == "exif"]
        text = [l for l in locations if l.get("layer") == "text"]

        return {
            "title": "Documented Geographic Evidence",
            "total_locations": len(locations),
            "verified_locations": len(verified),
            "exif_locations": len(exif),
            "text_mentions": len(text),
            "locations": locations,
            "countries": list(set(l.get("country", "") for l in locations if l.get("country"))),
        }

    def _section_graph(self, graph_data: dict) -> dict:
        """Section 5: Network Relationship Graph."""
        return {
            "title": "Network Relationship Graph",
            "total_nodes": graph_data.get("total_nodes", 0),
            "total_edges": graph_data.get("total_edges", 0),
            "communities": graph_data.get("communities", []),
            "central_entities": graph_data.get("central_entities", []),
            "anomalies": graph_data.get("anomalies", []),
        }

    def _section_timeline(self, timeline: dict, results: list) -> dict:
        """Section 6: Movement Timeline."""
        events = timeline.get("events", [])
        if not events:
            # Build from results
            for r in results:
                joined = r.get("joined_date", "")
                if joined:
                    events.append({
                        "date": joined,
                        "platform": r.get("source", ""),
                        "event": "Account created",
                    })
            events.sort(key=lambda e: e.get("date", ""))

        return {
            "title": "Movement Timeline",
            "total_events": len(events),
            "first_activity": events[0] if events else None,
            "last_activity": events[-1] if events else None,
            "events": events[:100],
        }

    def _section_contradictions(self, contradictions: list) -> dict:
        """Section 7: Detected Contradictions."""
        return {
            "title": "Detected Contradictions",
            "total": len(contradictions),
            "items": contradictions,
            "critical": [c for c in contradictions
                         if c.get("severity", "") == "high"],
        }

    def _section_confidence(self, evidence: list, results: list) -> dict:
        """Section 8: Confidence Scores & Recommendations."""
        confidence_scores = [
            e.get("confidence", 0.5) for e in evidence
        ]
        avg_confidence = (
            sum(confidence_scores) / len(confidence_scores)
            if confidence_scores else 0.5
        )

        leads = [e for e in evidence if e.get("is_lead")]
        pinned = [e for e in evidence if e.get("is_pinned")]

        recommendations = []
        if avg_confidence < 0.4:
            recommendations.append(
                "Low overall confidence — more verification needed"
            )
        if not leads:
            recommendations.append(
                "No investigative leads identified — review evidence for potential leads"
            )
        if len(results) < 5:
            recommendations.append(
                "Limited search results — consider expanding search scope"
            )

        return {
            "title": "Confidence Scores & Investigative Recommendations",
            "overall_confidence": round(avg_confidence, 4),
            "confidence_description": self._confidence.describe_confidence(avg_confidence),
            "total_evidence": len(evidence),
            "total_leads": len(leads),
            "total_pinned": len(pinned),
            "recommendations": recommendations,
        }

    # ═══════════════════════════════════════════
    # Export & Templating
    # ═══════════════════════════════════════════

    def export_json(self, report: dict, filepath: str) -> str:
        """Export report as JSON."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(report, indent=2, default=str, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.info("Report exported to JSON: %s", filepath)
        return str(path)

    def export_html(self, report: dict, filepath: str, theme: str = "court") -> str:
        """Export report as standalone HTML with selected theme ("executive" or "court")."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        if theme == "executive":
            html = self._render_executive_summary(report)
        else:
            html = self._render_court_dossier(report)
            
        path.write_text(html, encoding="utf-8")
        logger.info("Report exported as standalone %s theme: %s", theme, filepath)
        return str(path)

    def _render_executive_summary(self, report: dict) -> str:
        """Render high-level executive dashboard (concise, beautiful, gradient theme)."""
        sections = report.get("sections", {})
        identity = sections.get("digital_identity", {})
        footprint = sections.get("digital_footprint", {})
        confidence = sections.get("confidence", {})
        behavioral = sections.get("behavioral_patterns", {})
        
        # Build platform badges
        platforms_html = ""
        for plat in footprint.get("active_list", []):
            platforms_html += f'<span class="badge">{plat["platform"]} ({plat["username"]})</span> '

        # Build recommendations list
        rec_html = ""
        for rec in confidence.get("recommendations", []):
            rec_html += f'<li>{rec}</li>'

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>ONIX — Executive Intelligence Briefing</title>
    <style>
        body {{ font-family: 'Segoe UI', Inter, sans-serif; background: #0b0f19; color: #f1f5f9; padding: 2.5rem; }}
        .card {{ background: #161e2f; border: 1px solid #2d3b55; border-radius: 12px; padding: 2rem; margin-bottom: 2rem; }}
        .header {{ background: linear-gradient(135deg, #0891b2, #7c3aed); border: none; }}
        h1 {{ margin: 0; font-size: 28px; color: #ffffff; text-shadow: 0 2px 4px rgba(0,0,0,0.3); }}
        h2 {{ color: #22d3ee; margin-bottom: 1rem; border-bottom: 1px solid #2d3b55; padding-bottom: 5px; }}
        .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }}
        .metric-box {{ background: #0f1420; padding: 1rem; border-radius: 8px; border: 1px solid #1e293b; text-align: center; }}
        .metric-val {{ font-size: 24px; font-weight: bold; color: #06b6d4; margin-top: 5px; }}
        .badge {{ background: #8b5cf6; color: white; padding: 4px 10px; border-radius: 20px; font-size: 11px; display: inline-block; margin: 4px; font-weight: bold; }}
        ul {{ margin-left: 20px; color: #94a3b8; }}
        li {{ margin-bottom: 8px; }}
        .meta-text {{ color: #94a3b8; margin: 5px 0; }}
        .highlight {{ color: #ec4899; font-weight: bold; }}
    </style>
</head>
<body>
    <div class="card header">
        <h1>ONIX — Executive Intelligence Briefing</h1>
        <p class="meta-text"><b>Subject Display Name:</b> {identity.get('display_name', 'Unknown')}</p>
        <p class="meta-text"><b>Generated at:</b> {report.get('generated_at', '')} | <b>Investigation Case ID:</b> {report.get('case_id', 'N/A')}</p>
    </div>

    <div class="grid">
        <div class="card">
            <h2>Digital Identity Signals</h2>
            <p><b>Real Name:</b> {identity.get('real_name', 'Not verified')}</p>
            <p><b>Aliases:</b> {", ".join(identity.get('aliases', [])) or 'None identified'}</p>
            <p><b>Email:</b> {identity.get('email', 'N/A')}</p>
            <p><b>Phone:</b> {identity.get('phone', 'N/A')}</p>
            <p><b>Location Context:</b> {identity.get('location', 'Unknown')} ({identity.get('country', '')})</p>
            <p><b>Profile Narrative Summary:</b> {identity.get('bio', 'No narrative bio gathered.')}</p>
        </div>

        <div class="card">
            <h2>Investigation Footprint</h2>
            <div class="grid" style="grid-template-columns: 1fr 1fr; margin-bottom: 1rem;">
                <div class="metric-box">
                    <div>Active Accounts</div>
                    <div class="metric-val">{footprint.get('active_accounts', 0)}</div>
                </div>
                <div class="metric-box">
                    <div>Confidence Matrix Score</div>
                    <div class="metric-val">{confidence.get('overall_confidence', 0.5) * 100:.1f}%</div>
                </div>
            </div>
            <p><b>Connected Profiles:</b></p>
            <div style="margin-top: 10px;">{platforms_html}</div>
        </div>
    </div>

    <div class="card">
        <h2>Intelligence Confidence & Recommendations</h2>
        <p><b>Overall Rating:</b> <span class="highlight">{confidence.get('confidence_description', 'Medium')}</span></p>
        <p style="margin: 10px 0;"><b>Investigative Recommendations:</b></p>
        <ul>{rec_html}</ul>
        <p style="font-size: 11px; color:#64748b; margin-top:1.5rem; text-align:right;">ONIX Executive Intelligence Layer v3.0 (Strictly Confidential)</p>
    </div>
</body>
</html>"""

    def _render_court_dossier(self, report: dict) -> str:
        """Render formal Court-Ready dossier (detailed, Chain of Custody table, Replay timeline, Cryptographic Case Seal)."""
        from core.db.repository import Repository
        from core.evidence.case_sealer import CaseSealer
        
        repo = Repository()
        
        # 1. Fetch Chain of Custody (all case evidence cards with SHA-256 hashes)
        case_id = report.get("case_id") or 1
        evidence_cards = repo.get_evidence_cards(case_id=case_id)
        
        evidence_rows_html = ""
        for idx, c in enumerate(evidence_cards, start=1):
            evidence_rows_html += f"""
            <tr>
                <td>{idx}</td>
                <td><code style="color:#38bdf8;">{c['uuid'][:8]}</code></td>
                <td>{c['title']}</td>
                <td>{c['source_platform']}</td>
                <td><code style="color:#10b981;">{c['sha256'][:24]}...</code></td>
                <td>v{c.get('version', 1)}</td>
                <td>{c.get('integrity_status', 'verified')}</td>
            </tr>
            """

        # 2. Fetch full chronological Replay Logs
        events = repo.get_investigation_events(case_id=case_id)
        events_html = ""
        for e in sorted(events, key=lambda x: x.get("timestamp", "")):
            events_html += f"""
            <div class="timeline-item">
                <span class="timeline-time">[{e.get('timestamp')}]</span>
                <span class="timeline-actor">({e.get('actor', 'investigator')})</span>
                <span class="timeline-action">{e['action']}</span>
                <span class="timeline-details">: {e.get('details', '')}</span>
            </div>
            """

        # 3. Compute Cryptographic Case Seal
        case_seal = CaseSealer.compute_case_hash(case_id)

        # Build standard 8 sections HTML
        sections_html = ""
        for key, section in report.get("sections", {}).items():
            title = section.get("title", key)
            content = json.dumps(section, indent=2, default=str, ensure_ascii=False)
            sections_html += f"""
            <div class="section">
                <h2>{title}</h2>
                <pre>{content}</pre>
            </div>
            """

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>ONIX — Forensic Investigation Dossier (Court-Ready)</title>
    <style>
        body {{ font-family: 'Courier New', monospace, sans-serif; background: #05070a; color: #cbd5e1; padding: 3rem; line-height: 1.6; }}
        .header-box {{ border: 3px double #475569; padding: 2rem; margin-bottom: 2.5rem; text-align: center; background-color: #0c0e14; }}
        h1 {{ font-size: 24px; letter-spacing: 2px; color: #f8fafc; margin-bottom: 0.5rem; }}
        h2 {{ font-size: 18px; color: #38bdf8; border-bottom: 2px solid #475569; padding-bottom: 5px; margin: 2rem 0 1rem; }}
        .section {{ background: #0c0e14; border: 1px solid #1e293b; padding: 1.5rem; border-radius: 6px; margin-bottom: 1.5rem; }}
        pre {{ background: #020406; padding: 1rem; border-radius: 4px; overflow-x: auto; font-size: 12px; color: #94a3b8; border: 1px solid #1e293b; white-space: pre-wrap; }}
        
        table {{ width: 100%; border-collapse: collapse; margin: 1.5rem 0; font-size: 12px; }}
        th, td {{ border: 1px solid #334155; padding: 10px; text-align: left; }}
        th {{ background-color: #1e293b; color: #f8fafc; }}
        tr:nth-child(even) {{ background-color: #0f1420; }}
        
        .timeline-item {{ font-size: 12px; margin-bottom: 6px; padding: 4px; border-left: 2px solid #8b5cf6; padding-left: 10px; background-color:#090b10; }}
        .timeline-time {{ color: #64748b; }}
        .timeline-actor {{ color: #a855f7; font-weight: bold; }}
        .timeline-action {{ color: #06b6d4; font-weight: bold; }}
        
        .seal-box {{ border: 2px dashed #ef4444; background-color: #1c0f14; padding: 1.5rem; border-radius: 8px; margin-top: 3rem; }}
        .seal-title {{ color: #ef4444; font-size: 16px; font-weight: bold; margin-bottom: 10px; text-align: center; }}
        .seal-hash {{ font-size: 14px; color: #fb7185; font-family: monospace; font-weight: bold; background-color: #000; padding: 10px; border-radius: 4px; text-align: center; border: 1px solid #4f1e24; word-break: break-all; }}
    </style>
</head>
<body>
    <div class="header-box">
        <h1>FORENSIC ANALYSIS DOSSIER (RESTRICTED)</h1>
        <p><b>CLASSIFICATION:</b> DEEP RECON INTELLIGENCE | <b>CASE REF:</b> CASE-{case_id:04d}</p>
        <p><b>GENERATION TIME:</b> {report.get('generated_at', '')} UTC</p>
        <p><b>STANDARDS COMPLIANCE:</b> ISO 27037 (Digital Evidence Integrity)</p>
    </div>

    <div class="section">
        <h2>Evidence Chain of Custody & Cryptographic Hashes</h2>
        <table>
            <thead>
                <tr>
                    <th>#</th>
                    <th>UUID</th>
                    <th>Evidence Title</th>
                    <th>Platform / Source</th>
                    <th>SHA-256 Hash Lock</th>
                    <th>Version</th>
                    <th>Forensic Status</th>
                </tr>
            </thead>
            <tbody>
                {evidence_rows_html}
            </tbody>
        </table>
    </div>

    <div class="section">
        <h2>Chronological Investigation Replay Timeline</h2>
        <div style="margin-top: 10px;">
            {events_html}
        </div>
    </div>

    {sections_html}

    <div class="seal-box">
        <div class="seal-title">🔒 CRYPTOGRAPHIC CASE SEAL (SHA-256 INTEGRITY)</div>
        <p style="font-size: 12px; margin-bottom: 10px; color: #f43f5e;">
            This investigation case has been cryptographically sealed. If any row, note, hash, or event is manually altered in the database or report dossier, the computed seal will break, indicating evidence tampering.
        </p>
        <div class="seal-hash">{case_seal}</div>
    </div>
</body>
</html>"""
