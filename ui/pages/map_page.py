"""
ONIX — Geospatial Intelligence Board (rebuilt)
==============================================

The professional map the investigation deserves:

  * **Session Memory native** — one click pulls every place the current
    session has learned (geocoding the ones that still lack coordinates) and
    plots them; search results with coordinates keep flowing in live.
  * **Categories** — every point is categorizable (home/work/cafe/mall/
    school/restaurant/hospital/mosque/hotel/…), each category its own color,
    with a legend that filters the board.
  * **Connections** — link any two points with a straight line *or a real
    road route* (OSRM public routing, keyless) in a chosen color; click a
    line to unlink it.
  * **Per-point intelligence** — popup with sources/weight, category picker,
    one-click "open in Google Maps", live OSM details (reverse-geocode +
    what's around via Overpass), connect/unlink, delete.
  * **Views** — markers, heatmap (hotter where places repeat), or both.
  * **Manual entry** — add-mode: click anywhere on the map (or type a place
    name) to drop a categorized point; it lands in the Session Memory too.
  * **Export** — a branded interactive HTML map *or* a print-ready report of
    all places + connections.

Architecture: Qt toolbar + QWebEngineView running Leaflet; a QWebChannel
bridge carries JS→Python events (add/categorize/connect/details/delete) and
Python pushes fresh state with ``onixSetData`` — no page reloads.
"""
from __future__ import annotations

import html as _html
import json
import logging
import webbrowser
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ui.styles.colors import Colors

logger = logging.getLogger(__name__)

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWebChannel import QWebChannel
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False

# category id -> (label, color)
CATEGORIES: dict[str, tuple[str, str]] = {
    "memory":     ("🧠 Memory", "#38BDF8"),
    "search":     ("🔎 Search hit", "#3FB950"),
    "home":       ("🏠 Home", "#F85149"),
    "work":       ("💼 Work", "#E3B341"),
    "cafe":       ("☕ Cafe", "#FB923C"),
    "restaurant": ("🍽 Restaurant", "#EC4899"),
    "mall":       ("🛍 Mall", "#A855F7"),
    "school":     ("🎓 School", "#3B82F6"),
    "hospital":   ("🏥 Hospital", "#14B8A6"),
    "mosque":     ("🕌 Mosque", "#10B981"),
    "hotel":      ("🏨 Hotel", "#6366F1"),
    # entity types — the map carries people/comms/orgs/vehicles, not just places
    "person":     ("🧑 Person", "#F472B6"),
    "phone":      ("📞 Phone", "#22D3EE"),
    "email":      ("✉ Email", "#60A5FA"),
    "domain":     ("🌐 Domain", "#34D399"),
    "company":    ("🏢 Company", "#FBBF24"),
    "vehicle":    ("🚗 Vehicle", "#FB7185"),
    "other":      ("📍 Other", "#94A3B8"),
}
LINK_COLORS = ["#38BDF8", "#F85149", "#3FB950", "#E3B341", "#A855F7", "#EC4899"]

OSRM_URL = "https://router.project-osrm.org/route/v1/driving"


class _RouteWorker(QThread):
    """Fetch a real road route between two points (OSRM, keyless)."""
    done = pyqtSignal(str, str, list)   # from_id, to_id, [[lat,lon],...]
    failed = pyqtSignal(str)

    def __init__(self, a: dict, b: dict, parent=None):
        super().__init__(parent)
        self._a, self._b = a, b

    def run(self):
        try:
            import httpx
            url = (f"{OSRM_URL}/{self._a['lon']},{self._a['lat']};"
                   f"{self._b['lon']},{self._b['lat']}"
                   "?overview=full&geometries=geojson")
            r = httpx.get(url, timeout=15,
                          headers={"User-Agent": "ONIX-OSINT/2.0"})
            data = r.json()
            coords = (data.get("routes") or [{}])[0].get("geometry", {}) \
                .get("coordinates") or []
            path = [[lat, lon] for lon, lat in coords]
            if path:
                self.done.emit(self._a["id"], self._b["id"], path)
            else:
                self.failed.emit("No road route found between the two points.")
        except Exception as exc:
            self.failed.emit(f"Routing failed: {exc}")


class _DetailsWorker(QThread):
    """Reverse-geocode + what's nearby (Nominatim + Overpass, keyless)."""
    done = pyqtSignal(str, str)          # point_id, html

    def __init__(self, point: dict, parent=None):
        super().__init__(parent)
        self._p = point

    def run(self):
        import httpx
        pid, lat, lon = self._p["id"], self._p["lat"], self._p["lon"]
        lines = []
        try:
            r = httpx.get("https://nominatim.openstreetmap.org/reverse",
                          params={"lat": lat, "lon": lon, "format": "json"},
                          headers={"User-Agent": "ONIX-OSINT/2.0"}, timeout=12)
            addr = (r.json() or {}).get("display_name", "")
            if addr:
                lines.append(f"<b>Address</b>: {_html.escape(addr)}")
        except Exception:
            pass
        try:
            q = (f'[out:json][timeout:10];(node(around:250,{lat},{lon})'
                 f'["name"]["amenity"];);out body 8;')
            r = httpx.get("https://overpass-api.de/api/interpreter",
                          params={"data": q},
                          headers={"User-Agent": "ONIX-OSINT/2.0"}, timeout=18)
            names = []
            for el in (r.json() or {}).get("elements", [])[:8]:
                tags = el.get("tags") or {}
                if tags.get("name"):
                    names.append(f"{_html.escape(tags['name'])} "
                                 f"<i>({_html.escape(tags.get('amenity', ''))})</i>")
            if names:
                lines.append("<b>Nearby (OSM)</b>: " + " · ".join(names))
        except Exception:
            pass
        self.done.emit(pid, "<br>".join(lines) or "No public OSM details here.")


