"""
ONIX — Social Deep-Dive Report (MK-3, branded, self-contained)
==============================================================

Renders a ``compose_deep_dive`` result (``core.intelligence.deep_dive``) into the
MK-3 "Deep Dive Report":

  * ``build_deep_dive_html``   — a polished, bilingual, offline HTML dashboard:
        header (target / platform / duration / verdict), stat cards, the weighted
        relationship tree as ranked % bars with evidence, a media-intelligence
        section (cars / brands / scenes / GPS locations), an interaction-pattern
        panel and a monthly activity timeline.
  * ``deep_dive_graph``        — (nodes, edges) for the interactive vis-network
        export (``core.reports.graph_html.write_graph_html``).
  * ``build_deep_dive_pdf``    — a branded fpdf2 PDF with an *organised* media
        analysis table (cars / people / locations) — the MK-3 DoD #4. Core fonts
        are latin-1, so the PDF is English-labelled (use the HTML for Arabic).
  * ``write_deep_dive_pack``   — convenience: write HTML + graph + PDF at once.

Every value comes from the deep-dive result, which itself comes from real model
runs — nothing here invents data; empty sections render an honest note.
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from core import branding

_TIER_COLORS = {"close_friend": "#16A34A", "friend": "#3B82F6",
                "acquaintance": "#F59E0B", "peripheral": "#94A3B8"}
_TIER_TITLES = {"close_friend": ("Close friend", "صديق مقرّب"),
                "friend": ("Friend", "صديق"),
                "acquaintance": ("Acquaintance", "معرفة"),
                "peripheral": ("Peripheral", "هامشي")}
_MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def _stat_card(value, label_en: str, label_ar: str, accent: str) -> str:
    return f"""<div class="card">
      <div class="num" style="color:{accent}">{_esc(value)}</div>
      <div class="lbl">{_esc(label_en)}<span class="ar"> · {_esc(label_ar)}</span></div>
    </div>"""


def _rel_row(rel: dict) -> str:
    tier = rel.get("type", "peripheral")
    color = _TIER_COLORS.get(tier, "#94A3B8")
    pct = round(float(rel.get("strength", 0)) * 100, 1)
    ev = rel.get("evidence") or {}
    chips = []
    if ev.get("comments_exchanged"):
        chips.append(f"💬 {ev['comments_exchanged']} comment(s)")
    if ev.get("likes_given"):
        chips.append(f"❤️ {ev['likes_given']} like(s)")
    if ev.get("photos_together"):
        chips.append(f"📸 {ev['photos_together']} photo(s) together")
    if ev.get("mutual_friends"):
        chips.append(f"👥 {ev['mutual_friends']} mutual")
    if ev.get("active_months"):
        chips.append(f"🗓 {ev['active_months']} active month(s)")
    if ev.get("reciprocal"):
        chips.append("⇄ reciprocal")
    chip_html = "".join(f'<span class="chip">{_esc(c)}</span>' for c in chips)
    en, ar = _TIER_TITLES.get(tier, (tier, tier))
    return f"""<div class="peer">
      <div class="peer-head">
        <div class="who"><div class="name">{_esc(rel.get('person'))}</div>
          <div class="chips">{chip_html}</div></div>
        <div style="text-align:right">
          <div class="pct" style="color:{color}">{pct:g}%</div>
          <div class="tier" style="color:{color}">{_esc(en)} <span class="ar">{_esc(ar)}</span></div>
        </div>
      </div>
      <div class="bar"><div class="fill" style="width:{min(100, pct):g}%;background:{color}"></div></div>
    </div>"""


def _media_section(media: dict) -> str:
    analyzed = media.get("analyzed", 0)
    if not analyzed:
        return ('<section><h2><span style="color:#8B5CF6">●</span> Media Intelligence '
                '<span class="ar">تحليل الوسائط</span></h2>'
                '<div class="empty">No images were supplied for media analysis. '
                'Provide photo paths to detect cars / people / brands / GPS locations.</div></section>')
    rows = []
    cars = media.get("cars") or []
    brands = media.get("brands") or []
    scenes = media.get("scenes") or []
    if cars:
        rows.append("<tr><td>🚗 Cars</td><td>" +
                    ", ".join(f"{_esc(b)} ×{n}" for b, n in cars) + "</td></tr>")
    if media.get("people_photos"):
        rows.append(f"<tr><td>👤 People</td><td>{media['people_photos']} photo(s) "
                    "with one or more people</td></tr>")
    if brands:
        rows.append("<tr><td>🏷️ Brands</td><td>" +
                    ", ".join(f"{_esc(b)} ×{n}" for b, n in brands) + "</td></tr>")
    if scenes:
        rows.append("<tr><td>🌆 Scenes</td><td>" +
                    ", ".join(f"{_esc(s)} ×{n}" for s, n in scenes) + "</td></tr>")
    locs = media.get("locations") or []
    if locs:
        loc_items = "".join(
            f'<li><a href="{_esc(l.get("maps_url"))}" target="_blank">'
            f'{l["lat"]:.5f}, {l["lon"]:.5f}</a>'
            f'{" · " + _esc(l.get("camera")) if l.get("camera") else ""}'
            f'{" · " + _esc(l.get("captured_at")) if l.get("captured_at") else ""}</li>'
            for l in locs)
        rows.append(f'<tr><td>📍 GPS</td><td><ul class="locs">{loc_items}</ul></td></tr>')
    notes = "".join(f'<div class="note">ℹ️ {_esc(n)}</div>' for n in (media.get("notes") or []))
    body = ("<table class='media'>" + "".join(rows) + "</table>") if rows else \
           "<div class='empty'>No cars / people / brands / GPS surfaced in the supplied images.</div>"
    return (f'<section><h2><span style="color:#8B5CF6">●</span> Media Intelligence '
            f'<span class="ar">تحليل الوسائط</span> '
            f'<span class="count">{analyzed} image(s)</span></h2>{body}{notes}</section>')


def _patterns_section(pat: dict) -> str:
    if not pat or (not pat.get("conversations_observed") and not any((pat.get("by_month") or {}).values())):
        return ""
    months = pat.get("by_month") or {}
    bars = ""
    if months:
        peak = max(months.values()) or 1
        cells = "".join(
            f'<div class="mcell"><div class="mbar" style="height:{int(40 * months.get(str(m), 0) / peak)}px">'
            f'</div><div class="mlbl">{_MONTHS[m]}</div></div>'
            for m in range(1, 13))
        bars = f'<div class="months">{cells}</div>'
    season = pat.get("seasonal") or {}
    season_bits = " · ".join(f"{k.split('(')[0]}: {v}" for k, v in season.items() if v)
    return f"""<section><h2><span style="color:#8B5CF6">●</span> Interaction Patterns
        <span class="ar">أنماط التفاعل</span></h2>
      <div class="pat">Style: <b>{_esc(pat.get('initiation_style'))}</b> ·
        target initiates {int(float(pat.get('initiation_ratio', 0)) * 100)}% ·
        {pat.get('conversations_observed', 0)} conversation(s) ·
        peak hour {_esc(pat.get('peak_hour_utc'))} UTC</div>
      {f'<div class="pat season">{_esc(season_bits)}</div>' if season_bits else ''}
      {bars}
    </section>"""


def build_deep_dive_html(result: dict) -> str:
    result = result or {}
    target = _esc(result.get("target") or "—")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    stats = result.get("stats") or {}
    tree = result.get("relationship_tree") or {}
    rels = tree.get("relationships") or []
    verdict = ("Intelligence produced" if result.get("status") == "found"
               else "No public engagement could be derived")

    cards = "".join([
        _stat_card(stats.get("people_scored", 0), "People scored", "أشخاص", "#3B82F6"),
        _stat_card(stats.get("close_ties", 0), "Close ties", "علاقات قوية", "#16A34A"),
        _stat_card(stats.get("comments", 0), "Comments", "تعليقات", "#8B5CF6"),
        _stat_card(stats.get("interactions", 0), "Interactions", "تفاعلات", "#38BDF8"),
        _stat_card(stats.get("photos_analyzed", 0), "Photos", "صور", "#F59E0B"),
        _stat_card(stats.get("cars_detected", 0), "Cars", "سيارات", "#EF4444"),
        _stat_card(stats.get("locations", 0), "Locations", "أماكن", "#0EA5E9"),
        _stat_card(stats.get("people_in_photos", 0), "People in photos", "أشخاص بالصور", "#A855F7"),
    ])

    rel_rows = "".join(_rel_row(r) for r in rels[:25]) if rels else \
        ('<div class="empty">No relationships were scored. Provide a collected '
         'engagement bundle, photos, or a username with public keyless activity.</div>')

    depth2 = result.get("depth2") or {}
    bridges = depth2.get("likely_bridges") or []
    depth_html = ""
    if bridges:
        depth_html = (f'<section><h2><span style="color:#8B5CF6">●</span> Depth-2 Expansion '
                      f'<span class="ar">المستوى الثاني</span></h2>'
                      f'<div class="pat">Likely bridges (high shared-context): '
                      f'<b>{_esc(", ".join(bridges))}</b>. '
                      f'{depth2.get("tier1_count", 0)} tier-1 node(s) expandable.</div></section>')

    notes = "".join(f'<div class="note">ℹ️ {_esc(n)}</div>' for n in (result.get("notes") or []))
    sources = result.get("sources") or []
    src_line = (" · sources: " + _esc(", ".join(sources))) if sources else ""

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Deep Dive — {target}</title>
<style>
  :root {{ --teal:{branding.BRAND_TEAL}; --cyan:{branding.BRAND_CYAN};
           --violet:{branding.BRAND_VIOLET}; }}
  * {{ box-sizing:border-box; }}
  body {{ background:#EEF2F7; color:#1B2B3F; font-family:'Segoe UI',Arial,sans-serif;
          margin:0; padding:32px; }}
  .page {{ max-width:960px; margin:0 auto; background:#fff; border-radius:14px;
           box-shadow:0 10px 40px rgba(11,31,58,.12); overflow:hidden; }}
  .brandbar {{ height:6px;
               background:linear-gradient(90deg,var(--teal),var(--cyan) 55%,var(--violet)); }}
  header {{ padding:26px 36px 6px; }}
  h1 {{ margin:0 0 4px; font-size:25px; }}
  .sub {{ color:#5B6B82; font-size:13px; }}
  .verdict {{ display:inline-block; margin:10px 0 0; padding:4px 12px; border-radius:20px;
              font-size:12.5px; font-weight:600;
              background:#ECFDF5; color:#047857; border:1px solid #A7F3D0; }}
  .verdict.no {{ background:#FEF2F2; color:#B91C1C; border-color:#FECACA; }}
  .cards {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; padding:18px 36px 6px; }}
  .card {{ background:#F8FAFC; border:1px solid #E7EDF4; border-radius:11px; padding:14px 12px;
           text-align:center; }}
  .num {{ font-size:26px; font-weight:800; }}
  .lbl {{ font-size:11.5px; color:#5B6B82; margin-top:2px; }}
  .lbl .ar {{ color:#90A0B5; }}
  section {{ padding:10px 36px 4px; }}
  h2 {{ font-size:15px; border-bottom:2px solid #E4E9F0; padding-bottom:6px;
        display:flex; align-items:center; gap:8px; }}
  h2 .ar {{ color:#5B6B82; font-weight:400; }}
  h2 .count {{ margin-inline-start:auto; background:#F1F5F9; border-radius:10px;
               padding:1px 10px; font-size:12px; color:#475569; }}
  .peer {{ padding:9px 0 12px; border-bottom:1px dashed #E8EDF4; }}
  .peer-head {{ display:flex; align-items:center; gap:12px; }}
  .who {{ flex:1; min-width:0; }}
  .name {{ font-weight:600; font-size:14px; }}
  .chips {{ margin-top:3px; }}
  .chip {{ display:inline-block; background:#F1F5F9; border-radius:9px;
           padding:1px 8px; font-size:11.5px; color:#475569; margin:1px 3px 1px 0; }}
  .pct {{ font-size:21px; font-weight:700; min-width:64px; text-align:right; }}
  .tier {{ font-size:11px; font-weight:600; }}
  .tier .ar {{ color:#90A0B5; font-weight:400; }}
  .bar {{ height:8px; background:#EDF2F8; border-radius:5px; margin:8px 0 4px; overflow:hidden; }}
  .fill {{ height:100%; border-radius:5px; }}
  table.media {{ width:100%; border-collapse:collapse; font-size:13px; }}
  table.media td {{ padding:7px 8px; border-bottom:1px solid #EEF2F7; vertical-align:top; }}
  table.media td:first-child {{ width:120px; font-weight:600; color:#33455E; }}
  ul.locs {{ margin:0; padding-left:18px; }}
  .pat {{ font-size:13px; color:#33455E; padding:6px 0; }}
  .pat.season {{ color:#5B6B82; font-size:12.5px; }}
  .months {{ display:flex; align-items:flex-end; gap:6px; height:60px; margin:8px 0; }}
  .mcell {{ flex:1; text-align:center; }}
  .mbar {{ background:linear-gradient(180deg,var(--cyan),var(--teal)); border-radius:3px 3px 0 0;
           min-height:2px; }}
  .mlbl {{ font-size:9.5px; color:#90A0B5; margin-top:3px; }}
  .empty {{ color:#7C8BA1; font-size:13px; padding:10px 0; }}
  .note {{ margin:8px 0 0; padding:8px 12px; background:#FFF7E8; border:1px solid #F2D9A6;
           border-radius:6px; font-size:12.5px; }}
  footer {{ padding:18px 36px; color:#7C8BA1; font-size:11.5px;
            border-top:1px solid #E4E9F0; margin-top:14px; }}
</style></head><body>
<div class="page">
  <div class="brandbar"></div>
  <header>
    <h1>Social Deep Dive — {target}</h1>
    <div class="sub">{branding.BRAND_FULL_NAME} · MK-3 deep-dive ·
      {_esc(result.get('platform') or 'multi-source')} · {result.get('duration_sec', 0)}s
      {src_line} · generated {ts}</div>
    <div class="verdict {'no' if result.get('status') != 'found' else ''}">{_esc(verdict)}</div>
  </header>
  <div class="cards">{cards}</div>
  {notes}
  <section><h2><span style="color:#16A34A">●</span> Relationship Strength Tree
    <span class="ar">شجرة قوة العلاقات</span>
    <span class="count">{len(rels)} people</span></h2>{rel_rows}</section>
  {depth_html}
  {_media_section(result.get('media') or {})}
  {_patterns_section(result.get('interaction_patterns') or {})}
  <footer>{branding.BRAND_COPYRIGHT} · Relationship % is an engagement-derived tie
    strength (comments ×2, likes ×1, co-photos ×10, consistency ×3, mutual ×0.5,
    reciprocity ×1.6) — investigative leads from public data, not proof of
    real-world relationships.</footer>
</div>
</body></html>"""


