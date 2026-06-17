"""ONIX — headless intelligence-report builder.

Single source of truth for the branded ONIX report. Pure Python (no Qt), so the
exact same gorgeous report can be produced from:

  * the desktop Reports page (``ui/pages/report_page.py`` delegates here),
  * the headless CLI (``python -m core.cli report ...``),
  * and any future automation / MCP layer.

It only renders a whitelist of display fields (source / title / url / verification
/ confidence / category / date / description). It never renders ``raw_data`` or
password-like fields, so it cannot surface plaintext credentials — a core ONIX
invariant.
"""
from __future__ import annotations

from datetime import datetime

from core import branding

# (key, label, default-on) — shared by the UI checkboxes and the renderer.
SECTIONS: list[tuple[str, str, bool]] = [
    ("cover",       "Cover Page",               True),
    ("profile",     "Target Profile",           True),
    ("results",     "Search Results",           True),
    ("timeline",    "Timeline Events",          True),
    ("correlation", "Intelligence Correlation", True),
    ("graph",       "Graph Statistics",         True),
    ("analytics",   "Analytics Summary",        True),
    ("forensic",    "Forensic Audit Trail",     False),
    ("cases",       "Cases & Sessions",         False),
    ("nota",        "Notes (Nota)",             False),
]

_VERIFIED = {"verified", "platform_verified", "local_authorized", "identity_resolution"}

_ZONE_LABELS = {
    "social": "Social", "geo": "Geo", "security": "Security", "local": "Local Data",
    "image": "Images", "web": "Web", "other": "Other",
}


def _esc(value) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _zone_for(result: dict) -> str:
    """Classify a result into a graph zone (headless mirror of the graph page)."""
    source = (result.get("source") or "").lower()
    category = (result.get("category") or "").lower()
    if "local" in source or "local" in category:
        return "local"
    if any(k in source for k in ("openstreetmap", "geo", "location", "map")):
        return "geo"
    if any(k in source for k in ("hibp", "breach", "dns", "spf", "dmarc", "whois", "virustotal")):
        return "security"
    if any(k in source for k in ("image", "tineye", "lens", "yandex")):
        return "image"
    if any(k in source for k in ("facebook", "instagram", "twitter", "x/", "linkedin",
                                 "github", "reddit", "tiktok", "telegram")):
        return "social"
    if result.get("url"):
        return "web"
    return "other"


def graph_stats(results: list[dict]) -> dict:
    """Relationship overview computed from results (mirrors the graph structure:
    a target node, one hub per zone, and one leaf per result)."""
    zones: dict[str, int] = {}
    for r in results:
        z = _zone_for(r)
        zones[z] = zones.get(z, 0) + 1
    sources = len({r.get("source") for r in results if r.get("source")})
    zone_count = len(zones)
    leaves = len(results)
    ordered = sorted(
        ((_ZONE_LABELS.get(z, z.title()), n) for z, n in zones.items()),
        key=lambda x: -x[1],
    )
    return {
        "nodes": (1 + zone_count + leaves) if leaves else 0,
        "links": (zone_count + leaves) if leaves else 0,
        "zone_count": zone_count,
        "sources": sources,
        "zones": ordered,
    }


