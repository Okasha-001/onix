"""
ONIX — Phone Engine
===================
Authoritative phone parse via Google libphonenumber (offline, keyless) plus a
keyless web-mention lookup. NumVerify runs only if the operator supplies their
own key; with no key it stays silent (ONIX never advertises paid trials). The
rich keyless layer — Egyptian-operator intel, account discovery (Ignorant),
web mentions and an OSINT footprint — is added by FreeSourceAggregator's
``phone`` route, so phone is a first-class, fully keyless search type.
"""
import logging
import asyncio
from typing import List, Dict, Any

import httpx
try:
    import phonenumbers
    from phonenumbers import geocoder, carrier, timezone
    HAS_PHONENUMBERS = True
except ImportError:
    HAS_PHONENUMBERS = False

logger = logging.getLogger(__name__)


class PhoneEngine:
    """OSINT engine for phone number investigation."""

    def __init__(self, api_keys: dict = None):
        self.api_keys = api_keys or {}

    def analyze(self, phone: str, callback=None) -> List[Dict]:
        results = []

        # 1. Local analysis (phonenumbers library — no API needed)
        if HAS_PHONENUMBERS:
            results.extend(self._local_analysis(phone))
        else:
            results.append({
                "source": "Phone Parser",
                "status": "error",
                "title": "phonenumbers library not installed",
                "description": "Run: pip install phonenumbers",
            })

        # 2. NumVerify (optional API key)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            async_results = loop.run_until_complete(self._async_checks(phone))
            results.extend(async_results)
        finally:
            loop.close()

        for i, r in enumerate(results):
            if callback:
                callback(r, i + 1, len(results))

        return results

    def _local_analysis(self, phone: str) -> List[Dict]:
        """Parse phone with phonenumbers library — no API needed."""
        results = []

        try:
            parsed = phonenumbers.parse(phone, None)
        except Exception:
            try:
                parsed = phonenumbers.parse(phone, "US")
            except Exception as e:
                return [{
                    "source": "Phone Parser",
                    "status": "error",
                    "title": "Invalid phone number",
                    "description": f"Could not parse: {str(e)}",
                }]

        is_valid = phonenumbers.is_valid_number(parsed)
        is_possible = phonenumbers.is_possible_number(parsed)

        country = geocoder.description_for_number(parsed, "en")
        carrier_name = carrier.name_for_number(parsed, "en")
        timezones = list(timezone.time_zones_for_number(parsed))

        number_type_map = {
            0: "Fixed Line", 1: "Mobile", 2: "Fixed Line or Mobile",
            3: "Toll Free", 4: "Premium Rate", 6: "VOIP",
            7: "Personal Number", 8: "Pager", 28: "Unknown",
        }
        num_type = phonenumbers.number_type(parsed)
        type_name = number_type_map.get(num_type, "Unknown")

        formatted_e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        formatted_intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)

        results.append({
            "source": "Phone Analysis (phonenumbers)",
            "url": "",
            "status": "found" if is_valid else "warning",
            "title": f"{chr(10003) if is_valid else chr(9888)} Valid — {type_name}: {formatted_intl}",
            "description": f"Country: {country} | Carrier: {carrier_name or 'Unknown'} | Type: {type_name} | Timezone: {', '.join(timezones[:2])} | E164: {formatted_e164}",
            "response_time": "instant",
            "data": {
                "formatted_e164": formatted_e164,
                "formatted_intl": formatted_intl,
                "country": country,
                "carrier": carrier_name,
                "type": type_name,
                "valid": is_valid,
                "possible": is_possible,
                "country_code": parsed.country_code,
                "national_number": parsed.national_number,
                "timezones": timezones,
            }
        })

        return results

    async def _async_checks(self, phone: str) -> List[Dict]:
        results = []
        async with httpx.AsyncClient(timeout=10) as client:
            tasks = [
                self._numverify(client, phone),
                self._truecaller_check(client, phone),
            ]
            gathered = await asyncio.gather(*tasks, return_exceptions=True)
            for r in gathered:
                if isinstance(r, dict) and r:
                    results.append(r)
        return results

    async def _numverify(self, client, phone: str) -> Dict:
        """NumVerify API — carrier, line type, location."""
        api_key = self.api_keys.get("numverify", "")
        if not api_key:
            # Keyless by default: stay silent rather than advertise a paid trial.
            return {}

        try:
            clean = phone.replace("+", "").replace(" ", "").replace("-", "")
            resp = await client.get(
                f"http://apilayer.net/api/validate",
                params={"access_key": api_key, "number": clean, "format": 1}
            )
            if resp.status_code == 200:
                d = resp.json()
                if d.get("valid"):
                    return {
                        "source": "NumVerify",
                        "status": "found",
                        "title": f"Carrier: {d.get('carrier', '?')} | Line: {d.get('line_type', '?')}",
                        "description": f"Country: {d.get('country_name', '?')} | Location: {d.get('location', '?')} | Carrier: {d.get('carrier', '?')} | Type: {d.get('line_type', '?')}",
                        "data": d,
                    }
            return {}
        except Exception as e:
            return {"source": "NumVerify", "status": "error", "title": "Error", "description": str(e)}

    async def _truecaller_check(self, client, phone: str) -> Dict:
        """Check if phone appears in public directories."""
        try:
            clean_phone = phone.replace("+", "").replace(" ", "")
            url = f"https://html.duckduckgo.com/html/?q={phone}+OR+{clean_phone}+phone"
            resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})

            if resp.status_code == 200:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "lxml")
                results_found = []
                for elem in soup.select(".result__snippet")[:3]:
                    text = elem.get_text(strip=True)
                    if phone.replace("+", "") in text.replace(" ", "").replace("-", ""):
                        results_found.append(text[:150])

                if results_found:
                    return {
                        "source": "Web Mentions",
                        "url": "",
                        "status": "found",
                        "title": f"Found {len(results_found)} web mentions",
                        "description": " | ".join(results_found[:2]),
                        "response_time": "OK",
                    }
            return {}
        except Exception:
            return {}
