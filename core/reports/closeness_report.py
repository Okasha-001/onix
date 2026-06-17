"""
ONIX — Closeness Tree Report (branded, self-contained HTML)
===========================================================

Renders an engagement closeness tree (``core.intelligence.engagement_tree``)
as a polished, bilingual, offline HTML report: ranked percentage bars per
person, level grouping (inner circle → peripheral), the signals behind every
number (comments / likes / reposts / conversation depth), reciprocity evidence
and the deep-mode face-match corroboration when present.

Also exposes ``closeness_graph(tree)`` → (nodes, edges) for the interactive
vis-network export (``core.reports.graph_html.write_graph_html``), so every
closeness run can ship both a readable report and an explorable graph.
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from core import branding

_LEVEL_COLORS = {"inner": "#16A34A", "close": "#3B82F6",
                 "familiar": "#F59E0B", "peripheral": "#94A3B8"}
_LEVEL_TITLES = {"inner": ("Inner circle", "الدائرة المقرّبة"),
                 "close": ("Close", "قريب"),
                 "familiar": ("Familiar", "معتاد"),
                 "peripheral": ("Peripheral", "هامشي")}


def _esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _peer_card(p: dict) -> str:
    color = _LEVEL_COLORS.get(p.get("level", "peripheral"), "#94A3B8")
    sig = p.get("signals") or {}
    chips = []
    if sig.get("comments"):
        chips.append(f"💬 {sig['comments']} comment(s)")
    if sig.get("likes"):
        chips.append(f"❤️ {sig['likes']} like(s)")
    if sig.get("reposts"):
        chips.append(f"🔁 {sig['reposts']} repost(s)")
    if sig.get("mentions"):
        chips.append(f"@ {sig['mentions']} mention(s)")
    if sig.get("co_comments"):
        chips.append(f"🧵 {sig['co_comments']} shared thread(s)")
    if sig.get("conversation_depth"):
        chips.append(f"↳ conversation depth +{sig['conversation_depth']}")
    chip_html = "".join(f'<span class="chip">{_esc(c)}</span>' for c in chips)

    extras = []
    if p.get("reciprocal"):
        extras.append(f'<div class="recip">⇄ Mutual tie — {_esc(p.get("reciprocity_evidence"))}</div>')
    face = p.get("face") or {}
    if face.get("checked"):
        if face.get("same_person"):
            extras.append(f'<div class="face hit">🧑‍🦱 Face match on avatar — similarity '
                          f'{_esc(face.get("similarity"))} (same person)</div>')
        else:
            extras.append(f'<div class="face">🧑‍🦱 Avatar checked — '
                          f'{_esc(face.get("note") or "no match")}</div>')
    samples = "".join(f'<div class="quote">“{_esc(s)}”</div>'
                      for s in (p.get("samples") or [])[:2])
    avatar = (f'<img class="avatar" src="{_esc(p["avatar"])}" alt=""/>'
              if p.get("avatar") else '<div class="avatar ph"></div>')
    display = f' <span class="display">({_esc(p["display"])})</span>' if p.get("display") else ""

    return f"""
    <div class="peer">
      <div class="peer-head">
        {avatar}
        <div class="who">
          <div class="handle">@{_esc(p.get('handle'))}{display}</div>
          <div class="chips">{chip_html}</div>
        </div>
        <div style="text-align:right">
          <div class="pct" style="color:{color}">{p.get('relationship', p.get('pct', 0)):g}%</div>
          <div class="conf">confidence {p.get('confidence', 0):g}%</div>
        </div>
      </div>
      <div class="bar"><div class="fill" style="width:{min(100, p.get('relationship', p.get('pct', 0))):g}%;
           background:{color}"></div></div>
      {''.join(extras)}
      {samples}
    </div>"""


def build_closeness_html(tree: dict) -> str:
    tree = tree or {}
    target = _esc(tree.get("target") or "—")
    counts = tree.get("counts") or {}
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    peers = tree.get("peers") or []

    sections = []
    for level, _floor in (("inner", 70), ("close", 40), ("familiar", 15),
                          ("peripheral", 0)):
        members = [p for p in peers if p.get("level") == level]
        if not members:
            continue
        en, ar = _LEVEL_TITLES[level]
        color = _LEVEL_COLORS[level]
        cards = "".join(_peer_card(p) for p in members)
        sections.append(f"""
        <section>
          <h2 style="border-color:{color}"><span style="color:{color}">●</span>
            {en} <span class="ar">{ar}</span>
            <span class="count">{len(members)}</span></h2>
          {cards}
        </section>""")

    by_kind = counts.get("by_kind") or {}
    kind_bits = " · ".join(f"{k}: {v}" for k, v in sorted(by_kind.items()))
    notes = "".join(f'<div class="note">ℹ️ {_esc(n)}</div>'
                    for n in (tree.get("notes") or []))
    face_sweep = tree.get("face_sweep") or {}
    face_line = (f' · deep face check: {face_sweep.get("matched", 0)} match(es) of '
                 f'{face_sweep.get("checked", 0)} avatars' if face_sweep else "")
    post = _esc(tree.get("post_text") or "")
    post_html = f'<div class="post">“{post}”</div>' if post else ""

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Closeness Tree — {target}</title>
<style>
  :root {{ --teal:{branding.BRAND_TEAL}; --cyan:{branding.BRAND_CYAN};
           --violet:{branding.BRAND_VIOLET}; }}
  * {{ box-sizing:border-box; }}
  body {{ background:#EEF2F7; color:#1B2B3F; font-family:'Segoe UI',Arial,sans-serif;
          margin:0; padding:32px; }}
  .page {{ max-width:860px; margin:0 auto; background:#fff; border-radius:14px;
           box-shadow:0 10px 40px rgba(11,31,58,.12); overflow:hidden; }}
  .brandbar {{ height:6px;
               background:linear-gradient(90deg,var(--teal),var(--cyan) 55%,var(--violet)); }}
  header {{ padding:26px 36px 10px; }}
  h1 {{ margin:0 0 4px; font-size:24px; }}
  .sub {{ color:#5B6B82; font-size:13px; }}
  .post {{ margin:12px 36px 0; padding:10px 14px; background:#F4F7FB;
           border-left:3px solid var(--cyan); border-radius:6px; color:#33455E;
           font-size:13px; }}
  .stats {{ margin:14px 36px 0; font-size:13px; color:#33455E; }}
  .note {{ margin:10px 36px 0; padding:8px 12px; background:#FFF7E8;
           border:1px solid #F2D9A6; border-radius:6px; font-size:12.5px; }}
  section {{ padding:8px 36px 4px; }}
  h2 {{ font-size:15px; border-bottom:2px solid #E4E9F0; padding-bottom:6px;
        display:flex; align-items:center; gap:8px; }}
  h2 .ar {{ color:#5B6B82; font-weight:400; }}
  h2 .count {{ margin-inline-start:auto; background:#F1F5F9; border-radius:10px;
               padding:1px 10px; font-size:12px; color:#475569; }}
  .peer {{ padding:10px 0 14px; border-bottom:1px dashed #E8EDF4; }}
  .peer-head {{ display:flex; align-items:center; gap:12px; }}
  .avatar {{ width:38px; height:38px; border-radius:50%; object-fit:cover;
             background:#E2E8F0; }}
  .avatar.ph {{ display:inline-block; }}
  .who {{ flex:1; min-width:0; }}
  .handle {{ font-weight:600; font-size:14px; }}
  .display {{ color:#5B6B82; font-weight:400; font-size:12.5px; }}
  .chips {{ margin-top:3px; }}
  .chip {{ display:inline-block; background:#F1F5F9; border-radius:9px;
           padding:1px 8px; font-size:11.5px; color:#475569; margin:1px 3px 1px 0; }}
  .pct {{ font-size:21px; font-weight:700; min-width:64px; text-align:right; }}
  .conf {{ font-size:11px; color:#7C8BA1; font-weight:600; }}
  .bar {{ height:8px; background:#EDF2F8; border-radius:5px; margin:8px 0 4px;
          overflow:hidden; }}
  .fill {{ height:100%; border-radius:5px; }}
  .recip {{ font-size:12.5px; color:#166534; background:#F0FDF4;
            border:1px solid #BBF7D0; border-radius:6px; padding:5px 9px; margin:5px 0; }}
  .face {{ font-size:12.5px; color:#475569; background:#F8FAFC;
           border:1px solid #E2E8F0; border-radius:6px; padding:5px 9px; margin:5px 0; }}
  .face.hit {{ color:#7C2D12; background:#FFF7ED; border-color:#FED7AA; }}
  .quote {{ font-size:12.5px; color:#5B6B82; margin:4px 0 0 50px; }}
  footer {{ padding:18px 36px; color:#7C8BA1; font-size:11.5px;
            border-top:1px solid #E4E9F0; margin-top:14px; }}
</style></head><body>
<div class="page">
  <div class="brandbar"></div>
  <header>
    <h1>Closeness Tree — @{target}</h1>
    <div class="sub">{branding.BRAND_FULL_NAME} · engagement-derived relationship
      strength · {_esc(tree.get('platform') or '')} · generated {ts}</div>
  </header>
  {post_html}
  <div class="stats"><b>{counts.get('engagers', 0)}</b> people engaged ·
    <b>{counts.get('events', 0)}</b> interactions ({_esc(kind_bits)}) ·
    <b>{counts.get('reciprocal', 0)}</b> mutual tie(s){face_line}</div>
  {notes}
  {''.join(sections)}
  <footer>{branding.BRAND_COPYRIGHT} · Relationship % is an absolute,
    engagement-derived tie strength; confidence % is how much evidence backs it
    — investigative leads, not proof of real-world relationships.</footer>
</div>
</body></html>"""