def deep_dive_graph(result: dict):
    """Deep-dive result → (nodes, edges) for the interactive vis-network export."""
    result = result or {}
    target = str(result.get("target") or "target")
    tid = f"@{target}"
    nodes = [{"id": tid, "label": tid, "color": "#8B5CF6", "size": 36,
              "title": "target", "corroborated": True}]
    edges = []
    for rel in (result.get("relationship_tree") or {}).get("relationships", []):
        person = rel.get("person")
        if not person:
            continue
        pct = round(float(rel.get("strength", 0)) * 100)
        ev = rel.get("evidence") or {}
        bits = [f"strength {pct}%"]
        if ev.get("comments_exchanged"):
            bits.append(f"{ev['comments_exchanged']} comments")
        if ev.get("photos_together"):
            bits.append(f"{ev['photos_together']} co-photos")
        if ev.get("reciprocal"):
            bits.append("reciprocal")
        nodes.append({
            "id": person, "label": f"{person} ({pct}%)",
            "color": _TIER_COLORS.get(rel.get("type"), "#94A3B8"),
            "size": 10 + int(pct / 5), "title": " · ".join(bits),
            "corroborated": bool(ev.get("reciprocal") or ev.get("photos_together")),
        })
        edges.append({"from": tid, "to": person, "weight": max(1, int(pct / 10))})
    return nodes, edges


