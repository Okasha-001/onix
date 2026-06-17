"""
ONIX — central brand identity.

One place for the product name, tagline, signature colours and the SVG logo so
the splash screen, sidebar, and generated reports all stay visually consistent.
The logo is pure SVG (vector) so it scales crisply everywhere and embeds cleanly
into HTML reports as a data URI.
"""
from __future__ import annotations

import base64

BRAND_NAME = "ONIX"
BRAND_FULL_NAME = "ONIX Intelligence"
BRAND_TAGLINE = "Open-Source Intelligence Platform"
BRAND_COPYRIGHT = "ONIX Intelligence — Authorized use only"

# Signature gradient (blue -> sky -> violet) — the professional brand accent.
# Used as the single brand accent so the palette never clashes: everything
# else is neutral ink on cool dark/light surfaces.
# Names kept stable (BRAND_TEAL/BRAND_CYAN) so existing imports don't break.
BRAND_TEAL = "#3B82F6"   # blue (primary accent)
BRAND_CYAN = "#38BDF8"   # sky (mid stop)
BRAND_VIOLET = "#8B5CF6"
BRAND_INK = "#0D1117"


def logo_svg(size: int = 96, with_wordmark: bool = False) -> str:
    """Return the ONIX emblem as an SVG string.

    The mark is an orbital "eye of intelligence": concentric rings around a
    focal node, drawn with the brand gradient. Set ``with_wordmark`` for the
    horizontal lockup (emblem + ONIX wordmark) used in report headers.
    """
    grad = f"""
      <defs>
        <linearGradient id="onixGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="{BRAND_TEAL}"/>
          <stop offset="55%" stop-color="{BRAND_CYAN}"/>
          <stop offset="100%" stop-color="{BRAND_VIOLET}"/>
        </linearGradient>
      </defs>"""

    emblem = f"""
      <g fill="none" stroke="url(#onixGrad)" stroke-width="3">
        <circle cx="50" cy="50" r="34" opacity="0.35"/>
        <circle cx="50" cy="50" r="24" opacity="0.65"/>
        <ellipse cx="50" cy="50" rx="44" ry="17" opacity="0.45"
                 transform="rotate(35 50 50)"/>
        <ellipse cx="50" cy="50" rx="44" ry="17" opacity="0.45"
                 transform="rotate(-35 50 50)"/>
      </g>
      <circle cx="50" cy="50" r="9" fill="url(#onixGrad)"/>"""

    if not with_wordmark:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="0 0 100 100">{grad}{emblem}</svg>'
        )

    w = int(size * 3.4)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{size}" '
        f'viewBox="0 0 340 100">{grad}'
        f'<g>{emblem}</g>'
        f'<text x="116" y="58" font-family="Segoe UI, Arial, sans-serif" '
        f'font-size="46" font-weight="700" fill="url(#onixGrad)" '
        f'letter-spacing="6">ONIX</text>'
        f'<text x="118" y="78" font-family="Segoe UI, Arial, sans-serif" '
        f'font-size="12" fill="#9AA7B8" letter-spacing="3">'
        f'INTELLIGENCE PLATFORM</text>'
        f'</svg>'
    )


def logo_data_uri(size: int = 96, with_wordmark: bool = False) -> str:
    """Base64 data URI of the logo SVG, ready for an HTML <img src=...>."""
    svg = logo_svg(size=size, with_wordmark=with_wordmark)
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"