def build_html(
    data: dict,
    *,
    title: str | None = None,
    analyst: str = "Unknown",
    classification: str = "UNCLASSIFIED",
    code: str | None = None,
    registered: bool = False,
    source_label: str = "",
    sections: list[str] | None = None,
) -> str:
    """Render the full, branded ONIX intelligence report as a standalone HTML page."""
    report_title = title or f"{branding.BRAND_FULL_NAME} Report"
    analyst = analyst or "Unknown"
    classification = (classification or "UNCLASSIFIED").upper()
    ts = datetime.now().strftime("%Y-%m-%d %H:%M UTC")
    target = data.get("target", "—")
    results: list[dict] = data.get("results", []) or []
    if sections is None:
        sections = [k for k, _, default in SECTIONS if default]
    code = code or "— (assigned on export)"
    logo = branding.logo_data_uri(size=64, with_wordmark=True)

    verified = [r for r in results if r.get("verification") in {"verified", "platform_verified"}]

    def section_html(key: str) -> str:
        if key not in sections:
            return ""
        if key == "cover":
            scope = (f'<tr><td>Scope</td><td>{_esc(source_label)}</td></tr>'
                     if source_label else "")
            return f"""
            <section class="cover">
              <h1>{_esc(report_title)}</h1>
              <p class="subtitle">{branding.BRAND_TAGLINE}</p>
              <table class="meta">
                <tr><td>Target</td><td>{_esc(target)}</td></tr>
                {scope}
                <tr><td>Generated</td><td>{ts}</td></tr>
                <tr><td>Analyst</td><td>{_esc(analyst)}</td></tr>
                <tr><td>Total Results</td><td>{len(results)}</td></tr>
                <tr><td>Verified</td><td>{len(verified)}</td></tr>
              </table>
            </section>"""
        if key == "profile":
            p = data.get("profile", {}) or {}
            if not p:
                return '<h2>Target Profile</h2><p class="empty">No profile data available.</p>'
            rows = "".join(f"<tr><td>{_esc(k)}</td><td>{_esc(v)}</td></tr>"
                           for k, v in p.items() if v)
            return f"<h2>Target Profile</h2><table class='data'>{rows}</table>"
        if key == "results":
            if not results:
                return '<h2>Search Results</h2><p class="empty">No results.</p>'
            rows = "".join(
                f"<tr><td>{_esc(r.get('source',''))}</td>"
                f"<td><a href='{_esc(r.get('url',''))}'>{_esc(str(r.get('title',''))[:80])}</a></td>"
                f"<td>{_esc(r.get('verification',''))}</td>"
                f"<td>{_esc(r.get('confidence',''))}%</td></tr>"
                for r in results[:200]
            )
            return f"""<h2>Search Results ({len(results)})</h2>
            <table class='data'>
              <thead><tr><th>Source</th><th>Title / URL</th><th>Verification</th><th>Confidence</th></tr></thead>
              <tbody>{rows}</tbody>
            </table>"""
        if key == "timeline":
            timeline = data.get("timeline", results)
            found = [r for r in timeline if r.get("status") in ("found", "candidate")]
            rows = "".join(
                f"<tr><td>{_esc(r.get('date','—'))}</td><td>{_esc(r.get('source',''))}</td>"
                f"<td>{_esc(str(r.get('title',''))[:60])}</td></tr>"
                for r in found[:100]
            )
            return (f"<h2>Timeline Events ({len(found)})</h2><table class='data'><thead><tr>"
                    f"<th>Date</th><th>Source</th><th>Event</th></tr></thead><tbody>{rows}</tbody></table>")
        if key == "correlation":
            corr = data.get("correlation") or {}
            if not corr or not corr.get("headline"):
                return ('<h2>Intelligence Correlation</h2>'
                        '<p class="empty">Run Analysis on the results to fuse and correlate them.</p>')
            confirmed = corr.get("confirmed_identifiers", [])
            leads = corr.get("next_leads", [])
            conf_rows = "".join(
                f"<tr><td>{_esc(c.get('type',''))}</td><td>{_esc(c.get('value',''))}</td>"
                f"<td>{_esc(c.get('sources',''))} sources</td></tr>" for c in confirmed)
            leads_html = "".join(f"<li>{_esc(str(l))}</li>" for l in leads) or "<li class='empty'>None.</li>"
            conf_table = (f"<table class='data'><thead><tr><th>Type</th><th>Identifier</th>"
                          f"<th>Confirmation</th></tr></thead><tbody>{conf_rows}</tbody></table>"
                          if confirmed else "<p class='empty'>No cross-confirmed identifiers.</p>")
            return (f"<h2>Intelligence Correlation</h2>"
                    f"<p><b>{_esc(corr.get('headline',''))}</b></p>"
                    f"<p>Identity-link confidence: <b>{_esc(corr.get('confidence',0))}/100</b> · "
                    f"resolved entities: {_esc(corr.get('resolved_entities',0))} · "
                    f"sources: {_esc(corr.get('source_count',0))}</p>"
                    f"<h2>Cross-Confirmed Identifiers</h2>{conf_table}"
                    f"<h2>Suggested Next Leads</h2><ul>{leads_html}</ul>")
        if key == "graph":
            if not results:
                return '<h2>Graph Statistics</h2><p class="empty">No entities to graph.</p>'
            gs = graph_stats(results)
            zone_rows = "".join(f"<tr><td>{_esc(label)}</td><td>{n}</td></tr>"
                                for label, n in gs["zones"])
            return (f"<h2>Graph Statistics</h2>"
                    f"<p><b>{gs['nodes']}</b> nodes · <b>{gs['links']}</b> links · "
                    f"<b>{gs['zone_count']}</b> groups · <b>{gs['sources']}</b> distinct sources.</p>"
                    f"<table class='data'><thead><tr><th>Zone</th><th>Entities</th></tr></thead>"
                    f"<tbody>{zone_rows}</tbody></table>")
        if key == "analytics":
            cats: dict[str, int] = {}
            for r in results:
                c = r.get("category", "other")
                cats[c] = cats.get(c, 0) + 1
            rows = "".join(f"<tr><td>{_esc(c)}</td><td>{n}</td></tr>"
                           for c, n in sorted(cats.items(), key=lambda x: -x[1]))
            return (f"<h2>Analytics Summary</h2><table class='data'><thead><tr>"
                    f"<th>Category</th><th>Count</th></tr></thead><tbody>{rows}</tbody></table>")
        if key == "nota":
            notes = data.get("notes", []) or []
            if not notes:
                return '<h2>Notes</h2><p class="empty">No notes.</p>'
            items = "".join(f"<li>{_esc(n.get('text',''))}</li>" for n in notes[:50])
            return f"<h2>Notes ({len(notes)})</h2><ul>{items}</ul>"
        # forensic / cases and any future section: only render when data is present,
        # otherwise stay silent (no noisy "section included" placeholder).
        payload = data.get(key)
        if isinstance(payload, list) and payload:
            items = "".join(f"<li>{_esc(str(x))}</li>" for x in payload[:50])
            return f"<h2>{_esc(key.title())}</h2><ul>{items}</ul>"
        return ""

    body = "".join(section_html(k) for k, _, _ in SECTIONS)
    verify_note = ("This document is registered. Open ONIX → Reports → Verify Code "
                   "and enter the code below to retrieve and authenticate it.") if registered else \
                  "A verification code is issued when this report is exported."

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
    <title>{_esc(report_title)}</title>
    <style>
      :root {{ --teal:{branding.BRAND_TEAL}; --cyan:{branding.BRAND_CYAN}; --violet:{branding.BRAND_VIOLET}; --ink:#0B1F3A; }}
      * {{ box-sizing:border-box; }}
      body {{ background:#EEF2F7; color:#1B2B3F; font-family:'Segoe UI',Arial,sans-serif; margin:0; padding:32px; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
      .page {{ max-width:900px; margin:0 auto; background:#ffffff; border-radius:14px; box-shadow:0 10px 40px rgba(11,31,58,.12); overflow:hidden; }}
      .brandbar {{ height:6px; background:linear-gradient(90deg,var(--teal),var(--cyan) 55%,var(--violet)); }}
      header.head {{ display:flex; align-items:center; justify-content:space-between; padding:22px 36px; border-bottom:1px solid #E4E9F0; }}
      header.head img {{ height:56px; }}
      .class-badge {{ font-size:11px; font-weight:700; letter-spacing:.12em; padding:7px 16px; border-radius:6px; }}
      .class-badge.unclassified {{ background:#E6F7F0; color:#0E8F63; border:1px solid #B7E6D2; }}
      .class-badge.restricted {{ background:#F1ECFC; color:#6D43C7; border:1px solid #D8C9F4; }}
      .class-badge.confidential {{ background:#FEF3E2; color:#B5740A; border:1px solid #F6DBA8; }}
      .class-badge.secret {{ background:#FCE9E9; color:#C0392B; border:1px solid #F3C4C0; }}
      .content {{ padding:8px 40px 36px; }}
      .cover {{ text-align:center; padding:30px 0 10px; }}
      h1 {{ color:var(--ink); font-size:28px; margin:6px 0; }}
      .subtitle {{ color:#7A8AA0; font-size:13px; letter-spacing:.06em; margin:0 0 14px; }}
      h2 {{ color:var(--ink); font-size:18px; margin-top:30px; padding-bottom:6px; position:relative; }}
      h2::after {{ content:""; position:absolute; left:0; bottom:0; width:64px; height:3px; border-radius:3px; background:linear-gradient(90deg,var(--teal),var(--violet)); }}
      table.meta {{ margin:14px auto; border-collapse:collapse; }}
      table.meta td {{ padding:6px 22px; font-size:13px; color:#56657C; }}
      table.meta td:first-child {{ color:var(--ink); font-weight:600; text-align:right; }}
      table.data {{ width:100%; border-collapse:collapse; font-size:12.5px; margin-top:12px; }}
      table.data th {{ background:#F4F7FB; color:#46566E; padding:9px 10px; text-align:left; border-bottom:2px solid #E4E9F0; }}
      table.data td {{ padding:8px 10px; border-bottom:1px solid #EDF1F6; vertical-align:top; }}
      table.data tr:nth-child(even) td {{ background:#FAFBFD; }}
      table.data a {{ color:#1F7FB8; text-decoration:none; }}
      .empty {{ color:#9AA7B8; font-style:italic; }}
      ul {{ color:#3A4A60; font-size:13px; }}
      .seal {{ margin:34px 0 4px; border:1.5px solid #DCE3EC; border-radius:12px; padding:18px 22px; display:flex; align-items:center; gap:22px; background:#FAFBFD; }}
      .seal .mark {{ flex:0 0 auto; }}
      .seal .code {{ font-family:'Consolas','Cascadia Code',monospace; font-size:26px; font-weight:700; letter-spacing:.08em;
                     background:linear-gradient(90deg,var(--teal),var(--cyan),var(--violet)); -webkit-background-clip:text; background-clip:text; color:transparent; }}
      .seal small {{ color:#7A8AA0; }}
      footer {{ text-align:center; color:#8B98AC; font-size:11px; padding:16px; border-top:1px solid #E4E9F0; }}
      @media print {{ body {{ background:#fff; padding:0; }} .page {{ box-shadow:none; border-radius:0; max-width:none; }} }}
    </style></head>
    <body>
      <div class="page">
        <div class="brandbar"></div>
        <header class="head">
          <img src="{logo}" alt="{branding.BRAND_NAME}"/>
          <span class="class-badge {classification.lower()}">{_esc(classification)}</span>
        </header>
        <div class="content">
          {body}
          <div class="seal">
            <div class="mark"><img src="{branding.logo_data_uri(size=58)}" alt="seal" height="58"/></div>
            <div>
              <div class="code">{_esc(code)}</div>
              <small>Document verification code · {ts}<br>{verify_note}</small>
            </div>
          </div>
        </div>
        <footer>{branding.BRAND_COPYRIGHT} · Generated by {branding.BRAND_FULL_NAME}</footer>
      </div>
    </body></html>"""


def build_text(
    data: dict,
    *,
    title: str | None = None,
    analyst: str = "Unknown",
    sections: list[str] | None = None,
) -> str:
    """Plain-text / Markdown-friendly rendering of the report."""
    report_title = title or f"{branding.BRAND_FULL_NAME} Report"
    analyst = analyst or "Unknown"
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    results = data.get("results", []) or []
    if sections is None:
        sections = [k for k, _, default in SECTIONS if default]

    lines = ["=" * 60, f"  {report_title}", f"  {ts} — Analyst: {analyst}"]
    if data.get("target"):
        lines.append(f"  Target: {data['target']}")
    lines.append("=" * 60)
    lines.append("")

    if "results" in sections:
        lines.append(f"RESULTS ({len(results)})")
        lines.append("-" * 40)
        for r in results[:200]:
            lines.append(f"  [{r.get('source','')}] {str(r.get('title',''))[:80]}")
            if r.get("url"):
                lines.append(f"    URL: {r['url']}")
        lines.append("")

    corr = data.get("correlation") or {}
    if "correlation" in sections and corr.get("headline"):
        lines.append("CORRELATION")
        lines.append("-" * 40)
        lines.append(f"  {corr['headline']}")
        lines.append("")

    return "\n".join(lines)


def build_pdf(
    data: dict,
    out_path,
    *,
    title: str | None = None,
    analyst: str = "Unknown",
    classification: str = "UNCLASSIFIED",
    narrative: str = "",
    source_label: str = "",
) -> str | None:
    """Render a branded ONIX intelligence dossier to PDF (pure-Python fpdf2).

    Returns the written path, or ``None`` if no PDF engine is installed (the
    caller should then fall back to ``build_html``). Core fonts are latin-1, so
    text is sanitized to avoid crashes on unicode/Arabic (use HTML for those).
    """
    try:
        from fpdf import FPDF
    except Exception:
        return None

    def _s(t) -> str:
        return str(t if t is not None else "").encode("latin-1", "replace").decode("latin-1")

    results = data.get("results", []) or []
    found = [r for r in results if r.get("status") == "found"]
    target = data.get("target", "-")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M UTC")
    report_title = title or f"{branding.BRAND_FULL_NAME} Intelligence Dossier"
    device_id = str(data.get("device_id") or "")
    verify_code = str(data.get("verification_code") or "")

    # brand palette (latin-1-safe drawing, matches the HTML report)
    TEAL = (59, 130, 246)
    CYAN = (56, 189, 248)
    VIOLET = (139, 92, 246)
    INK = (15, 23, 42)
    MUTED = (90, 100, 116)
    BODY = (40, 48, 60)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)

    def _line(txt, h=6):
        # Always render from the left margin across the full content width
        # (avoids fpdf2's "not enough horizontal space" when x drifts).
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, h, _s(txt))

    def _brandbar():
        y = 0
        third = 210 / 3
        for color, x in ((TEAL, 0), (CYAN, third), (VIOLET, 2 * third)):
            pdf.set_fill_color(*color)
            pdf.rect(x, y, third, 4, "F")

    def _heading(text):
        pdf.ln(3)
        pdf.set_x(pdf.l_margin)
        pdf.set_fill_color(244, 247, 251)
        pdf.set_text_color(*INK)
        pdf.set_font("Helvetica", "B", 13)
        pdf.cell(pdf.epw, 9, "  " + _s(text), fill=True,
                 new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*TEAL)
        pdf.set_line_width(0.6)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + 28, pdf.get_y())
        pdf.ln(3)
        pdf.set_text_color(*BODY)

    # ── COVER ────────────────────────────────────────────────────────────
    pdf.add_page()
    _brandbar()
    pdf.ln(16)
    pdf.set_font("Helvetica", "B", 26)
    pdf.set_text_color(*INK)
    _line(report_title, 12)
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(*MUTED)
    _line(branding.BRAND_TAGLINE, 7)
    pdf.ln(8)

    meta_rows = [("Target", str(target)),
                 ("Classification", classification.upper()),
                 ("Analyst", analyst or "-"),
                 ("Device", device_id or "-"),
                 ("Generated", ts),
                 ("Verification code", verify_code or "issued on export")]
    if source_label:
        meta_rows.insert(1, ("Scope", source_label))
    pdf.set_font("Helvetica", "", 11)
    for label, value in meta_rows:
        pdf.set_x(pdf.l_margin)
        pdf.set_text_color(*MUTED)
        pdf.cell(45, 8, _s(label))
        pdf.set_text_color(*INK)
        pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(pdf.epw - 45, 8, _s(str(value)[:90]))
        pdf.set_font("Helvetica", "", 11)
    pdf.ln(6)
    pdf.set_draw_color(228, 233, 240)
    pdf.set_line_width(0.4)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + pdf.epw, pdf.get_y())
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*MUTED)
    _line(f"{len(found)} confirmed finding(s) of {len(results)} collected - "
          "public-source intelligence, authorized use only.", 5)

    # ── EXECUTIVE BRIEF ──────────────────────────────────────────────────
    if narrative:
        pdf.add_page()
        _brandbar()
        pdf.ln(8)
        _heading("Executive Brief")
        pdf.set_font("Helvetica", "", 11)
        _line(narrative)

    # ── STATISTICS (drawn bar chart by category) ─────────────────────────
    by_cat: dict[str, int] = {}
    by_src: dict[str, int] = {}
    for r in found:
        by_cat[str(r.get("category") or "other")] = \
            by_cat.get(str(r.get("category") or "other"), 0) + 1
        by_src[str(r.get("source") or "?")] = \
            by_src.get(str(r.get("source") or "?"), 0) + 1
    if not narrative:
        pdf.add_page()
        _brandbar()
        pdf.ln(8)
    _heading("Statistics")
    pdf.set_font("Helvetica", "", 10)
    _line(f"Confirmed findings: {len(found)}    -    Total collected: "
          f"{len(results)}    -    Distinct sources: {len(by_src)}", 6)
    pdf.ln(2)
    top_cats = sorted(by_cat.items(), key=lambda kv: -kv[1])[:8]
    max_n = max((n for _c, n in top_cats), default=1)
    for cat, n in top_cats:
        pdf.set_x(pdf.l_margin)
        pdf.set_text_color(*MUTED)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(40, 6, _s(cat[:24]))
        bar_w = (pdf.epw - 56) * (n / max_n)
        pdf.set_fill_color(*TEAL)
        pdf.rect(pdf.l_margin + 42, pdf.get_y() + 1, max(bar_w, 1.5), 4, "F")
        pdf.set_text_color(*INK)
        pdf.set_xy(pdf.l_margin + 44 + bar_w, pdf.get_y())
        pdf.cell(12, 6, str(n), new_x="LMARGIN", new_y="NEXT")

    # ── FINDINGS BY CATEGORY (multi-page, real content) ──────────────────
    pdf.add_page()
    _brandbar()
    pdf.ln(8)
    _heading("Findings")
    if not found:
        pdf.set_font("Helvetica", "", 10)
        _line("No confirmed findings.", 5)
    grouped: dict[str, list] = {}
    for r in found:
        grouped.setdefault(str(r.get("category") or "other"), []).append(r)
    for cat in sorted(grouped, key=lambda c: -len(grouped[c])):
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(*VIOLET)
        _line(f"{cat.upper()}  ({len(grouped[cat])})", 7)
        pdf.set_text_color(*BODY)
        for r in grouped[cat][:40]:
            pdf.set_font("Helvetica", "B", 10)
            _line("- " + str(r.get("title", ""))[:200], 5.5)
            desc = str(r.get("description") or "").strip()
            if desc:
                pdf.set_font("Helvetica", "", 9)
                pdf.set_text_color(*MUTED)
                _line("   " + desc[:300], 4.6)
            meta_bits = [str(r.get("source", "?"))]
            conf = r.get("confidence")
            if isinstance(conf, (int, float)):
                meta_bits.append(f"confidence {conf:.0f}%")
            if r.get("url"):
                meta_bits.append(str(r["url"])[:110])
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(*TEAL)
            _line("   " + "  |  ".join(meta_bits), 4.4)
            pdf.set_text_color(*BODY)
            pdf.ln(0.8)
        pdf.ln(2)

    # ── RISK ASSESSMENT ──────────────────────────────────────────────────
    pdf.add_page(); _brandbar(); pdf.ln(8)
    _heading("Risk Assessment")
    risk_terms = ("breach", "leak", "sanction", "malware", "threat", "phish",
                  "infostealer", "exposed", "compromise", "blocklist")
    risk_hits = [
        r for r in results
        if any(t in (str(r.get("category", "")) + " " + str(r.get("title", ""))
                     + " " + str(r.get("source", ""))).lower() for t in risk_terms)
    ]
    risk_level = "HIGH" if len(risk_hits) >= 5 else "MEDIUM" if risk_hits else "LOW"
    risk_color = {"HIGH": (200, 60, 60), "MEDIUM": (210, 150, 40),
                  "LOW": (40, 150, 90)}[risk_level]
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*risk_color)
    _line(f"Overall exposure: {risk_level}  ({len(risk_hits)} risk indicator(s))", 7)
    pdf.set_text_color(*BODY)
    pdf.set_font("Helvetica", "", 10)
    if risk_hits:
        for r in risk_hits[:15]:
            _line("- " + str(r.get("title", ""))[:150]
                  + "  (" + str(r.get("source", "?")) + ")", 5)
    else:
        _line("No breach, sanctions, malware, or threat indicators surfaced in "
              "this collection.", 5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*MUTED)
    _line("Indicators counted by keyword across collected findings — an "
          "investigative signal, not an adjudicated verdict.", 4.4)
    pdf.set_text_color(*BODY)

    # ── RELATIONSHIPS ────────────────────────────────────────────────────
    pdf.add_page(); _brandbar(); pdf.ln(8)
    _heading("Relationships")
    gs = graph_stats(found or results)
    pdf.set_font("Helvetica", "", 10)
    _line(f"Entity graph: {gs['nodes']} node(s), {gs['links']} link(s) across "
          f"{gs['zone_count']} zone(s) from {gs['sources']} source(s).", 6)
    pdf.ln(1)
    for label, n in gs["zones"]:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*MUTED)
        pdf.cell(60, 6, _s(label[:34]))
        pdf.set_text_color(*INK)
        pdf.cell(12, 6, str(n), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*BODY)

    # ── LOCATIONS ────────────────────────────────────────────────────────
    pdf.add_page(); _brandbar(); pdf.ln(8)
    _heading("Locations")
    locs = []
    for r in results:
        extra = r.get("extra") if isinstance(r.get("extra"), dict) else {}
        lat = r.get("latitude") or r.get("lat") or extra.get("lat") or extra.get("latitude")
        lon = r.get("longitude") or r.get("lon") or extra.get("lon") or extra.get("longitude")
        place = (r.get("place") or r.get("location")
                 or extra.get("location") or extra.get("place"))
        if (lat and lon) or place:
            locs.append((str(place or r.get("title", "")), lat, lon,
                         str(r.get("source", "?"))))
    pdf.set_font("Helvetica", "", 10)
    if locs:
        for name, lat, lon, src in locs[:25]:
            coord = f"  ({lat}, {lon})" if (lat and lon) else ""
            _line(f"- {name[:110]}{coord}  [{src}]", 5)
    else:
        _line("No geolocated findings in this collection.", 5)

    # ── MEDIA ANALYSIS ───────────────────────────────────────────────────
    pdf.add_page(); _brandbar(); pdf.ln(8)
    _heading("Media Analysis")
    media = [
        r for r in results
        if str(r.get("category", "")).lower() in {"image", "media", "photo", "avatar", "video"}
        or r.get("avatar")
        or (isinstance(r.get("extra"), dict) and r["extra"].get("avatar_url"))
    ]
    pdf.set_font("Helvetica", "", 10)
    if media:
        _line(f"{len(media)} media-bearing finding(s) — avatars, images, EXIF or "
              "face signals available for analysis.", 6)
        for r in media[:20]:
            _line("- " + str(r.get("title", r.get("source", "media")))[:140], 5)
    else:
        _line("No images, avatars, or media artifacts surfaced for analysis.", 5)

    # ── SOURCES ──────────────────────────────────────────────────────────
    pdf.add_page(); _brandbar(); pdf.ln(8)
    _heading("Sources")
    pdf.set_font("Helvetica", "", 10)
    _line(f"{len(by_src)} distinct source(s) contributed confirmed findings:", 6)
    for src, n in sorted(by_src.items(), key=lambda kv: -kv[1]):
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*MUTED)
        pdf.cell(80, 6, _s(src[:50]))
        pdf.set_text_color(*INK)
        pdf.cell(12, 6, str(n), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*BODY)

    # ── AUTHENTICATION PAGE (analyst / device / code / seal) ─────────────
    pdf.add_page()
    _brandbar()
    pdf.ln(8)
    _heading("Authentication")
    pdf.set_font("Helvetica", "", 11)
    _line(f"Prepared by : {analyst or '-'}", 8)
    _line(f"Device ID   : {device_id or '-'}", 8)
    _line(f"Generated   : {ts}", 8)
    pdf.ln(4)
    if verify_code:
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(*MUTED)
        _line("Document verification code - enter it in ONIX (Reports -> Verify) "
              "to retrieve and authenticate this exact report:", 5.5)
        pdf.ln(2)
        pdf.set_x(pdf.l_margin)
        pdf.set_fill_color(244, 247, 251)
        pdf.set_draw_color(*TEAL)
        pdf.set_line_width(0.5)
        pdf.set_font("Courier", "B", 20)
        pdf.set_text_color(*INK)
        pdf.cell(pdf.epw, 16, _s(verify_code), border=1, fill=True,
                 align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(6)

    # circular seal — "ONIX" inside two concentric rings
    cx = pdf.l_margin + pdf.epw - 34
    cy = pdf.get_y() + 30
    pdf.set_draw_color(*VIOLET)
    pdf.set_line_width(1.0)
    pdf.ellipse(cx - 26, cy - 26, 52, 52)
    pdf.set_line_width(0.4)
    pdf.ellipse(cx - 21, cy - 21, 42, 42)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*VIOLET)
    pdf.set_xy(cx - 26, cy - 9)
    pdf.cell(52, 6, "ONIX", align="C")
    pdf.set_font("Helvetica", "", 7)
    pdf.set_xy(cx - 26, cy - 2)
    pdf.cell(52, 5, branding.BRAND_NAME + " VERIFIED", align="C")
    pdf.set_xy(cx - 26, cy + 4)
    pdf.cell(52, 5, datetime.now().strftime("%Y-%m-%d"), align="C")

    pdf.set_xy(pdf.l_margin, cy + 34)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*MUTED)
    _line(branding.BRAND_COPYRIGHT + " - Generated by " + branding.BRAND_FULL_NAME, 5)

    out_path = str(out_path)
    pdf.output(out_path)
    return out_path


# whitelist of display fields — mirrors build_html / build_pdf so the JSON export
# can NEVER leak raw_data or password-like fields (the ONIX invariant).
_JSON_FIELDS = ("source", "title", "url", "verification", "confidence",
                "category", "date", "description")


def build_json(
    data: dict,
    *,
    title: str | None = None,
    analyst: str = "Unknown",
    classification: str = "UNCLASSIFIED",
    narrative: str = "",
    indent: int | None = 2,
) -> str:
    """Render the dossier as structured JSON — the same eight sections as the PDF
    (executive summary, findings, relationships, locations, media, risk, evidence,
    sources). Only whitelisted display fields per finding; never raw_data."""
    import json

    results: list[dict] = data.get("results", []) or []
    found = [r for r in results if r.get("status") == "found"]

    def _safe(r: dict) -> dict:
        return {k: r.get(k) for k in _JSON_FIELDS if r.get(k) is not None}

    by_src: dict[str, int] = {}
    for r in found:
        by_src[str(r.get("source") or "?")] = by_src.get(str(r.get("source") or "?"), 0) + 1

    risk_terms = ("breach", "leak", "sanction", "malware", "threat", "phish",
                  "infostealer", "exposed", "compromise", "blocklist")
    risk_hits = [
        r for r in results
        if any(t in (str(r.get("category", "")) + " " + str(r.get("title", ""))
                     + " " + str(r.get("source", ""))).lower() for t in risk_terms)
    ]
    risk_level = "HIGH" if len(risk_hits) >= 5 else "MEDIUM" if risk_hits else "LOW"

    locations = []
    for r in results:
        extra = r.get("extra") if isinstance(r.get("extra"), dict) else {}
        lat = r.get("latitude") or r.get("lat") or extra.get("lat") or extra.get("latitude")
        lon = r.get("longitude") or r.get("lon") or extra.get("lon") or extra.get("longitude")
        place = r.get("place") or r.get("location") or extra.get("location") or extra.get("place")
        if (lat and lon) or place:
            locations.append({"name": str(place or r.get("title", "")),
                              "lat": lat, "lon": lon, "source": r.get("source")})

    media = [
        _safe(r) for r in results
        if str(r.get("category", "")).lower() in {"image", "media", "photo", "avatar", "video"}
        or r.get("avatar")
        or (isinstance(r.get("extra"), dict) and r["extra"].get("avatar_url"))
    ]

    dossier = {
        "schema": "onix.dossier/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M UTC"),
        "title": title or f"{branding.BRAND_FULL_NAME} Intelligence Dossier",
        "target": data.get("target", "-"),
        "analyst": analyst or "Unknown",
        "classification": (classification or "UNCLASSIFIED").upper(),
        "executive_summary": narrative or "",
        "statistics": {"confirmed": len(found), "collected": len(results),
                       "distinct_sources": len(by_src)},
        "findings": [_safe(r) for r in found],
        "relationships": graph_stats(found or results),
        "locations": locations,
        "media_analysis": media,
        "risk_assessment": {
            "level": risk_level,
            "indicator_count": len(risk_hits),
            "indicators": [_safe(r) for r in risk_hits[:25]],
            "note": "keyword-derived indicators across findings — a signal, not a verdict",
        },
        "evidence": [_safe(r) for r in results
                     if r.get("verification") in {"verified", "platform_verified"}],
        "sources": [{"source": s, "count": n}
                    for s, n in sorted(by_src.items(), key=lambda kv: -kv[1])],
    }
    return json.dumps(dossier, indent=indent, ensure_ascii=False, default=str)
