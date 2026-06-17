"""
ONIX — Data Correlator
Cross-reference data from multiple sources: entity resolution, graph correlation, pivot suggestions
"""
import re
from collections import Counter, defaultdict


class DataCorrelator:
    """Correlate data across sources and discover hidden links."""

    def correlate(self, results: list[dict], entities: list[dict] = None) -> dict:
        """Run all correlation analysis."""
        found = [r for r in results if r.get("status") == "found"]
        return {
            "entity_resolution": self._entity_resolution(found, entities or []),
            "cross_references": self._cross_references(found),
            "identity_links": self._identity_links(found),
            "pivot_suggestions": self._pivot_suggestions(found, entities or []),
            "confidence_scores": self._confidence_scores(found),
            "relationship_graph": self._build_relationships(found, entities or []),
        }

    def _entity_resolution(self, results: list, entities: list) -> list:
        """Merge entities that likely refer to the same thing."""
        resolved = []
        # Group names by similarity
        name_groups = defaultdict(list)
        for r in results:
            extra = r.get("extra", {})
            name = extra.get("display_name", "")
            if name:
                # Normalize
                key = re.sub(r'[^a-z]', '', name.lower())
                name_groups[key].append({
                    "name": name, "source": r.get("source", ""),
                    "url": r.get("url", ""),
                })
        for key, group in name_groups.items():
            if len(group) > 1:
                resolved.append({
                    "base": key,
                    "matches": group,
                    "confidence": min(1.0, 0.5 + len(group) * 0.15),
                    "type": "same_person",
                })
        return resolved

    def _cross_references(self, results: list) -> list:
        """Find explicit cross-references between platforms."""
        refs = []
        for r in results:
            extra = r.get("extra", {})
            source = r.get("source", "")
            # Check for linked accounts
            if extra.get("twitter"):
                refs.append({
                    "from": source, "to": "Twitter/X",
                    "link": extra["twitter"], "type": "linked_account",
                })
            if extra.get("github"):
                refs.append({
                    "from": source, "to": "GitHub",
                    "link": extra["github"], "type": "linked_account",
                })
            if extra.get("email"):
                refs.append({
                    "from": source, "to": "Email",
                    "link": extra["email"], "type": "email_link",
                })
            if extra.get("blog") or extra.get("website"):
                refs.append({
                    "from": source, "to": "Website",
                    "link": extra.get("blog") or extra.get("website"),
                    "type": "website_link",
                })
        return refs

    def _identity_links(self, results: list) -> dict:
        """Score how confident we are that all results belong to the same person."""
        if not results:
            return {"score": 0, "evidence": []}
        evidence = []
        score_parts = []
        # Same display name across platforms
        names = Counter()
        for r in results:
            name = r.get("extra", {}).get("display_name", "")
            if name:
                names[name.lower()] += 1
        for name, count in names.most_common(3):
            if count > 1:
                evidence.append(f"Name '{name}' appears on {count} platforms")
                score_parts.append(min(0.3, count * 0.1))
        # Same location
        locations = Counter()
        for r in results:
            loc = r.get("extra", {}).get("location", "")
            if loc:
                locations[loc.lower()] += 1
        for loc, count in locations.most_common(2):
            if count > 1:
                evidence.append(f"Location '{loc}' on {count} platforms")
                score_parts.append(0.2)
        # Same email
        emails = Counter()
        for r in results:
            email = r.get("extra", {}).get("email", "")
            if email:
                emails[email.lower()] += 1
        for email, count in emails.most_common(1):
            if count > 1:
                evidence.append(f"Email '{email}' linked to {count} platforms")
                score_parts.append(0.3)
        total_score = min(1.0, sum(score_parts))
        return {"score": round(total_score, 2), "evidence": evidence}

    def _pivot_suggestions(self, results: list, entities: list) -> list:
        """Suggest next investigation steps based on discovered data."""
        suggestions = []
        for r in results:
            extra = r.get("extra", {})
            # Email found → suggest email search
            if extra.get("email"):
                suggestions.append({
                    "type": "email", "query": extra["email"],
                    "reason": f"Email found on {r.get('source', '')}",
                    "priority": "high",
                })
            # Twitter linked → suggest username search
            if extra.get("twitter"):
                suggestions.append({
                    "type": "username", "query": extra["twitter"],
                    "reason": f"Twitter linked from {r.get('source', '')}",
                    "priority": "medium",
                })
            # Website found → suggest domain search
            website = extra.get("blog") or extra.get("website")
            if website and website.startswith("http"):
                from urllib.parse import urlparse
                domain = urlparse(website).netloc
                if domain:
                    suggestions.append({
                        "type": "domain", "query": domain,
                        "reason": f"Website linked from {r.get('source', '')}",
                        "priority": "medium",
                    })
        # Deduplicate
        seen = set()
        unique = []
        for s in suggestions:
            key = f"{s['type']}:{s['query']}"
            if key not in seen:
                seen.add(key)
                unique.append(s)
        return unique[:10]

    def _confidence_scores(self, results: list) -> dict:
        """Calculate confidence in each data point."""
        if not results:
            return {"overall": 0}
        scores = {}
        # More sources confirming = higher confidence
        data_points = defaultdict(list)
        for r in results:
            extra = r.get("extra", {})
            for key, val in extra.items():
                if val and key in ("display_name", "location", "bio", "email"):
                    data_points[key].append((str(val), r.get("source", "")))
        for key, values in data_points.items():
            unique_vals = len(set(v[0].lower() for v in values))
            total = len(values)
            consistency = 1.0 - (unique_vals - 1) * 0.2 if unique_vals > 0 else 0
            scores[key] = max(0, min(1.0, round(consistency, 2)))
        scores["overall"] = round(sum(scores.values()) / len(scores), 2) if scores else 0
        return scores

    def _build_relationships(self, results: list, entities: list) -> dict:
        """Build a relationship map for graph rendering."""
        nodes = []
        edges = []
        seen_nodes = set()
        # Central node (the query target)
        node_id = "target"
        nodes.append({"id": node_id, "label": "Target", "type": "person"})
        seen_nodes.add(node_id)
        for r in results:
            source = r.get("source", "").replace(" Profile", "")
            if source and source not in seen_nodes:
                nodes.append({"id": source, "label": source, "type": "platform"})
                seen_nodes.add(source)
                edges.append({"from": "target", "to": source, "relation": "has_account"})
            # Add linked entities
            extra = r.get("extra", {})
            loc = extra.get("location")
            if loc and loc not in seen_nodes:
                nodes.append({"id": loc, "label": loc, "type": "location"})
                seen_nodes.add(loc)
                edges.append({"from": source or "target", "to": loc, "relation": "located_in"})
        return {"nodes": nodes, "edges": edges}