def build_deep_dive_pdf(result: dict, out_path, *, analyst: str = "ONIX") -> str | None:
    """Branded PDF with an organised media-analysis table (MK-3 DoD #4).

    Returns the written path, or None if fpdf2 is not installed.
    """
    try:
        from fpdf import FPDF
    except Exception:
        return None

    def _s(t) -> str:
        return str(t if t is not None else "").encode("latin-1", "replace").decode("latin-1")

    result = result or {}
    target = result.get("target") or "-"
    stats = result.get("stats") or {}
    tree = result.get("relationship_tree") or {}
    media = result.get("media") or {}
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")

    TEAL, CYAN, VIOLET = (59, 130, 246), (56, 189, 248), (139, 92, 246)
    INK, MUTED, BODY = (15, 23, 42), (90, 100, 116), (40, 48, 60)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)

    def _line(txt, h=6):
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, h, _s(txt))

    def _heading(text):
        pdf.ln(3)
        pdf.set_x(pdf.l_margin)
        pdf.set_fill_color(244, 247, 251)
        pdf.set_text_color(*INK)
        pdf.set_font("Helvetica", "B", 13)
        pdf.cell(pdf.epw, 9, "  " + _s(text), fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*TEAL)
        pdf.set_line_width(0.6)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + 28, pdf.get_y())
        pdf.ln(3)
        pdf.set_text_color(*BODY)

    # cover
    pdf.add_page()
    third = 210 / 3
    for color, x in ((TEAL, 0), (CYAN, third), (VIOLET, 2 * third)):
        pdf.set_fill_color(*color)
        pdf.rect(x, 0, third, 4, "F")
    pdf.ln(16)
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(*INK)
    _line(f"{branding.BRAND_FULL_NAME} — Social Deep Dive", 11)
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(*MUTED)
    _line(branding.BRAND_TAGLINE, 7)
    pdf.ln(6)
    pdf.set_text_color(*BODY)
    pdf.set_font("Helvetica", "", 11)
    for k, v in (("Target", target), ("Platform", result.get("platform") or "multi-source"),
                 ("Analyst", analyst), ("Generated", ts),
                 ("Verdict", "Intelligence produced" if result.get("status") == "found"
                  else "No public engagement derived")):
        _line(f"{k}: {v}", 7)

    # executive stats
    _heading("Executive Summary")
    pdf.set_font("Helvetica", "", 11)
    _line(f"People scored: {stats.get('people_scored', 0)}  |  "
          f"Close ties: {stats.get('close_ties', 0)}  |  "
          f"Comments: {stats.get('comments', 0)}  |  "
          f"Interactions: {stats.get('interactions', 0)}")
    _line(f"Photos analyzed: {stats.get('photos_analyzed', 0)}  |  "
          f"Cars detected: {stats.get('cars_detected', 0)}  |  "
          f"GPS locations: {stats.get('locations', 0)}  |  "
          f"People in photos: {stats.get('people_in_photos', 0)}")

    # top interactors table
    _heading("Top Interactors")
    rels = tree.get("relationships") or []
    if not rels:
        pdf.set_font("Helvetica", "", 11)
        _line("No relationships were scored from the available public data.")
    else:
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_fill_color(244, 247, 251)
        widths = (70, 22, 32, 26, 30)
        for h, w in zip(("Person", "Strength", "Tier", "Co-photos", "Comments"), widths):
            pdf.cell(w, 8, _s(h), border=1, fill=True)
        pdf.ln(8)
        pdf.set_font("Helvetica", "", 10)
        for r in rels[:20]:
            ev = r.get("evidence") or {}
            pdf.cell(widths[0], 7, _s(r.get("person"))[:38], border=1)
            pdf.cell(widths[1], 7, f"{round(float(r.get('strength', 0)) * 100)}%", border=1)
            pdf.cell(widths[2], 7, _s(r.get("type")), border=1)
            pdf.cell(widths[3], 7, str(ev.get("photos_together", 0)), border=1)
            pdf.cell(widths[4], 7, str(ev.get("comments_exchanged", 0)), border=1)
            pdf.ln(7)

    # organised media analysis (the MK-3 DoD #4)
    _heading("Media Analysis")
    pdf.set_font("Helvetica", "", 11)
    if not media.get("analyzed"):
        _line("No images were supplied for media analysis.")
    else:
        _line(f"Images analyzed: {media.get('analyzed', 0)}")
        cars = media.get("cars") or []
        if cars:
            _line("Cars: " + ", ".join(f"{b} x{n}" for b, n in cars))
        if media.get("people_photos"):
            _line(f"People: {media['people_photos']} photo(s) containing people")
        brands = media.get("brands") or []
        if brands:
            _line("Brands: " + ", ".join(f"{b} x{n}" for b, n in brands))
        scenes = media.get("scenes") or []
        if scenes:
            _line("Scenes: " + ", ".join(f"{s} x{n}" for s, n in scenes))
        for loc in (media.get("locations") or []):
            _line(f"GPS: {loc['lat']:.5f}, {loc['lon']:.5f}  ({loc.get('camera') or 'camera n/a'})")
        for n in (media.get("notes") or []):
            _line(f"Note: {n}")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))
    return str(out_path)


def write_deep_dive_html(result: dict, out_path) -> str:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_deep_dive_html(result), encoding="utf-8")
    return str(path)


def write_deep_dive_pack(result: dict, base_path) -> dict:
    """Write HTML + interactive graph + PDF next to ``base_path``. Returns paths."""
    base = str(base_path)
    out: dict = {"html": write_deep_dive_html(result, base + ".html")}
    try:
        from core.reports.graph_html import write_graph_html
        nodes, edges = deep_dive_graph(result)
        g = write_graph_html(nodes, edges, base + "_graph.html",
                             title=f"Deep Dive — {result.get('target')}")
        if g:
            out["graph"] = g
    except Exception:
        pass
    pdf = build_deep_dive_pdf(result, base + ".pdf")
    if pdf:
        out["pdf"] = pdf
    return out