def write_closeness_html(tree: dict, out_path) -> str:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_closeness_html(tree), encoding="utf-8")
    return str(path)


def closeness_graph(tree: dict):
    """Tree → (nodes, edges) for the interactive vis-network HTML export."""
    tree = tree or {}
    target = str(tree.get("target") or "target")
    nodes = [{"id": f"@{target}", "label": f"@{target}", "color": "#8B5CF6",
              "size": 34, "title": "target", "corroborated": True}]
    edges = []
    for p in (tree.get("peers") or []):
        h = f"@{p.get('handle')}"
        pct = p.get("pct", 0)
        face = (p.get("face") or {}).get("same_person")
        title_bits = [f"closeness {pct:g}%"]
        sig = p.get("signals") or {}
        if sig.get("comments"):
            title_bits.append(f"{sig['comments']} comments")
        if sig.get("likes"):
            title_bits.append(f"{sig['likes']} likes")
        if p.get("reciprocal"):
            title_bits.append("mutual")
        if face:
            title_bits.append("FACE MATCH")
        nodes.append({
            "id": h, "label": f"{h} ({pct:g}%)",
            "color": _LEVEL_COLORS.get(p.get("level"), "#94A3B8"),
            "size": 10 + int(pct / 5),
            "title": " · ".join(title_bits),
            "corroborated": bool(p.get("reciprocal") or face),
        })
        edges.append({"from": f"@{target}", "to": h,
                      "weight": max(1, int(pct / 10))})
    return nodes, edges
