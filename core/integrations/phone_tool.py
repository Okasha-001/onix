"""Phone parsing via google libphonenumber (phonenumbers) — offline, free."""
from __future__ import annotations

from core.integrations.base import Integration


class PhoneNumbersTool(Integration):
    name = "libphonenumber"
    pip_name = "phonenumbers"
    module_name = "phonenumbers"
    categories = {"phone"}

    def run(self, query: str) -> list[dict]:
        import phonenumbers
        from phonenumbers import carrier, geocoder, timezone, number_type, PhoneNumberType

        raw = query.strip()
        # Try as-is, then with a leading + if it looks international.
        parsed = None
        for candidate in (raw, "+" + raw.lstrip("+")):
            try:
                parsed = phonenumbers.parse(candidate, None)
                if phonenumbers.is_possible_number(parsed):
                    break
            except Exception:
                parsed = None
        if parsed is None:
            # Fall back to Egypt region parsing for local numbers.
            try:
                parsed = phonenumbers.parse(raw, "EG")
            except Exception:
                return [self._result("Could not parse phone number", status="not_found", confidence=0)]

        valid = phonenumbers.is_valid_number(parsed)
        region = geocoder.description_for_number(parsed, "en") or "Unknown"
        car = carrier.name_for_number(parsed, "en") or "Unknown"
        tzs = ", ".join(timezone.time_zones_for_number(parsed)) or "Unknown"
        type_map = {
            PhoneNumberType.MOBILE: "Mobile", PhoneNumberType.FIXED_LINE: "Fixed line",
            PhoneNumberType.FIXED_LINE_OR_MOBILE: "Fixed/Mobile", PhoneNumberType.VOIP: "VoIP",
            PhoneNumberType.TOLL_FREE: "Toll-free", PhoneNumberType.PREMIUM_RATE: "Premium",
        }
        line = type_map.get(number_type(parsed), "Unknown")
        e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)

        return [self._result(
            f"{e164} — {car} ({line})",
            status="found" if valid else "candidate",
            description=(f"Valid: {valid} | Region: {region} | Carrier: {car} | "
                        f"Type: {line} | Timezones: {tzs} | Intl: {intl}"),
            url="", confidence=92 if valid else 40,
            verification="phone_parsed",
            extra={"e164": e164, "region": region, "carrier": car, "line_type": line,
                   "valid": valid, "timezones": tzs},
        )]