class _GeocodeWorker(QThread):
    """Geocode the session-memory places that still lack coordinates."""
    done = pyqtSignal(int)

    def run(self):
        try:
            from core.intelligence.session_memory import SessionMemory
            self.done.emit(SessionMemory.instance().geocode_pending(limit=12))
        except Exception:
            self.done.emit(0)


class _MapBridge(QObject):
    """JS → Python event channel (QWebChannel)."""
    add_place = pyqtSignal(str, float, float, str)
    set_category = pyqtSignal(str, str)
    connect_points = pyqtSignal(str, str)
    remove_connection = pyqtSignal(int)
    remove_place = pyqtSignal(str)
    open_external = pyqtSignal(str)
    request_details = pyqtSignal(str)

    @pyqtSlot(str, float, float, str)
    def jsAddPlace(self, name, lat, lon, category):
        self.add_place.emit(name, lat, lon, category)

    @pyqtSlot(str, str)
    def jsSetCategory(self, pid, category):
        self.set_category.emit(pid, category)

    @pyqtSlot(str, str)
    def jsConnect(self, a, b):
        self.connect_points.emit(a, b)

    @pyqtSlot(int)
    def jsRemoveConnection(self, idx):
        self.remove_connection.emit(idx)

    @pyqtSlot(str)
    def jsRemovePlace(self, pid):
        self.remove_place.emit(pid)

    @pyqtSlot(str)
    def jsOpenExternal(self, url):
        self.open_external.emit(url)

    @pyqtSlot(str)
    def jsDetails(self, pid):
        self.request_details.emit(pid)


