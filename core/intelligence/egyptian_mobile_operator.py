"""
ONIX — Localized Egyptian Mobile Operator Predictor
=====================================================
Analyzes Egyptian mobile number prefixes locally to identify the corresponding carrier
(Vodafone, Orange, Etisalat, WE). Aids in drafting official warrant targets.
"""
import re
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class EgyptianMobileOperator:
    """Predicts telecom operators for Egyptian mobile numbers without remote database checks."""

    # Standard prefix mappings after international (+20) or national (0) codes
    OPERATOR_MAPS = {
        "10": {"operator": "Vodafone Egypt", "logo": "🔴 Vodafone", "color": "#ef4444"},
        "11": {"operator": "Etisalat Egypt", "logo": "🟢 Etisalat", "color": "#22c55e"},
        "12": {"operator": "Orange Egypt", "logo": "🟠 Orange", "color": "#f97316"},
        "15": {"operator": "WE (Telecom Egypt)", "logo": "🟣 WE", "color": "#a855f7"}
    }

    @staticmethod
    def identify_operator(phone: str) -> Dict[str, Any]:
        """
        Parses an Egyptian mobile number to predict its carrier operator.
        
        Args:
            phone: Phone number string (e.g. '+201012345678', '01123456789')
            
        Returns:
            Dict containing match status, operator name, branding elements, and warrant notes.
        """
        result = {
            "is_egyptian": False,
            "operator": "Unknown Operator",
            "logo": "❓ Unknown",
            "color": "#94a3b8",
            "prefix": "",
            "warrant_target_entity": "Unknown Operator Legal Affairs Office"
        }
        if not phone:
            return result

        # Clean number of symbols
        cleaned = re.sub(r"[^\d]", "", phone)

        # Egyptian Phone patterns:
        # 1. International: 20 1X XXXXXXXX (12 digits)
        # 2. National: 0 1X XXXXXXXX (11 digits)
        is_eg = False
        prefix = ""
        
        if cleaned.startswith("20") and len(cleaned) == 12:
            is_eg = True
            prefix = cleaned[2:4]
        elif cleaned.startswith("0") and len(cleaned) == 11:
            is_eg = True
            prefix = cleaned[1:3]
        elif len(cleaned) == 10 and cleaned.startswith("1"):
            is_eg = True
            prefix = cleaned[0:2]

        if is_eg:
            result["is_egyptian"] = True
            result["prefix"] = prefix
            if prefix in EgyptianMobileOperator.OPERATOR_MAPS:
                info = EgyptianMobileOperator.OPERATOR_MAPS[prefix]
                result["operator"] = info["operator"]
                result["logo"] = info["logo"]
                result["color"] = info["color"]
                result["warrant_target_entity"] = f"{info['operator']} Legal & Judicial Cooperation Office"
            else:
                result["operator"] = "Unknown Egyptian Provider"

        return result
