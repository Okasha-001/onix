"""ONIX desktop design tokens and navigation structure.

Single source of truth for the palette. A professional dark "intelligence
console" look: cool slate neutrals (the "#0D1117" family) with ONE refined
blue brand accent (#3B82F6) for primary actions / active state, a sky-blue
(#38BDF8) secondary highlight, and a violet reserved for the Truth / Twin
surfaces. Semantic colours (success/warning/danger/info) are clear and modern.
Structure (radii, components, layout) follows nexu-io/open-design.

Token NAMES are kept stable on purpose: every page references ``Colors.*``,
so remapping the values here re-skins the whole app at once.
"""


class Colors:
    """Centralized dark theme tokens (professional cool-slate + blue accent)."""

    # Backgrounds — layered cool slate surfaces.
    BG_BASE = "#0D1117"       # app canvas
    BG_PRIMARY = "#10151D"    # sidebar / topbar chrome
    BG_SECONDARY = "#151B24"  # cards / panels
    BG_SURFACE = "#1B232E"    # inputs / hover
    BG_ELEVATED = "#222C39"   # popovers / elevated

    # Borders
    BORDER_SUBTLE = "#1C2531"
    BORDER_DEFAULT = "#2A3441"
    BORDER_FOCUS = "#3B82F6"    # accent (focus / active affordances)
    BORDER_LIGHT = "#3A4655"

    # Text — cool, high-legibility tiers.
    TEXT_PRIMARY = "#E8EDF4"
    TEXT_SECONDARY = "#9AA7B8"
    TEXT_MUTED = "#6A7686"
    TEXT_DISABLED = "#47525F"

    # Accent — the single brand highlight (refined blue).
    ACCENT = "#3B82F6"
    ACCENT_SUBTLE = "#11233F"   # dark blue tint background
    ACCENT_BORDER = "#2B4D7D"

    # Secondary brand accent (violet) — used sparingly (Truth, Twin, graph).
    BRAND_VIOLET = "#8B5CF6"

    # Selection / focus — same blue family as the accent.
    SELECTED = "#3B82F6"

    # Semantic — clear, modern hues on the cool scale.
    SUCCESS = "#2EA043"
    SUCCESS_BG = "#0B2417"
    WARNING = "#D29922"
    WARNING_BG = "#241C06"
    DANGER = "#DA3633"
    DANGER_BG = "#2A0E0E"
    INFO = "#38BDF8"
    INFO_BG = "#08263A"

    SUCCESS_TEXT = "#3FB950"
    WARNING_TEXT = "#E3B341"
    DANGER_TEXT = "#F85149"
    INFO_TEXT = "#56C7FA"

    # Compatibility aliases for existing pages
    BG_DARK = BG_BASE
    BG_DARKEST = BG_BASE
    BG_DARKER = BG_BASE
    BG_INPUT = BG_SURFACE
    BG_HOVER = BG_SURFACE
    BG_CARD = BG_SECONDARY
    BORDER = BORDER_DEFAULT
    TEXT = TEXT_PRIMARY
    TEXT_DIM = TEXT_MUTED
    ERROR = DANGER
    ERROR_BG = DANGER_BG
    ACCENT_CYAN = ACCENT
    ACCENT_CYAN_LIGHT = "#60A5FA"
    ACCENT_CYAN_DARK = ACCENT_BORDER
    ACCENT_PURPLE = BRAND_VIOLET
    ACCENT_PURPLE_LIGHT = "#A78BFA"
    ACCENT_PURPLE_DARK = "#6D28D9"
    ACCENT_BLUE = INFO
    FORENSIC_GREEN = SUCCESS
    FORENSIC_BG = SUCCESS_BG
    AGENT_ORANGE = WARNING
    AGENT_BG = WARNING_BG
    TRUTH_PURPLE = BRAND_VIOLET
    TRUTH_BG = "#15123A"

    SHADOW_COLOR = "rgba(0, 0, 0, 150)"
    SHADOW_GLOW_CYAN = "rgba(59, 130, 246, 61)"
    SHADOW_GLOW_PURPLE = "rgba(139, 92, 246, 61)"

    # Graph entity palette — distinct, harmonious.
    GRAPH_PERSON = ACCENT
    GRAPH_PLATFORM = INFO_TEXT
    GRAPH_LOCATION = SUCCESS_TEXT
    GRAPH_ORG = WARNING_TEXT
    GRAPH_INTEREST = ACCENT_PURPLE
    GRAPH_EDGE = BORDER_DEFAULT

    # Gradient aliases used by widgets/charts (blue brand sweep).
    GRADIENT_PRIMARY = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 #38BDF8)"
    GRADIENT_BUTTON = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563EB, stop:1 {ACCENT})"
    GRADIENT_BUTTON_HOVER = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #60A5FA, stop:1 #38BDF8)"
    GRADIENT_BRAND = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:0.55 #38BDF8, stop:1 {BRAND_VIOLET})"


# Navigation follows the investigation workflow, top to bottom:
# find → understand → analyze with AI → manage evidence → consult data → deliver.
NAV_SECTIONS = [
    {
        "id": "investigate",
        "label": None,
        "items": [
            {"id": "dashboard", "label": "Overview", "icon": "dashboard"},
            {"id": "search", "label": "Search", "icon": "search"},
            {"id": "results", "label": "Results", "icon": "results"},
            {"id": "investigation", "label": "Workspace", "icon": "investigation"},
            {"id": "monitoring", "label": "Watchlist", "icon": "monitoring"},
        ],
    },
    {
        "id": "intelligence",
        "label": "Understand",
        "items": [
            {"id": "profile", "label": "Profiles", "icon": "profile"},
            {"id": "graph", "label": "Graph", "icon": "graph"},
            {"id": "timeline", "label": "Timeline", "icon": "timeline"},
            {"id": "map", "label": "Map", "icon": "map"},
            {"id": "analytics", "label": "Analytics", "icon": "analytics"},
        ],
    },
    {
        "id": "ai",
        "label": "AI & Models",
        "items": [
            {"id": "ai_lab", "label": "AI Lab", "icon": "ai_lab"},
            {"id": "agents", "label": "Agents", "icon": "agents"},
            {"id": "truth", "label": "Truth Engine", "icon": "truth"},
            {"id": "digital_twin", "label": "Digital Twin", "icon": "digital_twin"},
        ],
    },
    {
        "id": "evidence",
        "label": "Evidence & Cases",
        "items": [
            {"id": "cases", "label": "Cases", "icon": "cases"},
            {"id": "forensic", "label": "Forensic", "icon": "forensic"},
            {"id": "image_analysis", "label": "Images", "icon": "image_analysis"},
            {"id": "pipeline_composer", "label": "Pipelines", "icon": "pipeline"},
            {"id": "pipeline_results", "label": "Deep Dive", "icon": "pipeline"},
        ],
    },
    {
        "id": "data",
        "label": "Data",
        "items": [
            {"id": "data_sources", "label": "Data Sources", "icon": "data_sources"},
            {"id": "dataset_viewer", "label": "Datasets", "icon": "dataset_viewer"},
        ],
    },
    {
        "id": "output",
        "label": "Deliver",
        "items": [
            {"id": "report", "label": "Reports", "icon": "report"},
        ],
    },
]

NAV_BOTTOM = [
    {"id": "history", "label": "History", "icon": "history"},
    {"id": "settings", "label": "Settings", "icon": "settings"},
]
