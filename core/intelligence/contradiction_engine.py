"""
ONIX — Spatio-Temporal Contradiction Engine
===========================================
Analyzes geocoded evidence cards within a case to discover physical impossibilities.
Specifically: sorts location entries chronologically, calculates the required travel
speed (distance / time difference) between successive points, and flags warnings if
the speed exceeds human capabilities (e.g., flight velocity limits, or being in 
two different places at once).
"""
import math
import logging
from datetime import datetime
from typing import List, Dict, Any

from core.db.repository import Repository
from core.schema.base_entity import InvestigationEvent

logger = logging.getLogger(__name__)

class SpatioTemporalContradictionEngine:
    """Analyzes geocoded evidence chronologically for physical travel speed anomalies."""

    def __init__(self, case_id: int):
        self.case_id = case_id
        self.repo = Repository()

    def analyze(self) -> List[Dict[str, Any]]:
        """
        Scan all geocoded evidence cards for this case and find contradictions.
        
        Returns:
            List of contradiction alerts/details discovered.
        """
        alerts = []
        try:
            # 1. Fetch all evidence cards for this case
            cards = self.repo.get_evidence_cards(case_id=self.case_id)
            if not cards:
                return alerts

            # 2. Extract entries with timestamps and coordinates
            locations = []
            for card in cards:
                # Raw data or card fields might contain coordinates
                lat, lng, timestamp = None, None, None
                
                # Check directly on the card
                if card.get("evidence_type") == "location" or card.get("category") == "location":
                    raw = card.get("raw_data") or {}
                    lat = raw.get("latitude") or raw.get("lat") or card.get("latitude")
                    lng = raw.get("longitude") or raw.get("lng") or card.get("longitude")
                else:
                    # Parse raw_data if coordinates are embedded
                    raw = card.get("raw_data") or {}
                    if isinstance(raw, dict):
                        lat = raw.get("latitude") or raw.get("lat")
                        lng = raw.get("longitude") or raw.get("lng")

                # Parse timestamp
                t_str = card.get("created_at")
                if isinstance(t_str, str):
                    try:
                        timestamp = datetime.fromisoformat(t_str.replace("Z", "+00:00"))
                    except Exception:
                        pass
                elif isinstance(t_str, datetime):
                    timestamp = t_str

                if lat is not None and lng is not None and timestamp:
                    locations.append({
                        "uuid": card["uuid"],
                        "title": card["title"],
                        "lat": float(lat),
                        "lng": float(lng),
                        "timestamp": timestamp,
                        "platform": card.get("source_platform", "Unknown")
                    })

            # 3. Sort chronologically
            locations.sort(key=lambda x: x["timestamp"])
            if len(locations) < 2:
                return alerts

            # 4. Compare consecutive points
            for i in range(len(locations) - 1):
                p1 = locations[i]
                p2 = locations[i+1]
                
                # Calculate distance in km
                dist = self._haversine(p1["lat"], p1["lng"], p2["lat"], p2["lng"])
                
                # Calculate time difference in hours
                time_diff = (p2["timestamp"] - p1["timestamp"]).total_seconds() / 3600.0
                
                if time_diff <= 0:
                    # Same time or backwards but different places -> physical impossibility
                    if dist > 0.5:
                        alert = {
                            "type": "simultaneous_presence",
                            "severity": "high",
                            "p1": p1,
                            "p2": p2,
                            "distance_km": round(dist, 2),
                            "time_diff_hours": 0.0,
                            "msg": (
                                f"Simultaneous presence contradiction: Target detected at '{p1['title']}' "
                                f"and '{p2['title']}' at virtually the same time, separated by {dist:.2f} km. "
                                "Possible multiple accounts or proxy/VPN usage."
                            )
                        }
                        alerts.append(alert)
                        self._log_contradiction(alert)
                    continue

                # Compute required travel speed in km/h
                speed = dist / time_diff
                
                # Realistic upper bound for human travel: 900 km/h (jet flight speed)
                # If distance > 10 km and speed > 900 km/h, flag as contradiction
                if dist > 10.0 and speed > 900.0:
                    alert = {
                        "type": "impossible_velocity",
                        "severity": "medium" if speed < 3000.0 else "high",
                        "p1": p1,
                        "p2": p2,
                        "distance_km": round(dist, 2),
                        "time_diff_hours": round(time_diff, 4),
                        "required_speed_kmh": round(speed, 2),
                        "msg": (
                            f"Travel velocity contradiction: Travel between '{p1['title']}' ({p1['platform']}) "
                            f"and '{p2['title']}' ({p2['platform']}) requires a speed of {speed:.2f} km/h "
                            f"over a distance of {dist:.2f} km in just {time_diff * 60:.1f} minutes. "
                            "This exceeds realistic physical travel limits."
                        )
                    }
                    alerts.append(alert)
                    self._log_contradiction(alert)

        except Exception as e:
            logger.exception("Error in SpatioTemporalContradictionEngine: %s", e)

        return alerts

    def _haversine(self, lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        """Haversine formula to compute great-circle distance in kilometers."""
        # Radius of the Earth in km
        R = 6371.0
        
        d_lat = math.radians(lat2 - lat1)
        d_lng = math.radians(lng2 - lng1)
        
        a = (math.sin(d_lat / 2) ** 2 +
             math.cos(math.radians(lat1)) *
             math.cos(math.radians(lat2)) *
             math.sin(d_lng / 2) ** 2)
             
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return R * c

    def _log_contradiction(self, alert: dict):
        """Persist contradiction as a case event and database audit log."""
        try:
            self.repo.log_investigation_event(
                case_id=self.case_id,
                action="contradiction_detected",
                details=alert["msg"],
                metadata={"alert_type": alert["type"], "severity": alert["severity"]}
            )
            logger.warning("Spatiotemporal Contradiction: %s", alert["msg"])
        except Exception as e:
            logger.error("Failed to log contradiction to database: %s", e)
