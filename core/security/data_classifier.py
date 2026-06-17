"""
ONIX — Data Classifier
Scans intelligence data and classifies it based on PII and sensitivity.
"""
import re

class DataClassifier:
    """Detects and classifies sensitive information in intelligence data."""

    PII_PATTERNS = {
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "email": r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
        "phone": r"(?:\+\d{1,3}\s?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{4}",
        "egypt_national_id": r"\b[23]\d{13}\b",
        "credit_card": r"\b(?:\d[ -]*?){13,16}\b",
        "bitcoin_addr": r"\b(?:1|3)[1-9A-HJ-NP-Za-km-z]{25,34}\b",
        "ip_addr": r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b"
    }

    def classify_text(self, text: str) -> dict:
        """Finds PII patterns in text."""
        findings = {}
        if not text:
            return findings
            
        for pii_type, pattern in self.PII_PATTERNS.items():
            matches = list(set(re.findall(pattern, text)))
            if matches:
                findings[pii_type] = matches
                
        return findings

    def get_sensitivity_level(self, findings: dict) -> str:
        """Determine sensitivity classification based on findings."""
        if "ssn" in findings or "credit_card" in findings:
            return "Critical"
        if "phone" in findings or "email" in findings or "bitcoin_addr" in findings:
            return "Confidential"
        if "ip_addr" in findings:
            return "Internal"
        return "Public"
        
    def redact(self, text: str, preserve_types: list = None) -> str:
        """Redact sensitive PII from text."""
        if not text: return ""
        preserve_types = preserve_types or []
        
        redacted = text
        for pii_type, pattern in self.PII_PATTERNS.items():
            if pii_type not in preserve_types:
                redacted = re.sub(pattern, f"[{pii_type.upper()}_REDACTED]", redacted)
        return redacted
