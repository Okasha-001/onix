"""exifread — image EXIF + GPS extraction (offline, pure-python). Free."""
from __future__ import annotations

from core.integrations.base import Integration


def _to_deg(values, ref) -> float | None:
    try:
        d = float(values[0].num) / float(values[0].den)
        m = float(values[1].num) / float(values[1].den)
        s = float(values[2].num) / float(values[2].den)
        dec = d + m / 60.0 + s / 3600.0
        if ref in ("S", "W"):
            dec = -dec
        return round(dec, 6)
    except Exception:
        return None


class ExifTool(Integration):
    name = "EXIF Reader"
    pip_name = "exifread"
    module_name = "exifread"
    categories = {"image"}

    def run(self, query: str) -> list[dict]:
        import exifread
        from pathlib import Path

        path = query.strip().strip('"')
        if not path or not Path(path).exists():
            return []
        with open(path, "rb") as fh:
            tags = exifread.process_file(fh, details=False)
        if not tags:
            return [self._result("No EXIF metadata in image", status="not_found", confidence=0)]

        make = str(tags.get("Image Make", ""))
        model = str(tags.get("Image Model", ""))
        dt = str(tags.get("EXIF DateTimeOriginal", tags.get("Image DateTime", "")))
        results = []
        cam = " ".join(x for x in (make, model) if x).strip()
        results.append(self._result(
            f"Camera: {cam or 'unknown'}" + (f" · {dt}" if dt else ""),
            description=f"Make: {make or '—'} | Model: {model or '—'} | Taken: {dt or '—'}",
            verification="exif_metadata", confidence=80,
            extra={"make": make, "model": model, "datetime": dt}))

        lat = tags.get("GPS GPSLatitude")
        lon = tags.get("GPS GPSLongitude")
        if lat and lon:
            latd = _to_deg(lat.values, str(tags.get("GPS GPSLatitudeRef", "N")))
            lond = _to_deg(lon.values, str(tags.get("GPS GPSLongitudeRef", "E")))
            if latd is not None and lond is not None:
                results.append(self._result(
                    f"GPS location: {latd}, {lond}",
                    url=f"https://www.openstreetmap.org/?mlat={latd}&mlon={lond}#map=16/{latd}/{lond}",
                    description="GPS coordinates embedded in the image EXIF",
                    verification="exif_gps", confidence=95,
                    extra={"lat": latd, "lon": lond, "latitude": latd, "longitude": lond}))
        return results
