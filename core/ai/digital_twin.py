"""
Digital Twin — compatibility layer; canonical implementation in intelligence module.
"""
from core.intelligence.digital_twin import DigitalTwin

__all__ = ["DigitalTwin"]


def build_profile(target_id: str, events: list[dict]) -> dict:
    """Legacy API used by tests — maps events to OSINT results shape."""
    results = []
    for event in events:
        results.append({
            "status": "found",
            "title": event.get("title", ""),
            "description": event.get("description", ""),
            "source": event.get("source", "event"),
            "timestamp": event.get("timestamp"),
            "location": event.get("location"),
            "sentiment": event.get("sentiment"),
        })
    twin = DigitalTwin().build_twin(target_id, results)
    twin["behavioral_traits"] = twin.get("behavior", {})
    if events:
        twin["timeline_reconstructed"] = sorted(events, key=lambda x: x.get("timestamp", ""))
    return twin
