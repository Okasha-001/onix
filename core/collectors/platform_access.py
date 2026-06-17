"""
ONIX — Platform access reality (honest by design)
=================================================

Some platforms simply cannot be read **keyless**: Facebook, Instagram, X,
TikTok, LinkedIn, Snapchat all serve a login/bot wall to anonymous clients, so a
keyless OSINT tool gets nothing real from them. ONIX never fabricates engagement
to hide that — instead it says so plainly and points the analyst at the
platforms it *can* read for free.

This single helper is the source of truth so every surface (interaction models,
deep dive, watchlist, the model runner) gives the **same** honest message instead
of a confusing "No data".
"""
from __future__ import annotations

# platform display name -> domain / handle markers that identify it
_LOGIN_WALLED: dict[str, tuple[str, ...]] = {
    "Facebook": ("facebook.com", "fb.com", "fb.me", "fb.watch"),
    "Instagram": ("instagram.com", "instagr.am", "ig.me"),
    "X (Twitter)": ("twitter.com", "x.com", "t.co"),
    "TikTok": ("tiktok.com", "vt.tiktok"),
    "LinkedIn": ("linkedin.com", "lnkd.in"),
    "Snapchat": ("snapchat.com", "snap.com"),
    "WhatsApp": ("wa.me", "whatsapp.com", "chat.whatsapp"),
    "Threads": ("threads.net",),
}

# the keyless platforms whose interactions ONIX *can* read
KEYLESS_SOCIAL = ("Hacker News", "Mastodon", "Bluesky", "Lemmy")


def login_walled_platform(text: str) -> str | None:
    """Return the login-walled platform a URL/handle points at, else None."""
    t = (text or "").strip().lower()
    if not t:
        return None
    for name, markers in _LOGIN_WALLED.items():
        if any(m in t for m in markers):
            return name
    return None


def login_wall_message(platform: str) -> tuple[str, str]:
    """(English, Arabic) explanation for a login-walled platform — honest, no fake
    data, and a concrete next step the analyst can actually use keyless."""
    en = (f"{platform} is login-walled: it shows nothing to anonymous (keyless) "
          f"clients, so ONIX cannot read its posts/engagement without an account. "
          f"This is a real limit, not a bug — ONIX never fabricates data. For a "
          f"live closeness/interaction analysis, use a public keyless handle on "
          f"{', '.join(KEYLESS_SOCIAL)} instead.")
    ar = (f"منصة {platform} مقفولة خلف تسجيل دخول: مبتظهرش أي حاجة للزوار بدون "
          f"حساب، فـ ONIX ميقدرش يقرا منشوراتها/تفاعلها بدون مفتاح أو حساب. ده "
          f"حد حقيقي مش عطل — الأداة مبتخترعش بيانات. للتحليل الحي استخدم حساب "
          f"عام keyless على {('، '.join(KEYLESS_SOCIAL))}.")
    return en, ar