class _AddPlaceDialog(QDialog):
    """Type a place by hand (name or 'lat, lon'), pick its category."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add place")
        self.setMinimumWidth(380)
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY};color:{Colors.TEXT_PRIMARY};")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self._name = QLineEdit()
        self._name.setPlaceholderText("Place name — e.g. Cafe Greco, Cairo")
        self._name.setStyleSheet(self._css())
        form.addRow("Name:", self._name)
        self._coords = QLineEdit()
        self._coords.setPlaceholderText("Optional: 30.0444, 31.2357 (else geocoded)")
        self._coords.setStyleSheet(self._css())
        form.addRow("Coords:", self._coords)
        self._cat = QComboBox()
        for cid, (label, _c) in CATEGORIES.items():
            self._cat.addItem(label, cid)
        self._cat.setCurrentIndex(list(CATEGORIES).index("other"))
        self._cat.setStyleSheet(self._css())
        form.addRow("Category:", self._cat)
        lay.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def _css(self):
        return (f"background:{Colors.BG_SURFACE};border:1px solid "
                f"{Colors.BORDER_DEFAULT};border-radius:6px;"
                f"color:{Colors.TEXT_PRIMARY};padding:6px 10px;")

    def data(self):
        lat = lon = None
        raw = self._coords.text().strip()
        if "," in raw:
            try:
                lat, lon = (float(x.strip()) for x in raw.split(",", 1))
            except ValueError:
                lat = lon = None
        return self._name.text().strip(), lat, lon, self._cat.currentData()


class MapPage(QWidget):
    """The geospatial board. Public API kept: add_locations / set_active_case /
    set_map_html."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._case_id = None
        self._points: dict[str, dict] = {}      # id -> point
        self._connections: list[dict] = []      # {a, b, color, mode, path}
        self._next_id = 1
        self._workers: list[QThread] = []
        self._map_ready = False
        self._setup_ui()

    # ── UI ────────────────────────────────────────────────────────────────
    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        bar = QWidget()
        bar.setFixedHeight(52)
        bar.setStyleSheet(f"background:{Colors.BG_SECONDARY};"
                          f"border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 0, 14, 0)
        bl.setSpacing(8)

        title = QLabel("Geo Board")
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};font-size:16px;"
                            "font-weight:700;background:transparent;")
        bl.addWidget(title)

        self._status = QLabel("")
        self._status.setStyleSheet(f"color:{Colors.TEXT_MUTED};font-size:11px;"
                                   "background:transparent;")
        bl.addWidget(self._status, 1)

        mem_btn = self._btn("🧠 Load Session Memory", accent=True)
        mem_btn.setToolTip("Plot every place the session learned (geocodes the "
                           "ones without coordinates first)")
        mem_btn.clicked.connect(self._load_memory)
        bl.addWidget(mem_btn)

        add_btn = self._btn("➕ Add place")
        add_btn.setToolTip("Type a place (or use Add-mode in the map legend, "
                           "then click anywhere on the map)")
        add_btn.clicked.connect(self._add_place_dialog)
        bl.addWidget(add_btn)

        bl.addWidget(self._sep())

        self._connect_mode = QComboBox()
        self._connect_mode.addItem("Links: straight", "straight")
        self._connect_mode.addItem("Links: road route", "road")
        self._connect_mode.setStyleSheet(self._combo_css())
        self._connect_mode.setToolTip("How new connections are drawn — direct "
                                      "line or the real driving route (OSRM)")
        bl.addWidget(self._connect_mode)

        self._link_color = QComboBox()
        for c in LINK_COLORS:
            self._link_color.addItem(c, c)
        self._link_color.setStyleSheet(self._combo_css())
        self._link_color.setToolTip("Color of the next connection")
        bl.addWidget(self._link_color)

        auto_btn = self._btn("🧲 Auto-link similar")
        auto_btn.setToolTip("Connect same-category points automatically "
                            "(cafes↔cafes, malls↔malls…) in the category color — "
                            "press again to remove the auto-links")
        auto_btn.clicked.connect(self._auto_link_similar)
        bl.addWidget(auto_btn)

        multi_btn = self._btn("☑ Multi-select")
        multi_btn.setToolTip("Toggle multi-select: click several points in order, "
                             "then 'Connect chain' links them as a path")
        multi_btn.clicked.connect(lambda: self._run_js("toggleMulti()"))
        bl.addWidget(multi_btn)

        chain_btn = self._btn("🔗 Connect chain")
        chain_btn.setToolTip("Connect the multi-selected points in sequence")
        chain_btn.clicked.connect(lambda: self._run_js("connectMulti()"))
        bl.addWidget(chain_btn)

        bl.addWidget(self._sep())

        export_btn = self._btn("🖨 Export")
        export_btn.setToolTip("Interactive HTML map or print-ready report")
        export_btn.clicked.connect(self._export)
        bl.addWidget(export_btn)

        root.addWidget(bar)

        if HAS_WEBENGINE:
            self.web_view = QWebEngineView()
            self._bridge = _MapBridge()
            self._channel = QWebChannel()
            self._channel.registerObject("onix", self._bridge)
            self.web_view.page().setWebChannel(self._channel)
            self._bridge.add_place.connect(self._on_js_add_place)
            self._bridge.set_category.connect(self._on_set_category)
            self._bridge.connect_points.connect(self._on_connect_points)
            self._bridge.remove_connection.connect(self._on_remove_connection)
            self._bridge.remove_place.connect(self._on_remove_place)
            self._bridge.open_external.connect(lambda url: webbrowser.open(url))
            self._bridge.request_details.connect(self._on_request_details)
            self.web_view.loadFinished.connect(self._on_map_loaded)
            self.web_view.setHtml(self._board_html())
            root.addWidget(self.web_view, 1)
        else:
            self.web_view = None
            err = QLabel("PyQt6-WebEngine is required for the map.")
            err.setAlignment(Qt.AlignmentFlag.AlignCenter)
            err.setStyleSheet(f"color:{Colors.WARNING};font-size:15px;")
            root.addWidget(err, 1)

    def _btn(self, text, accent=False):
        b = QPushButton(text)
        b.setFixedHeight(30)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        if accent:
            b.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;"
                            "border-radius:6px;padding:0 14px;font-weight:600;")
        else:
            b.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};"
                            f"border:1px solid {Colors.BORDER_DEFAULT};"
                            "border-radius:6px;padding:0 12px;")
        return b

    def _sep(self):
        s = QLabel("|")
        s.setStyleSheet(f"color:{Colors.BORDER_DEFAULT};background:transparent;")
        return s

    def _combo_css(self):
        return (f"QComboBox{{background:{Colors.BG_SURFACE};"
                f"color:{Colors.TEXT_SECONDARY};"
                f"border:1px solid {Colors.BORDER_SUBTLE};border-radius:6px;"
                f"padding:4px 8px;font-size:11px;}}")

    # ── public API (kept for main_window) ─────────────────────────────────
    def set_active_case(self, case_id: int):
        self._case_id = case_id

    def add_locations(self, locations: list[dict]):
        """Search results with coordinates flow here live."""
        added = 0
        for loc in locations or []:
            try:
                lat, lon = float(loc["lat"]), float(loc["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            name = str(loc.get("title") or loc.get("desc") or "Search hit")[:80]
            if self._add_point(name, lat, lon, "search",
                               sources=[str(loc.get("desc") or "search")]):
                added += 1
        if added:
            self._push()
            self._set_status(f"+{added} location(s) from search results")

    def set_map_html(self, html_doc: str):
        """Legacy hook: show externally generated map HTML."""
        if self.web_view is not None:
            self.web_view.setHtml(html_doc)

    # ── state ──────────────────────────────────────────────────────────────
    def _add_point(self, name, lat, lon, category, sources=None, count=1) -> bool:
        key = f"{round(lat, 5)},{round(lon, 5)}"
        for p in self._points.values():
            if f"{round(p['lat'], 5)},{round(p['lon'], 5)}" == key \
                    and p["name"].lower() == name.lower():
                p["count"] += 1
                return False
        pid = f"p{self._next_id}"
        self._next_id += 1
        self._points[pid] = {
            "id": pid, "name": name, "lat": lat, "lon": lon,
            "category": category if category in CATEGORIES else "other",
            "sources": list(sources or []), "count": max(1, int(count)),
        }
        return True

    def _run_js(self, js: str):
        """Run a snippet in the Leaflet view (no-op without WebEngine)."""
        if getattr(self, "web_view", None) and getattr(self, "_map_ready", False):
            self.web_view.page().runJavaScript(js)

    def _push(self):
        if not (self.web_view and self._map_ready):
            return
        payload = json.dumps({
            "points": list(self._points.values()),
            "connections": self._connections,
            "categories": {k: {"label": v[0], "color": v[1]}
                           for k, v in CATEGORIES.items()},
        }, ensure_ascii=False)
        self.web_view.page().runJavaScript(f"onixSetData({payload});")

    def _set_status(self, text: str):
        self._status.setText(str(text))

    def _on_map_loaded(self, ok: bool):
        self._map_ready = bool(ok)
        if ok:
            self._push()

    # ── actions ────────────────────────────────────────────────────────────
    def _load_memory(self):
        self._set_status("Geocoding pending places from Session Memory…")
        worker = _GeocodeWorker(self)
        worker.done.connect(self._on_geocoded)
        self._workers.append(worker)
        worker.start()

    def _on_geocoded(self, n: int):
        try:
            from core.intelligence.session_memory import SessionMemory
            pts = SessionMemory.instance().map_points()
        except Exception:
            pts = []
        added = 0
        for p in pts:
            cat = p.get("category") or "memory"
            if self._add_point(p["name"], p["lat"], p["lon"],
                               cat if cat in CATEGORIES else "memory",
                               sources=p.get("sources"), count=p.get("count", 1)):
                added += 1
        # case locations too, when a case is active
        if self._case_id:
            try:
                from core.db.repository import Repository
                for c in Repository().get_case_items(self._case_id) or []:
                    raw = c.get("raw_data") or {}
                    if isinstance(raw, str):
                        try:
                            raw = json.loads(raw)
                        except Exception:
                            raw = {}
                    lat, lon = raw.get("lat"), raw.get("lon")
                    if lat is not None and lon is not None:
                        if self._add_point(str(c.get("title") or "Case item")[:80],
                                           float(lat), float(lon), "other",
                                           sources=["case"]):
                            added += 1
            except Exception:
                pass
        self._push()
        self._set_status(f"Session Memory loaded — {len(self._points)} point(s) "
                         f"on the board (+{n} geocoded now)")

    def _add_place_dialog(self):
        dlg = _AddPlaceDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        name, lat, lon, category = dlg.data()
        if not name and lat is None:
            return
        if lat is None:
            self._set_status(f"Geocoding '{name}'…")
            try:
                from core.intelligence.session_memory import SessionMemory
                hit = SessionMemory._nominatim(name)
                if not hit:
                    self._set_status(f"'{name}' not found by the geocoder.")
                    return
                lat, lon = hit["lat"], hit["lon"]
            except Exception as exc:
                self._set_status(f"Geocoding failed: {exc}")
                return
        self._register_manual(name or f"{lat},{lon}", lat, lon, category)

    def _register_manual(self, name, lat, lon, category):
        self._add_point(name, lat, lon, category, sources=["manual"])
        try:
            from core.intelligence.session_memory import SessionMemory
            SessionMemory.instance().add_manual_place(name, lat, lon,
                                                      category=category)
        except Exception:
            pass
        self._push()
        self._set_status(f"Added: {name}")

    # ── bridge handlers (JS events) ────────────────────────────────────────
    def _on_js_add_place(self, name, lat, lon, category):
        self._register_manual(name, lat, lon, category)

    def _on_set_category(self, pid, category):
        p = self._points.get(pid)
        if p and category in CATEGORIES:
            p["category"] = category
            try:
                from core.intelligence.session_memory import SessionMemory
                rec = SessionMemory.instance().places.get(p["name"].strip().lower())
                if rec:
                    rec["category"] = category
            except Exception:
                pass
            self._push()

    def _auto_link_similar(self):
        """One click: chain every category's points together (cafes with
        cafes, malls with malls…) in the category color. Toggles off."""
        previous_auto = [c for c in self._connections if c.get("auto")]
        if previous_auto:
            self._connections = [c for c in self._connections if not c.get("auto")]
            self._push()
            self._set_status("Auto-links removed")
            return
        from collections import defaultdict
        groups: dict[str, list] = defaultdict(list)
        for p in self._points.values():
            groups[p["category"]].append(p)
        added = 0
        for cat, pts in groups.items():
            if len(pts) < 2:
                continue
            color = CATEGORIES.get(cat, CATEGORIES["other"])[1]
            # greedy nearest-neighbour chain — short, readable paths
            remaining = list(pts)
            chain = [remaining.pop(0)]
            while remaining:
                last = chain[-1]
                nxt = min(remaining,
                          key=lambda q: (q["lat"] - last["lat"]) ** 2
                          + (q["lon"] - last["lon"]) ** 2)
                remaining.remove(nxt)
                chain.append(nxt)
            for a, b in zip(chain, chain[1:]):
                self._connections.append({
                    "a": a["id"], "b": b["id"], "color": color,
                    "mode": "auto", "auto": True,
                    "path": [[a["lat"], a["lon"]], [b["lat"], b["lon"]]],
                })
                added += 1
        self._push()
        self._set_status(f"Auto-linked {added} pair(s) by category"
                         if added else "Need 2+ points sharing a category first")

    def _on_connect_points(self, a, b):
        if a == b or a not in self._points or b not in self._points:
            return
        color = self._link_color.currentData()
        mode = self._connect_mode.currentData()
        if mode == "road":
            self._set_status("Fetching the road route (OSRM)…")
            worker = _RouteWorker(self._points[a], self._points[b], self)
            worker.done.connect(self._on_route_done)
            worker.failed.connect(self._set_status)
            self._workers.append(worker)
            worker.start()
        else:
            pa, pb = self._points[a], self._points[b]
            self._connections.append({
                "a": a, "b": b, "color": color, "mode": "straight",
                "path": [[pa["lat"], pa["lon"]], [pb["lat"], pb["lon"]]],
            })
            self._push()
            self._set_status(f"Linked {pa['name']} ↔ {pb['name']}")

    def _on_route_done(self, a, b, path):
        self._connections.append({
            "a": a, "b": b, "color": self._link_color.currentData(),
            "mode": "road", "path": path,
        })
        self._push()
        self._set_status(f"Road route linked ({len(path)} segment points)")

    def _on_remove_connection(self, idx: int):
        if 0 <= idx < len(self._connections):
            self._connections.pop(idx)
            self._push()
            self._set_status("Connection removed")

    def _on_remove_place(self, pid: str):
        if pid in self._points:
            name = self._points[pid]["name"]
            del self._points[pid]
            self._connections = [c for c in self._connections
                                 if c["a"] != pid and c["b"] != pid]
            self._push()
            self._set_status(f"Removed: {name}")

    def _on_request_details(self, pid: str):
        p = self._points.get(pid)
        if not p:
            return
        worker = _DetailsWorker(p, self)
        worker.done.connect(self._on_details_done)
        self._workers.append(worker)
        worker.start()

    def _on_details_done(self, pid: str, details_html: str):
        if self.web_view:
            self.web_view.page().runJavaScript(
                f"onixDetails({json.dumps(pid)}, {json.dumps(details_html)});")

    # ── export ─────────────────────────────────────────────────────────────
    def _export(self):
        from PyQt6.QtWidgets import QFileDialog, QInputDialog
        kind, ok = QInputDialog.getItem(
            self, "Export", "What to export:",
            ["Interactive map (HTML)", "Print-ready report (HTML)"], 0, False)
        if not ok:
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        default = f"onix_geo_{'map' if 'map' in kind.lower() else 'report'}_{ts}.html"
        path, _ = QFileDialog.getSaveFileName(self, "Save export", default,
                                              "HTML (*.html)")
        if not path:
            return
        doc = (self._board_html(export=True) if "map" in kind.lower()
               else self._report_html())
        Path(path).write_text(doc, encoding="utf-8")
        self._set_status(f"Exported: {path}")
        webbrowser.open(path)

    def _report_html(self) -> str:
        """Branded, print-ready report of every place + connection."""
        from core import branding
        rows = []
        for p in sorted(self._points.values(), key=lambda x: -x["count"]):
            label, color = CATEGORIES.get(p["category"], CATEGORIES["other"])
            gmaps = f"https://www.google.com/maps?q={p['lat']},{p['lon']}"
            rows.append(
                f"<tr><td><span style='color:{color}'>●</span> "
                f"{_html.escape(p['name'])}</td>"
                f"<td>{_html.escape(label)}</td>"
                f"<td>{p['lat']:.5f}, {p['lon']:.5f}</td>"
                f"<td>{p['count']}</td>"
                f"<td>{_html.escape(', '.join(p['sources'][:4]))}</td>"
                f"<td><a href='{gmaps}'>Google Maps</a></td></tr>")
        conns = []
        for c in self._connections:
            a = self._points.get(c["a"], {}).get("name", "?")
            b = self._points.get(c["b"], {}).get("name", "?")
            conns.append(f"<li><span style='color:{c['color']}'>━</span> "
                         f"{_html.escape(a)} ↔ {_html.escape(b)} "
                         f"({c['mode']})</li>")
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn_html = (("<h1 style='font-size:16px'>Connections</h1><ul>"
                      + "".join(conns) + "</ul>") if conns else "")
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>ONIX Geo Report</title><style>
 body{{font-family:'Segoe UI',Arial;margin:0;background:#EEF2F7;color:#1B2B3F;padding:30px}}
 .page{{max-width:900px;margin:auto;background:#fff;border-radius:12px;
        box-shadow:0 8px 30px rgba(11,31,58,.12);padding:0 0 24px;overflow:hidden}}
 .bar{{height:6px;background:linear-gradient(90deg,{branding.BRAND_TEAL},
        {branding.BRAND_CYAN} 55%,{branding.BRAND_VIOLET})}}
 h1{{margin:18px 32px 2px;font-size:22px}}
 .sub{{margin:0 32px 14px;color:#5B6B82;font-size:12px}}
 table{{width:calc(100% - 64px);margin:8px 32px;border-collapse:collapse;font-size:13px}}
 th,td{{border-bottom:1px solid #E4E9F0;padding:8px 10px;text-align:left}}
 th{{color:#5B6B82;font-size:11px;text-transform:uppercase;letter-spacing:.06em}}
 ul{{margin:8px 40px;font-size:13px}} a{{color:{branding.BRAND_TEAL}}}
 footer{{margin:18px 32px 0;color:#7C8BA1;font-size:11px;
         border-top:1px solid #E4E9F0;padding-top:10px}}
 @media print{{body{{background:#fff;padding:0}} .page{{box-shadow:none}}}}
</style></head><body><div class="page"><div class="bar"></div>
<h1>Geospatial Intelligence Report</h1>
<div class="sub">{branding.BRAND_FULL_NAME} · generated {ts} ·
 {len(self._points)} place(s) · {len(self._connections)} connection(s)</div>
<table><tr><th>Place</th><th>Category</th><th>Coordinates</th><th>Weight</th>
<th>Sources</th><th>Open</th></tr>{''.join(rows)}</table>
{conn_html}
<footer>{branding.BRAND_COPYRIGHT} · Coordinates from sources/Nominatim ·
 categories assigned by the analyst</footer>
</div></body></html>"""

    # ── the Leaflet board ──────────────────────────────────────────────────
    def _board_html(self, export: bool = False) -> str:
        data = json.dumps({
            "points": list(self._points.values()),
            "connections": self._connections,
            "categories": {k: {"label": v[0], "color": v[1]}
                           for k, v in CATEGORIES.items()},
        }, ensure_ascii=False) if export else "null"
        bridge_js = "" if export else (
            '<script src="qrc:///qtwebchannel/qwebchannel.js"></script>')
        bridge_init = "" if export else """
  new QWebChannel(qt.webChannelTransport, function (channel) {
    window.onixBridge = channel.objects.onix;
  });"""
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js"></script>
{bridge_js}
<style>
  html,body,#map {{ height:100%; margin:0; background:#0D1117; }}
  .leaflet-popup-content-wrapper {{ background:#151B24; color:#E8EDF4;
      border:1px solid #2A3441; border-radius:10px; font-family:'Segoe UI'; }}
  .leaflet-popup-tip {{ background:#151B24; }}
  .onx-panel {{ background:#151B24EE; color:#E8EDF4; border:1px solid #2A3441;
      border-radius:10px; padding:10px 12px; font:12px 'Segoe UI';
      max-height:70vh; overflow:auto; }}
  .onx-panel label {{ display:block; margin:2px 0; cursor:pointer; }}
  .onx-panel hr {{ border:0; border-top:1px solid #2A3441; margin:6px 0; }}
  .onx-btn {{ background:#1B2330; color:#E8EDF4; border:1px solid #2A3441;
      border-radius:6px; padding:3px 8px; margin:2px 2px 0 0; cursor:pointer;
      font-size:11px; }}
  .onx-btn:hover {{ border-color:#3B82F6; }}
  .onx-btn.active {{ background:#3B82F6; border-color:#3B82F6; color:#fff; }}
  select,input {{ background:#1B2330; color:#E8EDF4; border:1px solid #2A3441;
      border-radius:5px; padding:2px 6px; font-size:11px; }}
</style></head><body>
<div id="map"></div>
<script>
var EXPORT_DATA = {data};
var map = L.map('map', {{zoomControl:true}}).setView([26.8, 30.8], 5);

// Basemaps — default is the light, Google-Maps-like Voyager (streets, POI
// labels, cafes/shops at high zoom). "Detailed" = full OSM with POI icons.
var BASEMAPS = {{
  light: L.tileLayer(
    'https://{{s}}.basemaps.cartocdn.com/rastertiles/voyager/{{z}}/{{x}}/{{y}}{{r}}.png',
    {{attribution:'© OpenStreetMap · © CARTO', maxZoom:19}}),
  detailed: L.tileLayer(
    'https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',
    {{attribution:'© OpenStreetMap contributors', maxZoom:19}}),
  dark: L.tileLayer(
    'https://{{s}}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}{{r}}.png',
    {{attribution:'© OpenStreetMap · © CARTO', maxZoom:19}})
}};
var currentBase = 'light';
BASEMAPS.light.addTo(map);

function setBasemap(name) {{
  if (!BASEMAPS[name] || name === currentBase) return;
  map.removeLayer(BASEMAPS[currentBase]);
  BASEMAPS[name].addTo(map);
  currentBase = name;
  ['light','detailed','dark'].forEach(function(x) {{
    var el = document.getElementById('b-'+x);
    if (el) el.classList.toggle('active', x===name);
  }});
}}

var STATE = {{points:[], connections:[], categories:{{}}}};
var hidden = {{}};            // category -> true when filtered out
var view = 'markers';         // markers | heat | both
var addMode = false;
var pendingFrom = null;
var multiMode = false;        // multi-select / multi-connect
var multiSel = [];            // selected point ids while multiMode is on
var markerLayer = L.layerGroup().addTo(map);
var lineLayer = L.layerGroup().addTo(map);
var heatLayer = null;
{bridge_init}

function esc(s) {{ return String(s||'').replace(/[&<>"]/g,
  function(c) {{ return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]; }}); }}

function popupHtml(p) {{
  var cat = STATE.categories[p.category] || {{label:p.category, color:'#94a3b8'}};
  var opts = Object.entries(STATE.categories).map(function(kv) {{
    return '<option value="'+kv[0]+'"'+(kv[0]===p.category?' selected':'')+'>'
           +kv[1].label+'</option>'; }}).join('');
  return '<b style="color:'+cat.color+'">'+esc(p.name)+'</b><br>' +
    '<span style="color:#9AA7B8;font-size:11px">'+p.lat.toFixed(5)+', '+p.lon.toFixed(5)+
    ' · seen '+p.count+'x · '+esc((p.sources||[]).slice(0,3).join(', '))+'</span><br>' +
    'Category: <select onchange="onixBridge.jsSetCategory(\\''+p.id+'\\', this.value)">'+opts+'</select><br>' +
    '<button class="onx-btn" onclick="startLink(\\''+p.id+'\\')">🔗 Connect</button>' +
    '<button class="onx-btn" onclick="onixBridge.jsDetails(\\''+p.id+'\\')">ℹ Details</button>' +
    '<button class="onx-btn" onclick="onixBridge.jsOpenExternal(\\'https://www.google.com/maps?q='+p.lat+','+p.lon+'\\')">🌍 Google Maps</button>' +
    '<button class="onx-btn" onclick="onixBridge.jsRemovePlace(\\''+p.id+'\\')">🗑</button>' +
    '<div id="det-'+p.id+'" style="margin-top:5px;font-size:11px;color:#9AA7B8"></div>';
}}

function startLink(pid) {{
  pendingFrom = pid;
  var src = STATE.points.filter(function(x) {{ return x.id===pid; }})[0] || {{}};
  document.getElementById('linkhint').textContent =
    '🔗 linking from "'+ (src.name||'?') +'" — click the target point';
  map.closePopup();
}}

function render() {{
  markerLayer.clearLayers(); lineLayer.clearLayers();
  if (heatLayer) {{ map.removeLayer(heatLayer); heatLayer = null; }}

  STATE.connections.forEach(function (c, idx) {{
    var pl = L.polyline(c.path, {{color:c.color, weight:3, opacity:0.85,
        dashArray: c.mode==='straight' ? '6 6'
                 : c.mode==='auto' ? '2 7' : null}});
    pl.bindPopup('<b>Connection</b> ('+c.mode+')<br>' +
      '<button class="onx-btn" onclick="onixBridge.jsRemoveConnection('+idx+')">✂ Unlink</button>');
    pl.addTo(lineLayer);
  }});

  var heatPts = [];
  STATE.points.forEach(function (p) {{
    if (hidden[p.category]) return;
    heatPts.push([p.lat, p.lon, Math.min(1, 0.35 + p.count*0.15)]);
    if (view === 'heat') return;
    var cat = STATE.categories[p.category] || {{color:'#94a3b8'}};
    var m = L.circleMarker([p.lat, p.lon], {{
      radius: 7 + Math.min(9, p.count), color: cat.color, weight: 2,
      fillColor: cat.color, fillOpacity: 0.55 }});
    if (multiSel.indexOf(p.id) >= 0) {{ m.setStyle({{weight: 5, color: '#F8FAFC'}}); }}
    m.bindPopup(popupHtml(p), {{maxWidth: 320}});
    m.on('click', function () {{
      if (multiMode) {{
        var i = multiSel.indexOf(p.id);
        if (i >= 0) {{ multiSel.splice(i, 1); }} else {{ multiSel.push(p.id); }}
        document.getElementById('linkhint').textContent =
          '🔗 multi-connect: ' + multiSel.length + ' selected — press "Connect chain"';
        map.closePopup();
        render();
        return;
      }}
      if (pendingFrom && pendingFrom !== p.id && window.onixBridge) {{
        onixBridge.jsConnect(pendingFrom, p.id);
        pendingFrom = null;
        document.getElementById('linkhint').textContent = '';
        map.closePopup();
      }}
    }});
    m.addTo(markerLayer);
  }});
  if ((view === 'heat' || view === 'both') && heatPts.length) {{
    // leaflet-heat throws IndexSizeError whenever the map canvas has no size
    // (during panel resizes / before first layout) and the exception would
    // wipe the whole board — so: never add it on a zero-size map, and retry.
    map.invalidateSize();
    if (map.getSize().x > 0 && map.getSize().y > 0) {{
      try {{
        heatLayer = L.heatLayer(heatPts, {{radius: 32, blur: 22,
          gradient: {{0.2:'#3B82F6', 0.5:'#E3B341', 0.8:'#F85149'}}}}).addTo(map);
      }} catch (e) {{ heatLayer = null; }}
    }} else {{
      setTimeout(render, 300);
    }}
  }}
  renderLegend();
}}

function renderLegend() {{
  var counts = {{}};
  STATE.points.forEach(function(p) {{ counts[p.category] = (counts[p.category]||0)+1; }});
  var rows = Object.entries(STATE.categories)
    .filter(function(kv) {{ return counts[kv[0]]; }})
    .map(function(kv) {{
      return '<label><input type="checkbox" '+(hidden[kv[0]]?'':'checked')+
      ' onchange="hidden[\\''+kv[0]+'\\'] = !this.checked; render();"> '+
      '<span style="color:'+kv[1].color+'">●</span> '+kv[1].label+' ('+counts[kv[0]]+')</label>'; }})
    .join('');
  document.getElementById('cats').innerHTML = rows || '<i>no points yet</i>';
}}

function onixSetData(data) {{
  STATE = data;
  render();
  if (STATE.points.length) {{
    var pts = STATE.points.map(function(p) {{ return [p.lat, p.lon]; }});
    map.fitBounds(L.latLngBounds(pts).pad(0.2));
  }}
}}

function onixDetails(pid, html) {{
  var el = document.getElementById('det-' + pid);
  if (el) el.innerHTML = html;
}}

// legend / controls panel
var panel = L.control({{position:'topright'}});
panel.onAdd = function () {{
  var div = L.DomUtil.create('div', 'onx-panel');
  div.innerHTML =
    '<b>Basemap</b><br>' +
    '<button class="onx-btn active" id="b-light" onclick="setBasemap(\\'light\\')">🗺 Light</button>' +
    '<button class="onx-btn" id="b-detailed" onclick="setBasemap(\\'detailed\\')">📍 Detailed</button>' +
    '<button class="onx-btn" id="b-dark" onclick="setBasemap(\\'dark\\')">🌙 Dark</button>' +
    '<hr><b>View</b><br>' +
    '<button class="onx-btn active" id="v-markers" onclick="setView(\\'markers\\')">Markers</button>' +
    '<button class="onx-btn" id="v-heat" onclick="setView(\\'heat\\')">Heatmap</button>' +
    '<button class="onx-btn" id="v-both" onclick="setView(\\'both\\')">Both</button>' +
    '<hr><b>Categories</b><div id="cats"><i>no points yet</i></div>' +
    '<hr><button class="onx-btn" id="addbtn" onclick="toggleAdd()">➕ Add-mode: off</button>' +
    '<div id="linkhint" style="color:#E3B341;font-size:11px;margin-top:4px"></div>';
  L.DomEvent.disableClickPropagation(div);
  return div;
}};
panel.addTo(map);

function setView(v) {{
  view = v;
  ['markers','heat','both'].forEach(function(x) {{
    document.getElementById('v-'+x).classList.toggle('active', x===v); }});
  render();
}}

function toggleAdd() {{
  addMode = !addMode;
  document.getElementById('addbtn').textContent =
    '➕ Add-mode: ' + (addMode ? 'ON — click the map' : 'off');
  document.getElementById('addbtn').classList.toggle('active', addMode);
}}

// multi-select / multi-connect (Phase 3) — reuses jsConnect for each chain pair
function toggleMulti() {{
  multiMode = !multiMode; multiSel = [];
  document.getElementById('linkhint').textContent = multiMode
    ? '🔗 multi-connect ON — click points in order, then "Connect chain"' : '';
  render();
}}
function connectMulti() {{
  if (multiSel.length >= 2 && window.onixBridge) {{
    for (var i = 0; i < multiSel.length - 1; i++) {{
      onixBridge.jsConnect(multiSel[i], multiSel[i + 1]);
    }}
  }}
  multiSel = []; multiMode = false;
  document.getElementById('linkhint').textContent = '';
  render();
}}

map.on('click', function (e) {{
  if (!addMode || !window.onixBridge) return;
  var opts = Object.entries(STATE.categories).map(function(kv) {{
    return '<option value="'+kv[0]+'">'+kv[1].label+'</option>'; }}).join('');
  var html = '<b>New place</b><br>' +
    '<input id="np-name" placeholder="name…" style="width:150px"><br>' +
    '<select id="np-cat" style="margin-top:4px">'+opts+'</select> ' +
    '<button class="onx-btn" onclick="' +
    "onixBridge.jsAddPlace(document.getElementById('np-name').value||'Place', " +
    e.latlng.lat + ', ' + e.latlng.lng + ", document.getElementById('np-cat').value); " +
    'map.closePopup();">Save</button>';
  L.popup().setLatLng(e.latlng).setContent(html).openOn(map);
}});

if (EXPORT_DATA) onixSetData(EXPORT_DATA);
</script></body></html>"""
