"""
ONIX — NER Engine (Upgraded)
Named Entity Recognition with spaCy (en_core_web_md) + custom patterns
for usernames, IPs, phone numbers, hashes, crypto addresses
"""
import re


class NEREngine:
    """Enhanced Named Entity Recognition with custom patterns."""

    # Custom regex patterns for OSINT entities
    CUSTOM_PATTERNS = {
        "USERNAME": r'@([a-zA-Z0-9_]{2,30})',
        "HASHTAG": r'#([a-zA-Z0-9_]{2,50})',
        "IP_ADDRESS": r'\b(?:\d{1,3}\.){3}\d{1,3}\b',
        "IPV6": r'(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}',
        "EMAIL": r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
        "PHONE": r'(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}',
        "URL": r'https?://[^\s<>\"\']+',
        "MD5_HASH": r'\b[a-f0-9]{32}\b',
        "SHA1_HASH": r'\b[a-f0-9]{40}\b',
        "SHA256_HASH": r'\b[a-f0-9]{64}\b',
        "BTC_ADDRESS": r'\b(?:1|3)[a-km-zA-HJ-NP-Z1-9]{25,34}\b',
        "ETH_ADDRESS": r'\b0x[0-9a-fA-F]{40}\b',
        "CVE": r'CVE-\d{4}-\d{4,7}',
        "CREDIT_CARD": r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b',
        "SSN": r'\b\d{3}-\d{2}-\d{4}\b',
        "MAC_ADDRESS": r'(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}',
    }

    CATEGORY_MAP = {
        "PERSON": "person", "ORG": "organization", "GPE": "location",
        "LOC": "location", "FAC": "location", "NORP": "group",
        "PRODUCT": "product", "EVENT": "event", "DATE": "date",
        "TIME": "time", "MONEY": "money", "QUANTITY": "quantity",
        "WORK_OF_ART": "work", "LAW": "law", "LANGUAGE": "language",
        "USERNAME": "username", "HASHTAG": "hashtag",
        "IP_ADDRESS": "ip_address", "IPV6": "ip_address",
        "EMAIL": "email", "PHONE": "phone", "URL": "url",
        "MD5_HASH": "hash", "SHA1_HASH": "hash", "SHA256_HASH": "hash",
        "BTC_ADDRESS": "crypto", "ETH_ADDRESS": "crypto",
        "CVE": "vulnerability", "CREDIT_CARD": "pii", "SSN": "pii",
        "MAC_ADDRESS": "network",
    }

    def __init__(self):
        self._nlp = None
        self._model_name = "en_core_web_md"  # Upgraded from sm to md

    def _load_model(self):
        if self._nlp is None:
            try:
                import spacy
                try:
                    self._nlp = spacy.load(self._model_name)
                except OSError:
                    # Fallback to smaller model
                    try:
                        self._nlp = spacy.load("en_core_web_sm")
                    except OSError:
                        self._nlp = None
            except ImportError:
                self._nlp = None

    def extract(self, text: str) -> list[dict]:
        """Extract named entities from text using spaCy + custom patterns."""
        if not text:
            return []

        entities = []
        seen = set()

        # 1. Custom pattern extraction (always works, no deps needed)
        for pattern_name, pattern in self.CUSTOM_PATTERNS.items():
            for match in re.finditer(pattern, text):
                entity_text = match.group(0)
                if entity_text not in seen and len(entity_text) > 2:
                    seen.add(entity_text)
                    category = self.CATEGORY_MAP.get(pattern_name, "other")
                    entities.append({
                        "text": entity_text,
                        "label": pattern_name,
                        "category": category,
                        "start": match.start(),
                        "end": match.end(),
                        "confidence": 0.95,
                        "source": "pattern",
                    })

        # 2. spaCy NER extraction
        self._load_model()
        if self._nlp:
            try:
                doc = self._nlp(text[:100000])  # Limit text size
                for ent in doc.ents:
                    if ent.text not in seen and len(ent.text.strip()) > 1:
                        seen.add(ent.text)
                        category = self.CATEGORY_MAP.get(ent.label_, "other")
                        entities.append({
                            "text": ent.text,
                            "label": ent.label_,
                            "category": category,
                            "start": ent.start_char,
                            "end": ent.end_char,
                            "confidence": 0.8,
                            "source": "spacy",
                        })
            except Exception:
                pass

        # 3. Entity resolution — merge similar entities
        entities = self._resolve_entities(entities)

        # Sort by confidence then by position
        entities.sort(key=lambda e: (-e.get("confidence", 0), e.get("start", 0)))

        return entities

    def _resolve_entities(self, entities: list) -> list:
        """Merge entities that are likely the same."""
        resolved = []
        text_map = {}
        for e in entities:
            key = e["text"].lower().strip()
            if key in text_map:
                # Keep the one with higher confidence
                existing = text_map[key]
                if e.get("confidence", 0) > existing.get("confidence", 0):
                    text_map[key] = e
            else:
                text_map[key] = e
        resolved = list(text_map.values())
        return resolved

    def extract_people(self, entities: list) -> list:
        """Extract person entities."""
        return [e["text"] for e in entities if e.get("category") == "person"]

    def extract_locations(self, entities: list) -> list:
        """Extract location entities."""
        return [e["text"] for e in entities if e.get("category") == "location"]

    def extract_organizations(self, entities: list) -> list:
        """Extract organization entities."""
        return [e["text"] for e in entities if e.get("category") == "organization"]

    def extract_pii(self, entities: list) -> list:
        """Extract PII entities (emails, phones, SSNs, credit cards)."""
        pii_cats = {"email", "phone", "pii"}
        return [e for e in entities if e.get("category") in pii_cats]
