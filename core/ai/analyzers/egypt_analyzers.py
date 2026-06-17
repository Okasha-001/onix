"""Egypt-focused intelligence models (pure, offline)."""
from __future__ import annotations

import re

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text

# Mobile operator by prefix (post-2021 portability means this is indicative).
_MOBILE_OPERATOR = {
    "010": "Vodafone Egypt", "011": "Etisalat Egypt",
    "012": "Orange Egypt", "015": "WE (Telecom Egypt)",
}

# Landline area code -> governorate (leading 0 + code).
_LANDLINE_GOV = {
    "2": "Cairo / Giza", "3": "Alexandria", "13": "Qalyubia", "40": "Gharbia",
    "45": "Beheira", "46": "Marsa Matrouh", "47": "Kafr El Sheikh", "48": "Monufia",
    "50": "Dakahlia", "55": "Sharqia", "57": "Damietta", "62": "Port Said",
    "64": "Ismailia", "66": "Suez", "68": "North Sinai", "69": "South Sinai",
    "82": "Beni Suef / Fayoum", "84": "Fayoum", "86": "Minya", "88": "Asyut",
    "92": "Luxor / Qena", "93": "Sohag", "95": "Luxor", "96": "Aswan", "97": "Aswan",
}


class EgyptianPhoneAnalyzer(BaseAnalyzer):
    id = "egypt_phone"
    task = "phone"
    name_en = "Egyptian Phone Analyzer"
    name_ar = "محلل الأرقام المصرية"
    category = "contact"

    _MOBILE = re.compile(r"(?:\+?20|0)?(1[0125]\d{8})")
    _LANDLINE = re.compile(r"0(\d{1,2})\d{6,8}")

    def analyze(self, payload) -> dict:
        raw = re.sub(r"[\s\-()]", "", _text(payload))
        m = self._MOBILE.search(raw)
        if m:
            local = "0" + m.group(1)
            operator = _MOBILE_OPERATOR.get(local[:3], "Unknown")
            return self._result(
                f"Egyptian mobile ({operator})",
                f"Number: {local} | Operator: {operator} | E.164: +2{local}",
                {"kind": "mobile", "number": local, "operator": operator,
                 "e164": f"+2{local}", "valid": True},
            )
        lm = self._LANDLINE.match(raw)
        if lm:
            for code_len in (2, 1):
                code = raw[1:1 + code_len]
                if code in _LANDLINE_GOV:
                    return self._result(
                        f"Egyptian landline ({_LANDLINE_GOV[code]})",
                        f"Area code 0{code} → {_LANDLINE_GOV[code]}",
                        {"kind": "landline", "area_code": "0" + code,
                         "governorate": _LANDLINE_GOV[code]},
                    )
        return self._result("Not an Egyptian number", f"'{_text(payload)[:24]}' not recognized.",
                            {"valid": False}, status="not_found")


ANALYZERS = [
    EgyptianPhoneAnalyzer,
]
