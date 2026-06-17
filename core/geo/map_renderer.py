"""
ONIX — Map Renderer
Generate interactive Folium maps from location data
"""


class MapRenderer:
    def render(self, locations: list[dict], zoom_start: int = 3) -> str:
        try:
            import folium
            from folium.plugins import MarkerCluster

            m = folium.Map(location=[20, 0], zoom_start=zoom_start,
                           tiles="CartoDB dark_matter")
            cluster = MarkerCluster().add_to(m)

            for loc in locations:
                coords = self._geocode(loc.get("name", ""))
                if coords:
                    folium.Marker(
                        location=coords,
                        popup=f"<b>{loc.get('name', '')}</b><br>{loc.get('type', '')}",
                        tooltip=loc.get("name", ""),
                        icon=folium.Icon(color="blue", icon="info-sign"),
                    ).add_to(cluster)

            return m._repr_html_()
        except ImportError:
            return self._fallback()

    def _geocode(self, location_name: str):
        try:
            import geocoder
            g = geocoder.osm(location_name)
            if g.ok:
                return [g.lat, g.lng]
        except Exception:
            pass
        return None

    def _fallback(self):
        return """<html><body style="background:#0a0e17;color:#64748b;
        font-family:'Segoe UI';display:flex;justify-content:center;
        align-items:center;height:100vh;"><div>
        <p>Install folium for maps: pip install folium</p>
        </div></body></html>"""
