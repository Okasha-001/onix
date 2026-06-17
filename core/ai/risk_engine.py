"""
ONIX — Real Risk Engine
خوارزمية risk scoring مبنية على evidence حقيقية
بدلاً من الأرقام العشوائية
"""
import math
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RiskEvidence:
    """كل piece of evidence مع وزنها الحقيقي."""
    source: str
    evidence_type: str
    severity: str  # critical/high/medium/low
    confidence: float  # 0.0 - 1.0
    description: str
    raw_data: dict = field(default_factory=dict)


class RiskEngine:
    """
    خوارزمية risk scoring شفافة وقابلة للشرح.
    كل نقطة في الـ score لها سبب موثق.
    """

    # أوزان موثقة ومبررة
    SEVERITY_WEIGHTS = {
        "critical": 25.0,   # breach يحتوي passwords + PII
        "high":     15.0,   # breach email فقط أو account takeover
        "medium":    8.0,   # public exposure أو weak config
        "low":       3.0,   # digital footprint عادي
        "info":      1.0,   # مجرد presence
    }

    # عوامل تعديل
    MODIFIERS = {
        "voip_phone":        10.0,  # VOIP phone = خطر أعلى
        "disposable_email":  12.0,  # disposable email = مريب
        "tor_activity":      18.0,  # نشاط TOR = خطر عالي
        "dark_web_mention":  22.0,  # ذكر على dark web
        "multiple_breaches":  5.0,  # لكل breach إضافي بعد الأول
        "high_account_count": 0.5,  # لكل حساب إضافي بعد 10
        "cross_platform_match": 3.0, # تطابق معلومات cross-platform
    }

    def calculate(self, results: list[dict], breaches: list = None,
                  threat_classifications: list[dict] = None) -> dict:
        """
        حساب risk score مع explanation كامل.
        
        Returns:
            {
                "score": 0-100,
                "level": "critical|high|medium|low|info",
                "evidence": [...],       # كل عامل مع وزنه
                "explanation": "...",    # شرح بالعربي/الإنجليزي
                "confidence": 0.0-1.0,
            }
        """
        evidence_list = []
        raw_score = 0.0

        found_results = [r for r in results if r.get("status") == "found"]
        breaches = breaches or []

        # 1. Breach Analysis — الأهم
        for breach in breaches:
            severity = self._breach_severity(breach)
            weight = self.SEVERITY_WEIGHTS[severity]
            raw_score += weight
            evidence_list.append(RiskEvidence(
                source=breach.get("Name", "Unknown"),
                evidence_type="data_breach",
                severity=severity,
                confidence=0.95,  # Breach data = high confidence
                description=f"Found in breach: {breach.get('Name', 'Unknown')} "
                           f"({breach.get('BreachDate', 'unknown date')})",
                raw_data=breach,
            ))

        # Multiple breaches modifier
        if len(breaches) > 1:
            extra = (len(breaches) - 1) * self.MODIFIERS["multiple_breaches"]
            raw_score += extra
            evidence_list.append(RiskEvidence(
                source="Multiple Breaches",
                evidence_type="exposure_pattern",
                severity="medium",
                confidence=0.9,
                description=f"{len(breaches)} total breaches — pattern of repeated exposure",
            ))

        # 2. Account Analysis
        account_count = len(found_results)
        if account_count > 10:
            extra = (account_count - 10) * self.MODIFIERS["high_account_count"]
            raw_score += extra
            evidence_list.append(RiskEvidence(
                source="Account Discovery",
                evidence_type="digital_footprint",
                severity="low",
                confidence=0.8,
                description=f"High digital footprint: {account_count} accounts found",
            ))

        # 3. Special Indicators
        for r in found_results:
            extra = r.get("extra", {})
            if extra.get("is_voip"):
                raw_score += self.MODIFIERS["voip_phone"]
                evidence_list.append(RiskEvidence(
                    source=r.get("source", "Phone Analysis"),
                    evidence_type="voip_detected",
                    severity="medium",
                    confidence=0.85,
                    description="VOIP number detected — commonly used for anonymity",
                ))
            if extra.get("is_disposable"):
                raw_score += self.MODIFIERS["disposable_email"]
                evidence_list.append(RiskEvidence(
                    source=r.get("source", "Email Analysis"),
                    evidence_type="disposable_email",
                    severity="medium",
                    confidence=0.9,
                    description="Disposable email service detected",
                ))

        # 4. AI Threat Classifications
        if threat_classifications:
            high_threats = [t for t in threat_classifications
                          if t.get("threat_level") in ("critical", "high")
                          and t.get("confidence", 0) > 0.7]
            for threat in high_threats[:3]:  # أول 3 تهديدات عالية فقط
                weight = self.SEVERITY_WEIGHTS.get(threat["threat_level"], 5.0)
                weight *= threat.get("confidence", 0.5)  # تعديل بالـ confidence
                raw_score += weight
                evidence_list.append(RiskEvidence(
                    source="AI Threat Classifier",
                    evidence_type="semantic_threat",
                    severity=threat["threat_level"],
                    confidence=threat["confidence"],
                    description=f"AI-detected {threat['threat_level']} threat "
                               f"(confidence: {threat['confidence']:.0%})",
                ))

        # Normalize score to 0-100 using logistic function
        # يمنع القيم الزائدة وبيخلي الـ scaling طبيعي
        normalized = 100 * (1 - math.exp(-raw_score / 40))
        final_score = min(100, round(normalized, 1))

        level = self._score_to_level(final_score)
        total_confidence = self._aggregate_confidence(evidence_list)

        return {
            "score": final_score,
            "level": level,
            "raw_score": round(raw_score, 2),
            "evidence": [self._evidence_to_dict(e) for e in evidence_list],
            "evidence_count": len(evidence_list),
            "confidence": round(total_confidence, 4),
            "explanation": self._generate_explanation(level, evidence_list),
            "methodology": "logistic_normalization_v1",
        }

    def _breach_severity(self, breach: dict) -> str:
        data_classes = breach.get("DataClasses", [])
        if any(d in data_classes for d in ["Passwords", "Credit cards", "Bank accounts"]):
            return "critical"
        if any(d in data_classes for d in ["Email addresses", "Usernames", "Phone numbers"]):
            return "high"
        if data_classes:
            return "medium"
        return "low"

    def _score_to_level(self, score: float) -> str:
        if score >= 75:
            return "critical"
        if score >= 50:
            return "high"
        if score >= 25:
            return "medium"
        if score >= 10:
            return "low"
        return "info"

    def _aggregate_confidence(self, evidence_list: list) -> float:
        if not evidence_list:
            return 0.5
        return sum(e.confidence for e in evidence_list) / len(evidence_list)

    def _evidence_to_dict(self, e: RiskEvidence) -> dict:
        return {
            "source": e.source,
            "type": e.evidence_type,
            "severity": e.severity,
            "confidence": e.confidence,
            "description": e.description,
        }

    def _generate_explanation(self, level: str, evidence_list: list) -> str:
        if not evidence_list:
            return "No significant risk indicators found."
        top_evidence = sorted(evidence_list, key=lambda e: e.confidence, reverse=True)[:3]
        reasons = [e.description for e in top_evidence]
        return f"Risk level '{level}' based on: " + "; ".join(reasons)
