"""
ONIX — Per-model input contract ("what does this model need to run?")
=====================================================================

Session-10 answer to "افتح الموديل واملاه ويشتغل": every analyzer declares a
machine-readable **InputSpec** — what kind of input it takes, a bilingual
placeholder, a working offline example, and whether running it can touch the
network. The Models page builds each model's run-form from this spec (file
picker for images, two fields for face-match, JSON area for investigation
results, …), and the model audit (``python -m core.cli models --audit``) runs
every model against its own example to prove it actually works.

A test enforces that every registered analyzer has a spec (like model_kinds).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# ── input kinds → how the UI renders the run-form ─────────────────────────
INPUT_KINDS: dict[str, dict[str, str]] = {
    "line":       {"en": "Single value", "ar": "قيمة واحدة", "widget": "line"},
    "text":       {"en": "Free text", "ar": "نص حر", "widget": "textarea"},
    "lines":      {"en": "Multiple texts (one per line)", "ar": "عدة نصوص (سطر لكل نص)", "widget": "textarea"},
    "two_texts":  {"en": "Two texts to compare (A vs B)", "ar": "نصّان للمقارنة", "widget": "two_textareas"},
    "image":      {"en": "Image file", "ar": "ملف صورة", "widget": "file_image"},
    "two_images": {"en": "Two image files to compare", "ar": "صورتان للمقارنة", "widget": "two_files_image"},
    "audio":      {"en": "Audio file", "ar": "ملف صوت", "widget": "file_audio"},
    "results":    {"en": "Investigation results (JSON)", "ar": "نتائج بحث (JSON)", "widget": "results_json"},
    "bundle":     {"en": "Username (live) or interaction bundle (JSON)",
                   "ar": "اسم مستخدم (مباشر) أو حزمة تفاعلات (JSON)", "widget": "bundle"},
    "qa":         {"en": "Question + findings (JSON)", "ar": "سؤال + نتائج (JSON)", "widget": "qa"},
    "search":     {"en": "Query + corpus to search in", "ar": "استعلام + نصوص للبحث فيها", "widget": "search"},
}


@dataclass(frozen=True)
class InputSpec:
    kind: str                      # one of INPUT_KINDS
    placeholder: str               # EN hint shown in the input
    placeholder_ar: str = ""       # AR hint
    example: Any = None            # offline-safe payload that produces real output
    network: bool = False          # True if running the *example* hits the network
    note: str = ""                 # requirement to actually work (EN)
    note_ar: str = ""              # requirement (AR)


# ── shared sample payloads (offline, realistic ONIX shapes) ───────────────
# A small but rich investigation outcome: social + domain + ip + crypto rows,
# coordinates, dates, emails — enough for every results-family model to emit
# real output with zero network.
SAMPLE_RESULTS: dict = {
    "target": "kadel",
    "results": [
        {"source": "GitHub", "status": "found", "category": "social",
         "title": "GitHub profile: kadel",
         "description": "Cairo, Egypt — kareem.adel@example.com — repos: osint-kit",
         "url": "https://github.com/kadel",
         "raw_data": {"username": "kadel", "email": "kareem.adel@example.com",
                      "location": "Cairo, Egypt", "created_at": "2019-03-02T10:00:00Z"}},
        {"source": "Mastodon", "status": "found", "category": "social",
         "title": "Mastodon account @kadel@mastodon.social",
         "description": "Bio: developer in Cairo — site https://kadel.dev",
         "url": "https://mastodon.social/@kadel",
         "raw_data": {"username": "kadel", "followers": 120,
                      "created_at": "2021-06-15T08:30:00Z"}},
        {"source": "Certificate Transparency", "status": "found", "category": "domain",
         "title": "Domain kadel.dev",
         "description": "Certificate issued 2023-01-12 for kadel.dev, mail.kadel.dev",
         "url": "https://crt.sh/?q=kadel.dev",
         "raw_data": {"domain": "kadel.dev", "date": "2023-01-12",
                      "nameservers": ["ns1.example-dns.com", "ns2.example-dns.com"]}},
        {"source": "ip-api", "status": "found", "category": "infrastructure",
         "title": "IP 102.40.20.10 — Cairo, Egypt",
         "description": "ASN AS8452 TE-AS — coordinates 30.0444, 31.2357",
         "url": "",
         "raw_data": {"ip": "102.40.20.10", "lat": 30.0444, "lon": 31.2357,
                      "asn": "AS8452", "org": "TE Data",
                      "timestamp": "2024-05-01T22:14:00Z"}},
        {"source": "blockchain.info", "status": "found", "category": "crypto",
         "title": "BTC address 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
         "description": "Balance 0.002 BTC — 17 transactions — last activity 2024-04-20",
         "url": "",
         "raw_data": {"address": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
                      "chain": "bitcoin", "txs": 17,
                      "date": "2024-04-20T21:05:00Z"}},
        {"source": "Hacker News", "status": "found", "category": "social",
         "title": "HN account kadel — 412 karma",
         "description": "Comments about open-source tooling, active evenings",
         "url": "https://news.ycombinator.com/user?id=kadel",
         "raw_data": {"username": "kadel", "created_at": "2020-09-09T19:45:00Z",
                      "last_seen": "2024-05-02T20:30:00Z"}},
    ],
}

# A real-shaped interaction bundle (posts/comments/reply edges) — what the
# closeness family analyses. sara_m is reciprocal (strong tie), omar99 one-way.
SAMPLE_BUNDLE: dict = {
    "target": "kadel",
    "sources": ["hackernews"],
    "posts": [
        {"platform": "hackernews", "title": "Show HN: free OSINT toolkit",
         "text": "I built a free desktop OSINT tool with @sara_m — thanks "
                 "@omar99 for testing", "date": "2024-04-02T12:00:00Z",
         "likes": 14, "comments": 5},
        {"platform": "hackernews", "title": "Update v2",
         "text": "Big update shipped, shoutout @sara_m and @omar99 again",
         "date": "2024-04-10T18:00:00Z", "likes": 9, "comments": 2},
    ],
    "comments": [
        {"platform": "hackernews", "author": "sara_m", "text": "Great work, congrats!",
         "date": "2024-04-02T13:00:00Z"},
        {"platform": "hackernews", "author": "omar99", "text": "Nice tool",
         "date": "2024-04-02T14:00:00Z"},
        {"platform": "hackernews", "author": "sara_m", "text": "Will you open-source it?",
         "date": "2024-04-03T09:00:00Z"},
    ],
    "interactions": [
        {"peer": "sara_m", "platform": "hackernews", "kind": "reply", "direction": "in",
         "when": "2024-04-02T13:00:00Z"},
        {"peer": "sara_m", "platform": "hackernews", "kind": "reply", "direction": "out",
         "when": "2024-04-02T13:30:00Z"},
        {"peer": "sara_m", "platform": "hackernews", "kind": "reply", "direction": "in",
         "when": "2024-04-03T09:00:00Z"},
        {"peer": "sara_m", "platform": "hackernews", "kind": "reply", "direction": "out",
         "when": "2024-04-03T10:00:00Z"},
        {"peer": "sara_m", "platform": "hackernews", "kind": "mention", "direction": "out",
         "when": "2024-04-04T11:00:00Z"},
        {"peer": "sara_m", "platform": "hackernews", "kind": "mention", "direction": "in",
         "when": "2024-04-04T12:00:00Z"},
        {"peer": "omar99", "platform": "hackernews", "kind": "reply", "direction": "in",
         "when": "2024-04-02T14:00:00Z"},
        {"peer": "omar99", "platform": "hackernews", "kind": "co_comment", "direction": "out",
         "when": "2024-04-02T15:00:00Z"},
    ],
}

# A rich relationship bundle (comments / likes / co-photos / mutual friends /
# reciprocal edges) — what the MK-2 relationship-tree models score. Sara is a
# clear close tie (co-photos + reciprocal + months of comments), Omar a friend,
# Ahmed a peripheral liker. Pure/offline — produces real signal with no network.
SAMPLE_RELATIONSHIP_BUNDLE: dict = {
    "target": "Kareem Adel",
    "comments": [
        {"author": "Sara Mohamed", "text": "Congrats habibi!", "date": "2024-01-05T20:00:00Z"},
        {"author": "Sara Mohamed", "text": "Always proud of you", "date": "2024-02-18T19:00:00Z"},
        {"author": "Sara Mohamed", "text": "See you this weekend", "date": "2024-03-12T21:00:00Z"},
        {"author": "Sara Mohamed", "text": "Best trip ever", "date": "2024-05-01T18:00:00Z"},
        {"author": "Omar Adel", "text": "Nice one bro", "date": "2024-02-02T13:00:00Z"},
        {"author": "Omar Adel", "text": "Let's meet", "date": "2024-04-09T17:00:00Z"},
        {"author": "Ahmed Ali", "text": "Cool", "date": "2024-03-03T10:00:00Z"},
    ],
    "likes": [
        {"name": "Sara Mohamed"}, {"name": "Sara Mohamed"}, {"name": "Sara Mohamed"},
        {"name": "Omar Adel"}, {"name": "Omar Adel"},
        {"name": "Ahmed Ali"}, {"name": "Mona Hassan"},
    ],
    "photos": [
        {"people": ["Sara Mohamed"]},
        {"people": ["Sara Mohamed", "Omar Adel"]},
        {"people": ["Sara Mohamed"]},
    ],
    "mutual_friends": {"Sara Mohamed": 47, "Omar Adel": 12, "Ahmed Ali": 3},
    "interactions": [
        {"peer": "Sara Mohamed", "kind": "reply", "direction": "in", "when": "2024-01-05T20:00:00Z"},
        {"peer": "Sara Mohamed", "kind": "reply", "direction": "out", "when": "2024-01-05T20:30:00Z"},
        {"peer": "Sara Mohamed", "kind": "reply", "direction": "in", "when": "2024-03-12T21:00:00Z"},
        {"peer": "Sara Mohamed", "kind": "reply", "direction": "out", "when": "2024-03-12T21:20:00Z"},
        {"peer": "Omar Adel", "kind": "reply", "direction": "in", "when": "2024-02-02T13:00:00Z"},
        {"peer": "Omar Adel", "kind": "reply", "direction": "out", "when": "2024-04-09T17:30:00Z"},
        {"peer": "Ahmed Ali", "kind": "reply", "direction": "in", "when": "2024-03-03T10:00:00Z"},
    ],
}

# Minimal public-HTML fixtures so the social collectors run offline in audits.
_FB_REACT_HTML = (
    '<div><a href="/profile.php?id=100001">Sara Mohamed</a></div>'
    '<div><a href="/omar.adel">Omar Adel</a> 12 mutual friends</div>'
    '<div><a href="/ahmed.ali">Ahmed Ali</a></div>'
)
_FB_COMMENT_HTML = (
    '<div data-sigil="comment"><h3><a href="/sara.m">Sara Mohamed</a></h3>'
    '<p>Mabrouk ya batal! congrats</p></div>'
    '<div data-sigil="comment"><h3><a href="/omar.adel">Omar Adel</a></h3>'
    '<p>Nice work bro</p></div>'
)
_IG_POSTS = [
    {"caption": "Trip to #Cairo with @sara_m", "likes": 320, "comments": 14,
     "timestamp": "2024-05-01T18:00:00Z", "location": "Cairo"},
    {"caption": "New car day #Mercedes", "likes": 410, "comments": 22,
     "timestamp": "2024-04-02T12:00:00Z", "location": "Cairo"},
]
_TT_VIDEOS = [
    {"id": "1", "title": "morning routine #fyp", "view_count": 1200, "uploader": "kadel"},
    {"id": "2", "title": "gym day #fitness", "view_count": 900, "uploader": "kadel"},
]
_X_POSTS = [
    {"text": "Shipping a new #OSINT tool with @sara_m", "like_count": 30,
     "retweet_count": 5, "reply_count": 2, "timestamp": "2024-04-10T10:00:00Z"},
]

_BUNDLE_NOTE = ("Give a real username (HN/Mastodon/Bluesky/Lemmy) to collect live, "
                "or paste a collected interaction bundle JSON.")
_BUNDLE_NOTE_AR = ("اكتب اسم مستخدم حقيقي (HN/Mastodon/Bluesky/Lemmy) وهيجمع التفاعلات "
                   "بنفسه مباشرة، أو الصق حزمة تفاعلات JSON جاهزة.")
_RESULTS_NOTE = "Feed it investigation results JSON — or run it from a finished search."
_RESULTS_NOTE_AR = "اديه نتائج بحث JSON — أو شغّله على نتيجة بحث جاهزة من التطبيق."


def _results_spec(ph: str, ph_ar: str) -> InputSpec:
    return InputSpec("results", ph, ph_ar, SAMPLE_RESULTS, False,
                     _RESULTS_NOTE, _RESULTS_NOTE_AR)


def _bundle_spec(ph: str, ph_ar: str) -> InputSpec:
    return InputSpec("bundle", ph, ph_ar, SAMPLE_BUNDLE, False,
                     _BUNDLE_NOTE, _BUNDLE_NOTE_AR)


_JWT_EXAMPLE = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
                "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkthcmVlbSBBZGVsIiwiaWF0IjoxNTE2MjM5MDIyfQ."
                "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c")

# ── the contract: every analyzer id → its InputSpec ────────────────────────
SPECS: dict[str, InputSpec] = {
    # ── text family ───────────────────────────────────────────────────────
    "arabic_dialect": InputSpec("text", "Arabic text to classify by dialect…",
                                "نص عربي لتحديد لهجته…",
                                "ايه الاخبار يا صاحبي؟ عامل ايه النهاردة"),
    "contact_miner": InputSpec("text", "Any text — extracts emails/phones/handles…",
                               "أي نص — يستخرج الإيميلات والتليفونات…",
                               "Reach me at kareem.adel@example.com or +201001234567, @kadel on socials"),
    "emoji_tone": InputSpec("text", "Text containing emojis…", "نص فيه إيموجي…",
                            "Best day ever 😍🔥🎉 can't wait!!"),
    "hashtag_mention": InputSpec("text", "Post text with #hashtags / @mentions…",
                                 "بوست فيه هاشتاجات ومنشنات…",
                                 "Launching #OSINT tool with @sara_m — follow #infosec"),
    "language_detect": InputSpec("text", "Any text — detects its language…",
                                 "أي نص — يكتشف لغته…",
                                 "هذه التجربة رائعة بالفعل وأنصح الجميع بها"),
    "topic_keywords": InputSpec("text", "Long text — extracts the key topics…",
                                "نص طويل — يستخرج المواضيع الأساسية…",
                                "Open-source intelligence relies on public data sources, "
                                "social networks, DNS records and breach indices to build "
                                "a target profile from public traces."),

    # ── osint family ──────────────────────────────────────────────────────
    "crypto_addresses": InputSpec("text", "Text containing crypto addresses…",
                                  "نص فيه عناوين عملات رقمية…",
                                  "Send BTC to 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa or "
                                  "ETH 0x52908400098527886E0F7030069857D2E4169EE7"),
    "image_phash": InputSpec("image", "Path to an image — computes its perceptual hash",
                             "مسار صورة — يحسب بصمتها الإدراكية", "test",
                             note="Pick an image file; identical/edited copies share the hash.",
                             note_ar="اختر ملف صورة؛ النسخ المعدّلة بتطلع نفس البصمة."),
    "sentiment": InputSpec("text", "English text — positive / negative / neutral…",
                           "نص إنجليزي — إيجابي/سلبي/محايد…",
                           "I love this tool, it works great and saved me hours!"),
    "spacy_ner": InputSpec("text", "Text — extracts persons, orgs, locations…",
                           "نص — يستخرج الأشخاص والمنظمات والأماكن…",
                           "Kareem Adel works at Cairo University in Egypt since 2019.",
                           note="Needs the free spaCy model (python -m spacy download en_core_web_sm).",
                           note_ar="محتاج موديل spaCy المجاني (تحميل لمرة واحدة)."),
    "stylometry": InputSpec("text", "A writing sample — fingerprints the style…",
                            "عينة كتابة — يستخرج بصمة الأسلوب…",
                            "Honestly, I think the approach is wrong; we should've tested "
                            "first. But hey — that's just my take, you know?"),
    "writing_fingerprint": InputSpec(
        "lines",
        "Several posts/texts by ONE author — one per line (Arabic or English)",
        "كذا بوست/نص لنفس الشخص — كل واحد في سطر (عربي أو إنجليزي)",
        ["انا رايح المدرسه بكره ان شاء الله",
         "احمد قالي انه جاي علي طول وكمان جدااا متشكر",
         "الفكره دي حلوه اوي بس محتاجه وقت"],
        False,
        "Pure local stylometry — the more text, the sharper the fingerprint.",
        "تحليل أسلوبي محلي — كل ما زاد النص، زادت دقة البصمة."),
    "authorship_closest": InputSpec(
        "results",  # reuses the JSON text area in the model runner
        "JSON: {\"target\": [texts…], \"candidates\": {\"A\": [texts…], \"B\": […]}}",
        "JSON: {\"target\": [نصوص…], \"candidates\": {\"شخص1\": [...], \"شخص2\": [...]}}",
        {"target": ["انا عايز اروح النادي بكره ان شاء الله",
                    "الموضوع ده حلو اوي بس محتاج وقت وكمان جدااا"],
         "candidates": {
             "Person A": ["انا رايح المدرسه بكره ان شاء الله",
                          "احمد قالي انه جاي علي طول وكمان جدااا"],
             "Person B": ["أعتقد أن الموضوع يحتاج إلى دراسة متأنية قبل القرار",
                          "إن العمل الجاد هو السبيل الوحيد إلى النجاح"]}},
        False,
        "Uses MiniLM embeddings when downloaded (real AI) + stylometry; "
        "degrades to stylometry alone offline.",
        "بيستخدم MiniLM لو متحمّل (AI حقيقي) + الأسلوب؛ ويشتغل بالأسلوب بس بدونه."),
    "url_reputation": InputSpec("line", "URL to score, e.g. http://login-verify.example.tk/update",
                                "رابط لتقييم سمعته…",
                                "http://secure-login-update.example.tk/verify?acc=1"),
    "username_profile": InputSpec("line", "Username/handle, e.g. k.adel_99",
                                  "اسم مستخدم…", "k.adel_99"),

    # ── social (collected-posts behaviour) ────────────────────────────────
    "posting_cadence": _bundle_spec("Username or posts bundle — when do they post?",
                                    "اسم مستخدم أو حزمة بوستات — بينشر إمتى؟"),
    "engagement": _bundle_spec("Username or posts bundle — engagement stats",
                               "اسم مستخدم أو حزمة بوستات — إحصاءات التفاعل"),
    "comment_sentiment": _bundle_spec("Username or comments bundle — comment mood",
                                      "اسم مستخدم أو حزمة تعليقات — مزاج التعليقات"),
    "relationship_cooccurrence": _bundle_spec("Username or bundle — who appears together",
                                              "اسم مستخدم أو حزمة — مين بيظهر مع مين"),

    # ── media ─────────────────────────────────────────────────────────────
    "face_count": InputSpec("image", "Path to a photo — counts the faces in it",
                            "مسار صورة — يعدّ الوجوه فيها", "test",
                            note="Needs opencv (free).", note_ar="محتاج opencv (مجاني)."),
    "image_exif": InputSpec("image", "Path to a photo — extracts EXIF (GPS, camera…)",
                            "مسار صورة — يستخرج بيانات EXIF (موقع/كاميرا…)", "test"),

    # ── heavy (real AI, local) ────────────────────────────────────────────
    "clip_image_tags": InputSpec("image", "Path to an image — CLIP zero-shot tags",
                                 "مسار صورة — وسوم CLIP", "test",
                                 note="One-time free CLIP model download required.",
                                 note_ar="تحميل موديل CLIP مرة واحدة (مجاني)."),
    "landmark_recognizer": InputSpec(
        "image", "Path to a photo — recognises the landmark/scene + its location",
        "مسار صورة — يميّز المعلم/المكان وإحداثياته", "test",
        note="One-time free CLIP model download required; strong on Egyptian/Arab landmarks.",
        note_ar="تحميل CLIP مرة واحدة (مجاني)؛ قوي على المعالم المصرية والعربية."),
    "whisper_transcribe": InputSpec("audio", "Path to an audio file — speech-to-text",
                                    "مسار ملف صوتي — تفريغ الكلام", "test",
                                    note="One-time free Whisper model download required.",
                                    note_ar="تحميل موديل Whisper مرة واحدة (مجاني)."),
    "camel_arabic_nlp": InputSpec("text", "Arabic text — CAMeL NLP analysis",
                                  "نص عربي — تحليل CAMeL",
                                  "القاهرة عاصمة مصر وأكبر مدنها",
                                  note="One-time free CAMeL model download required.",
                                  note_ar="تحميل موديل CAMeL مرة واحدة (مجاني)."),

    # ── enrichment ────────────────────────────────────────────────────────
    "email_validity": InputSpec("line", "Email address, e.g. user@example.com",
                                "بريد إلكتروني…", "kareem.adel@gmail.com", network=True,
                                note="Does a live MX lookup for the domain.",
                                note_ar="بيعمل استعلام MX مباشر للدومين."),
    "phone_intel": InputSpec("line", "Phone in international format, e.g. +201001234567",
                             "رقم تليفون بصيغة دولية…", "+201001234567"),
    "summarize": _results_spec("Investigation results to summarize",
                               "نتائج بحث لتلخيصها"),

    # ── intel ─────────────────────────────────────────────────────────────
    "correlation_linker": _results_spec("Results — links shared identifiers across sources",
                                        "نتائج — يربط المعرّفات المشتركة بين المصادر"),
    "geo_cluster": InputSpec("results", "Points JSON: {\"points\": [{\"lat\":..,\"lon\":..}, …]}",
                             "نقاط JSON بإحداثيات lat/lon…",
                             {"points": [
                                 {"lat": 30.0444, "lon": 31.2357},
                                 {"lat": 30.0470, "lon": 31.2400},
                                 {"lat": 30.0500, "lon": 31.2330},
                                 {"lat": 51.5074, "lon": -0.1278}],
                              "radius_km": 2.0},
                             note="Give a list of lat/lon points; clusters them into hotspots.",
                             note_ar="اديه نقاط إحداثيات؛ يجمعها في بؤر."),
    "timeline_pattern": InputSpec("results", "Timestamps JSON: {\"timestamps\": [\"2024-04-01T10:00Z\", …]}",
                                  "قائمة توقيتات JSON…",
                                  {"timestamps": [
                                      "2024-04-01T10:00:00Z", "2024-04-01T11:30:00Z",
                                      "2024-04-01T12:00:00Z", "2024-04-05T09:00:00Z",
                                      "2024-05-01T22:00:00Z"]},
                                  note="A list of timestamps or dated events; finds bursts and dormancy.",
                                  note_ar="قائمة توقيتات أو أحداث مؤرّخة؛ يلاقي فترات النشاط والخمول."),

    # ── tracker ───────────────────────────────────────────────────────────
    "cidr_expand": InputSpec("line", "CIDR range, e.g. 192.168.1.0/29",
                             "نطاق CIDR…", "192.168.1.0/29"),
    "tracking_ids": InputSpec("text", "Page source / text — finds GA, Adsense, FB pixel IDs…",
                              "كود صفحة/نص — يلاقي معرّفات التتبع…",
                              "<script>ga('create','UA-1234567-1');</script> G-AB12CD34EF "
                              "fbq('init','123456789012345');"),

    # ── forensic ──────────────────────────────────────────────────────────
    "base64_decode": InputSpec("text", "Base64 (or nested) encoded text…",
                               "نص مشفّر Base64…", "SGVsbG8gT05JWCAtIGZyZWUgT1NJTlQ="),
    "coordinates": InputSpec("text", "Text containing coordinates…",
                             "نص فيه إحداثيات…", "Meet at 30.0444, 31.2357 near the museum"),
    "credit_cards": InputSpec("text", "Text — detects (test) card numbers…",
                              "نص — يكتشف أرقام بطاقات…", "Card: 4111 1111 1111 1111 exp 12/26"),
    "egypt_national_id": InputSpec("line", "Egyptian national ID (14 digits)…",
                                   "رقم قومي مصري (14 رقم)…", "29001011234567"),
    "handle_expand": InputSpec("line", "Username — generates likely variants",
                               "اسم مستخدم — يولّد صيَغه المحتملة", "k.adel"),
    "hash_type": InputSpec("line", "A hash — identifies its type…",
                           "هاش — يحدد نوعه…", "5f4dcc3b5aa765d61d8327deb882cf99"),
    "homograph_domain": InputSpec("line", "Suspicious domain, e.g. xn--pple-43d.com",
                                  "دومين مشبوه…", "xn--pple-43d.com"),
    "iban": InputSpec("text", "Text containing an IBAN…", "نص فيه IBAN…",
                      "Transfer to DE89 3704 0044 0532 0130 00 please"),
    "jwt_decode": InputSpec("line", "A JWT token — decodes header/claims…",
                            "توكن JWT — يفك محتواه…", _JWT_EXAMPLE),
    "readability": InputSpec("text", "Text — readability/complexity metrics",
                             "نص — مقاييس سهولة القراءة",
                             "The quick brown fox jumps over the lazy dog. "
                             "Short sentences read easily. Longer, nested, subordinate "
                             "clauses complicate comprehension significantly."),
    "secret_finder": InputSpec("text", "Code/config text — finds leaked keys/secrets…",
                               "كود/إعدادات — يلاقي مفاتيح مسرّبة…",
                               'aws_access_key_id = "AKIAIOSFODNN7EXAMPLE"\n'
                               'github_token = "ghp_0123456789abcdef0123456789abcdef0123"'),
    "typosquat": InputSpec("line", "A domain — generates typosquat look-alikes",
                           "دومين — يولّد أشباهه المضلِّلة", "google.com"),

    # ── decode ────────────────────────────────────────────────────────────
    "date_extract": InputSpec("text", "Text containing dates…", "نص فيه تواريخ…",
                              "Meeting on 2024-05-01, follow-up May 7, 2024 at 3pm"),
    "ip_classify": InputSpec("line", "IP address, e.g. 8.8.8.8", "عنوان IP…", "8.8.8.8"),
    "multi_decode": InputSpec("text", "Encoded text (base64/hex/url…) — auto-decodes",
                              "نص مشفّر — يفك تلقائياً", "48656c6c6f204f4e4958"),
    "user_agent": InputSpec("line", "A User-Agent string — browser/OS/device",
                            "سطر User-Agent…",
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),

    # ── egypt ─────────────────────────────────────────────────────────────
    "egypt_phone": InputSpec("line", "Egyptian phone, e.g. +201001234567",
                             "رقم مصري…", "+201001234567"),

    # ── credentials (local datasets) ──────────────────────────────────────
    "common_password": InputSpec("line", "A password — checks the common-passwords list",
                                 "كلمة سر — يفحصها ضد القوائم الشائعة", "password123",
                                 note="Checked locally against bundled SecLists data; never sent anywhere.",
                                 note_ar="الفحص محلي بالكامل — مفيش حاجة بتتبعت لأي سيرفر."),
    "default_creds": InputSpec("line", "Vendor/device name, e.g. cisco",
                               "اسم جهاز/شركة…", "cisco"),

    # ── breach intel (local dataset) ──────────────────────────────────────
    "breach_metadata": InputSpec("line", "Breach name / domain / year, e.g. adobe",
                                 "اسم تسريب / دومين / سنة…", "adobe"),

    # ── geo family (pure, over results) ───────────────────────────────────
    "timezone_inference": _results_spec("Results with timestamps — infers home timezone",
                                        "نتائج فيها توقيتات — يستنتج المنطقة الزمنية"),
    "location_mentions": _results_spec("Results — extracts mentioned places",
                                       "نتائج — يستخرج الأماكن المذكورة"),
    "country_affiliation": _results_spec("Results — which countries the target ties to",
                                         "نتائج — البلاد المرتبط بها الهدف"),
    "geo_clusters": _results_spec("Results with coords — clusters into areas",
                                  "نتائج بإحداثيات — يجمعها مناطق"),
    "geo_coordinates": _results_spec("Results — extracts raw coordinates",
                                     "نتائج — يستخرج الإحداثيات"),
    "travel_timeline": _results_spec("Results — chronological location timeline",
                                     "نتائج — خط زمني للأماكن"),
    "temporal_footprint": _results_spec("Results — when is the target active",
                                        "نتائج — إمتى الهدف نشيط"),
    "geo_summary": _results_spec("Results — combined geo intelligence summary",
                                 "نتائج — ملخص جغرافي شامل"),

    # ── infra family (pure, over results) ─────────────────────────────────
    "asn_profile": _results_spec("Results from an IP/domain search — ASN profile",
                                 "نتائج بحث IP/دومين — ملف ASN"),
    "hosting_provider": _results_spec("Results — who hosts the infrastructure",
                                      "نتائج — مين مستضيف البنية"),
    "open_services": _results_spec("Results — exposed ports/services",
                                   "نتائج — الخدمات المفتوحة"),
    "cdn_detection": _results_spec("Results — CDN / WAF in front?",
                                   "نتائج — في CDN/WAF؟"),
    "mail_infrastructure": _results_spec("Results — MX / mail security posture",
                                         "نتائج — بنية الإيميل وأمانه"),
    "nameserver_analysis": _results_spec("Results — nameserver / DNS provider analysis",
                                         "نتائج — تحليل خوادم الأسماء"),
    "infra_summary": _results_spec("Results — combined infrastructure summary",
                                   "نتائج — ملخص البنية التحتية"),

    # ── crypto family ─────────────────────────────────────────────────────
    "crypto_inventory": InputSpec("text", "Text/results containing crypto addresses…",
                                  "نص/نتائج فيها عناوين عملات…",
                                  "BTC 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa and "
                                  "ETH 0x52908400098527886E0F7030069857D2E4169EE7"),
    "crypto_chain_presence": _results_spec("Results — which chains the target is on",
                                           "نتائج — الهدف على أي شبكات"),
    "crypto_flow_summary": _results_spec("Results — money-flow summary (in/out)",
                                         "نتائج — ملخص حركة الأموال"),
    "crypto_activity": _results_spec("Results — crypto activity level/recency",
                                     "نتائج — مستوى النشاط الكريبتو"),
    "crypto_summary": _results_spec("Results — combined crypto intelligence",
                                    "نتائج — ملخص كريبتو شامل"),

    # ── authenticity / sockpuppet ─────────────────────────────────────────
    "bot_likelihood": _bundle_spec("Username or bundle — is this account a bot?",
                                   "اسم مستخدم أو حزمة — الحساب بوت؟"),
    "coordinated_behavior": _bundle_spec("Username or bundle — coordinated campaign signs",
                                         "اسم مستخدم أو حزمة — علامات تنسيق"),
    "authenticity_summary": _bundle_spec("Username or bundle — authenticity verdict",
                                         "اسم مستخدم أو حزمة — حكم الموثوقية"),

    # ── interaction & closeness family ────────────────────────────────────
    "relationship_closeness": _bundle_spec("Username or bundle — closeness per peer",
                                           "اسم مستخدم أو حزمة — قرب كل شخص منه"),
    "comment_analysis": _bundle_spec("Username or bundle — comment breakdown",
                                     "اسم مستخدم أو حزمة — تحليل التعليقات"),
    "inner_circle": _bundle_spec("Username or bundle — strong mutual ties",
                                 "اسم مستخدم أو حزمة — الدايرة المقرّبة"),
    "interaction_reciprocity": _bundle_spec("Username or bundle — mutual vs one-way",
                                            "اسم مستخدم أو حزمة — تبادل التفاعل"),
    "frequent_contacts": _bundle_spec("Username or bundle — most-contacted peers",
                                      "اسم مستخدم أو حزمة — أكتر ناس بيكلمهم"),
    "reply_network": _bundle_spec("Username or bundle — who replies to whom",
                                  "اسم مستخدم أو حزمة — شبكة الردود"),
    "mention_network": _bundle_spec("Username or bundle — mention graph",
                                    "اسم مستخدم أو حزمة — شبكة المنشنات"),
    "co_participation": _bundle_spec("Username or bundle — shared threads",
                                     "اسم مستخدم أو حزمة — المشاركة في نفس النقاشات"),
    "thread_participation": _bundle_spec("Username or bundle — per-thread role",
                                         "اسم مستخدم أو حزمة — دوره في كل نقاش"),
    "interaction_cadence": _bundle_spec("Username or bundle — interaction rhythm",
                                        "اسم مستخدم أو حزمة — إيقاع التفاعل"),
    "engagement_affinity": _bundle_spec("Username or bundle — who engages them most",
                                        "اسم مستخدم أو حزمة — مين بيتفاعل معاه أكتر"),
    "interaction_summary": _bundle_spec("Username or bundle — full interaction summary",
                                        "اسم مستخدم أو حزمة — ملخص التفاعلات"),

    # ── profile / risk family (over results) ──────────────────────────────
    "persona_dossier": _results_spec("Results — one-page persona dossier",
                                     "نتائج — ملف تعريف مُجمّع"),
    "name_variants": InputSpec("line", "A person name — generates variants/translit",
                               "اسم شخص — يولّد صيَغه", "Kareem Adel"),
    "email_permutations": InputSpec("line", "Name or name+domain — likely email forms",
                                    "اسم (ودومين اختياري) — احتمالات الإيميل",
                                    "Kareem Adel example.com"),
    "username_permutations": InputSpec("line", "Username — likely variants on other sites",
                                       "اسم مستخدم — احتمالات صيَغه", "k.adel"),
    "data_completeness": _results_spec("Results — what's known vs missing",
                                       "نتائج — المعروف والناقص"),
    "pii_exposure": _results_spec("Results — exposed personal data audit",
                                  "نتائج — البيانات الشخصية المكشوفة"),
    "target_risk_score": _results_spec("Results — overall target risk score",
                                       "نتائج — درجة الخطورة الكلية"),
    "anomaly_detector": _results_spec("Results — odd/contradictory findings",
                                      "نتائج — التناقضات والشذوذ"),
    "identifier_inventory": _results_spec("Results — every identifier found",
                                          "نتائج — كل المعرّفات المكتشفة"),
    "investigation_checklist": _results_spec("Results — suggested next steps",
                                             "نتائج — الخطوات الجاية"),
    "footprint_breadth": _results_spec("Results — how wide is the footprint",
                                       "نتائج — اتساع البصمة الرقمية"),
    "activity_summary": _results_spec("Results — activity overview",
                                      "نتائج — ملخص النشاط"),
    "confidence_summary": _results_spec("Results — confidence breakdown",
                                        "نتائج — توزيع الثقة"),
    "location_profile": _results_spec("Results — consolidated location profile",
                                      "نتائج — ملف الأماكن"),
    "org_affiliations": _results_spec("Results — organisations the target ties to",
                                      "نتائج — الجهات المرتبط بها"),
    "source_diversity": _results_spec("Results — how many independent source types",
                                      "نتائج — تنوع المصادر"),

    # ── relationship / link-analysis family (over results) ────────────────
    "relationship_map": _results_spec("Results — full relationship map",
                                      "نتائج — خريطة العلاقات"),
    "connection_strength": _results_spec("Results — strength of each connection",
                                         "نتائج — قوة كل علاقة"),
    "identity_confidence": _results_spec("Results — is it all the same person?",
                                         "نتائج — هل كله نفس الشخص؟"),
    "alias_correlation": _results_spec("Results — alias/handle correlation",
                                       "نتائج — ربط الأسماء المستعارة"),
    "cross_platform_identity": _results_spec("Results — same identity across platforms",
                                             "نتائج — نفس الهوية عبر المنصات"),
    "shared_attributes": _results_spec("Results — attributes shared between entities",
                                       "نتائج — الصفات المشتركة"),
    "domain_affiliation": _results_spec("Results — domains tied to the target",
                                        "نتائج — الدومينات المرتبطة"),
    "social_circle": _results_spec("Results — the people around the target",
                                   "نتائج — الدايرة الاجتماعية"),
    "comm_channels": _results_spec("Results — communication channels found",
                                   "نتائج — قنوات التواصل"),
    "co_occurrence": _results_spec("Results — entities appearing together",
                                   "نتائج — الكيانات المتلازمة"),
    "entity_clusters": _results_spec("Results — clusters of related entities",
                                     "نتائج — عناقيد الكيانات"),
    "influence_rank": _results_spec("Results — most-connected entities",
                                    "نتائج — الكيانات الأكثر تأثيراً"),
    "pivot_recommender": _results_spec("Results — best next pivots",
                                       "نتائج — أفضل نقاط انطلاق جاية"),
    "risk_relationships": _results_spec("Results — risky connections",
                                        "نتائج — العلاقات الخطرة"),
    "timeline_correlation": _results_spec("Results — events correlated in time",
                                          "نتائج — الأحداث المرتبطة زمنياً"),
    "network_summary": _results_spec("Results — network analysis summary",
                                     "نتائج — ملخص تحليل الشبكة"),

    # ── semantic AI (real embeddings) ─────────────────────────────────────
    "semantic_dedup": InputSpec("lines", "Several texts (one per line) — finds near-duplicates",
                                "عدة نصوص (سطر لكل نص) — يلاقي شبه المكرر",
                                ["The product launches next week in Cairo",
                                 "Next week the product is launching in Cairo",
                                 "Totally unrelated sentence about football"],
                                note="One-time free embedding model download required.",
                                note_ar="تحميل موديل التضمين مرة واحدة (مجاني)."),
    "authorship_match": InputSpec("two_texts", "Two writing samples — same author?",
                                  "عينتا كتابة — نفس الكاتب؟",
                                  {"a": "Honestly I reckon the approach is wrong, we should test first.",
                                   "b": "Honestly, I reckon we got the approach wrong — test first."},
                                  note="One-time free embedding model download required.",
                                  note_ar="تحميل موديل التضمين مرة واحدة (مجاني)."),
    "semantic_search": InputSpec("search", "Query + texts to search semantically",
                                 "استعلام + نصوص للبحث الدلالي",
                                 {"query": "where does the target live?",
                                  "corpus": ["Profile bio says based in Cairo, Egypt",
                                             "Posts about football transfers",
                                             "Commit activity peaks at 9pm UTC+2"]},
                                 note="One-time free embedding model download required.",
                                 note_ar="تحميل موديل التضمين مرة واحدة (مجاني)."),
    "semantic_entity_resolution": InputSpec("results", "Entities/profiles JSON — merges same-person records",
                                            "كيانات/بروفايلات JSON — يدمج نفس الشخص",
                                            {"entities": [
                                                {"name": "Kareem Adel", "description": "developer in Cairo"},
                                                {"name": "K. Adel", "description": "Cairo-based software dev"},
                                                {"name": "Sara M", "description": "designer in Alexandria"}]},
                                            note="One-time free embedding model download required.",
                                            note_ar="تحميل موديل التضمين مرة واحدة (مجاني)."),
    "rag_qa": InputSpec("qa", "A question + the findings to answer from (cited)",
                        "سؤال + النتائج اللي يجاوب منها (بمصادر)",
                        {"question": "Where is the target located?",
                         "results": SAMPLE_RESULTS["results"], "target": "kadel"},
                        note="Answers only from the supplied findings, with citations. "
                             "Uses local Ollama if running, else extractive.",
                        note_ar="بيجاوب من النتائج المقدّمة فقط ومعها الاستشهادات."),

    # ── verification: contradictions + persona comparison ────────────────
    "contradiction_detector": InputSpec(
        "results", "Results — sources that DISAGREE (country/name/birth year)",
        "نتائج — المصادر اللي بتتناقض (بلد/اسم/سنة ميلاد)",
        {"target": "kadel", "results": [
            {"source": "GitHub", "status": "found", "title": "profile",
             "raw_data": {"location": "Cairo, Egypt",
                          "display_name": "Kareem Adel"}},
            {"source": "Forum X", "status": "found", "title": "profile",
             "raw_data": {"country": "UAE", "display_name": "Omar Salem"}},
        ]},
        note="Conflicting stories across sources = sockpuppet/stolen-identity signal.",
        note_ar="تضارب الروايات بين المصادر = إشارة انتحال/حساب وهمي."),
    "persona_comparison": InputSpec(
        "results", "Two targets: {'target_a','results_a','target_b','results_b'}",
        "هدفان: نتائج A ونتائج B — المشترك بينهم",
        {"target_a": "kadel", "target_b": "k.adel99",
         "results_a": [
             {"source": "GitHub", "status": "found",
              "title": "GitHub profile kadel — Cairo developer osint tooling",
              "description": "contact kareem.adel@example.com @sara_m",
              "raw_data": {"username": "kadel", "display_name": "Sara M"}}],
         "results_b": [
             {"source": "Reddit", "status": "found",
              "title": "Reddit user k.adel99 — Cairo developer osint tooling",
              "description": "mail kareem.adel@example.com friend @sara_m",
              "raw_data": {"username": "kadel", "display_name": "Sara M"}}]},
        note="Shared accounts / channels / relations / interests + what's unique to each.",
        note_ar="المشترك في الحسابات والقنوات والعلاقات والاهتمامات + الفريد لكل طرف."),

    # ── transformers (real AI, gated download) ────────────────────────────
    "transformer_ner": InputSpec("text", "Text — BERT named-entity recognition",
                                 "نص — استخراج كيانات BERT",
                                 "Kareem Adel met Sara at Google's Cairo office in May 2024.",
                                 note="One-time free BERT model download required.",
                                 note_ar="تحميل موديل BERT مرة واحدة (مجاني)."),
    "zero_shot_threat": InputSpec("text", "Text — zero-shot threat/intent classification",
                                  "نص — تصنيف تهديد بدون تدريب مسبق",
                                  "Transfer the funds tonight or the files go public.",
                                  note="One-time free NLI model download required.",
                                  note_ar="تحميل موديل NLI مرة واحدة (مجاني)."),

    # ── face intelligence (optional insightface) ──────────────────────────
    "face_match": InputSpec("two_images", "Two photos — same person? (ArcFace)",
                            "صورتان — نفس الشخص؟",
                            "test",
                            note="Needs insightface+onnxruntime (free) and a one-time model "
                                 "pack download. Give two image paths: {'a': path1, 'b': path2}.",
                            note_ar="محتاج insightface (مجاني) وتحميل موديل مرة واحدة. "
                                    "اديه مسارين لصورتين."),
    "face_profile": InputSpec("image", "A photo — faces, age, sex (local)",
                              "صورة — الوجوه والسن والجنس (محلي)", "test",
                              note="Needs insightface+onnxruntime (free) and a one-time model pack download.",
                              note_ar="محتاج insightface (مجاني) وتحميل موديل مرة واحدة."),

    # ── operator-trained ML ───────────────────────────────────────────────
    "url_risk_ml": InputSpec("line", "URL or domain — trained phishing/malware risk",
                             "رابط أو دومين — خطورة مدرّبة",
                             "http://secure-account-verify.example.tk/login",
                             note="Train once: python -m core.cli train url-risk",
                             note_ar="درّبه مرة: python -m core.cli train url-risk"),
    "bot_handle_ml": InputSpec("line", "Username — trained bot-handle detector",
                               "اسم مستخدم — كاشف بوتات مدرّب", "crypto_pump_7741",
                               note="Train once: python -m core.cli train bot-handle",
                               note_ar="درّبه مرة: python -m core.cli train bot-handle"),
    "disposable_domain_ml": InputSpec("line", "Email or domain — disposable/burner detector",
                                      "إيميل أو دومين — كاشف الإيميلات المؤقتة",
                                      "user@tempmail-now.xyz",
                                      note="Train once: python -m core.cli train disposable-domain",
                                      note_ar="درّبه مرة: python -m core.cli train disposable-domain"),
    "spam_text_ml": InputSpec("text", "A message (SMS/DM/email body) — spam/scam risk",
                              "رسالة (SMS/DM/إيميل) — خطورة احتيال",
                              "URGENT! Your account is suspended. Verify now at "
                              "http://bit.ly/x or you will lose access. Reply WIN to claim £1000",
                              note="Train once: python -m core.cli train spam-text",
                              note_ar="درّبه مرة: python -m core.cli train spam-text"),

    # ── MK-2 Tier 1: social deep-dive collectors (live; offline examples) ──
    "facebook_likes_collector": InputSpec(
        "line", "Public Facebook post URL — collects visible reactions",
        "رابط بوست فيسبوك عام — يجمع التفاعلات الظاهرة",
        {"url": "https://www.facebook.com/x/posts/123", "html": _FB_REACT_HTML},
        network=True,
        note="Live: paste a public post URL. Login-walled posts return an honest notice.",
        note_ar="مباشر: الصق رابط بوست عام. البوستات المقفولة بتطلع إشعار صريح."),
    "facebook_comments_collector": InputSpec(
        "line", "Public Facebook post URL — collects visible comments",
        "رابط بوست فيسبوك عام — يجمع التعليقات الظاهرة",
        {"url": "https://www.facebook.com/x/posts/123", "html": _FB_COMMENT_HTML},
        network=True,
        note="Live: paste a public post URL. Arabic/English comments parsed.",
        note_ar="مباشر: الصق رابط بوست عام. بيقرأ التعليقات عربي/إنجليزي."),
    "instagram_posts_analyzer": InputSpec(
        "bundle", "Instagram handle (live via instaloader) or posts JSON",
        "هاندل إنستجرام (مباشر) أو posts JSON",
        {"username": "kadel", "posts": _IG_POSTS}, network=True,
        note="Needs instaloader for live; public profiles only.",
        note_ar="محتاج instaloader للمباشر؛ بروفايلات عامة فقط."),
    "tiktok_videos_collector": InputSpec(
        "bundle", "TikTok handle/URL (live via yt-dlp) or videos JSON",
        "هاندل/رابط تيك توك (مباشر) أو videos JSON",
        {"target": "kadel", "videos": _TT_VIDEOS}, network=True,
        note="Needs yt-dlp for live public metadata.",
        note_ar="محتاج yt-dlp لميتاداتا تيك توك العامة."),
    "twitter_x_deep_collector": InputSpec(
        "bundle", "X/Twitter query (live via snscrape) or posts JSON",
        "استعلام X/تويتر (مباشر) أو posts JSON",
        {"query": "from:kadel", "posts": _X_POSTS}, network=True,
        note="Needs snscrape for live public posts.",
        note_ar="محتاج snscrape لبوستات X العامة."),

    # ── MK-2 Tier 3: relationship intelligence (pure, offline) ────────────
    "relationship_tree_builder": InputSpec(
        "bundle", "Engagement bundle (comments/likes/photos) or a username",
        "حزمة تفاعل (تعليقات/لايكات/صور) أو اسم مستخدم",
        SAMPLE_RELATIONSHIP_BUNDLE, network=False,
        note="Paste a collected bundle, or a username to self-collect keyless.",
        note_ar="الصق حزمة مجمّعة، أو اسم مستخدم ليجمع بنفسه."),
    "interaction_pattern_analyzer": InputSpec(
        "bundle", "Engagement bundle or username — who initiates, cadence",
        "حزمة تفاعل أو اسم مستخدم — مين يبدأ، الإيقاع",
        SAMPLE_RELATIONSHIP_BUNDLE, network=False,
        note=_BUNDLE_NOTE, note_ar=_BUNDLE_NOTE_AR),
    "deep_relationship_explorer": InputSpec(
        "bundle", "Engagement bundle or username — depth-2 expansion plan",
        "حزمة تفاعل أو اسم مستخدم — خطة المستوى الثاني",
        SAMPLE_RELATIONSHIP_BUNDLE, network=False,
        note=_BUNDLE_NOTE, note_ar=_BUNDLE_NOTE_AR),

    # ── MK-2 Tier 2: media intelligence ───────────────────────────────────
    "image_content_analyzer_pro": InputSpec(
        "image", "Path to an image — CLIP scene/car/person/brand analysis",
        "مسار صورة — تحليل مشهد/سيارة/شخص/براند بـ CLIP", "test",
        note="One-time free CLIP download required.",
        note_ar="تحميل موديل CLIP مرة واحدة (مجاني)."),
    "location_intelligence_extractor": InputSpec(
        "image", "Path to a photo — extracts GPS coordinates from EXIF",
        "مسار صورة — يستخرج إحداثيات GPS من EXIF",
        {"exif": {"GPSInfo": {1: "N", 2: ((30, 1), (2, 1), (40, 1)),
                              3: "E", 4: ((31, 1), (14, 1), (8, 1))},
                  "Make": "Canon", "Model": "EOS 80D",
                  "DateTimeOriginal": "2024:05:01 18:00:00"}},
        note="Reads embedded GPS; many platforms strip it (honest no-GPS result).",
        note_ar="بيقرأ GPS المدمج؛ كتير من المنصات بتشيله (بيطلع نتيجة صريحة)."),

}


def input_spec_for(model_id: str) -> InputSpec:
    """The declared input contract for an analyzer (safe text fallback)."""
    return SPECS.get(model_id) or InputSpec(
        "text", "Input for this model…", "مدخل هذا الموديل…", "test")


def example_for(model_id: str) -> Any:
    """The runnable offline example payload for an analyzer."""
    return input_spec_for(model_id).example
