"""
ONIX — Phone Intelligence Analyzer
Comprehensive phone number analysis:
  phonenumbers lib, NumVerify, Google correlation, VOIP detection
"""
import time
import re
import random
import httpx
from core.config.settings import USER_AGENTS


class PhoneAnalyzer:
    """Full phone number intelligence gathering."""

    # Common VOIP providers
    VOIP_CARRIERS = {
        "google", "skype", "vonage", "ringcentral", "twilio", "bandwidth",
        "plivo", "nexmo", "textfree", "textnow", "grasshopper", "magicjack",
    }

    def analyze(self, phone: str, callback=None) -> list[dict]:
        phone = phone.strip().replace(" ", "").replace("-", "")
        results = []
        steps = [
            ("Phone Validation", self._validate),
            ("Carrier Lookup", self._carrier_lookup),
            ("VOIP Detection", self._voip_detection),
            ("Timezone Detection", self._timezone),
            ("Social Media Links", self._social_media_links),
            ("WhatsApp Check", self._whatsapp_check),
            ("Public Web Search Link", self._google_search),
        ]
        for i, (name, func) in enumerate(steps):
            if callback:
                callback(None, i + 1, len(steps))
            try:
                result = func(phone)
                if result:
                    if isinstance(result, list):
                        results.extend(result)
                    else:
                        results.append(result)
            except Exception as e:
                results.append({
                    "source": name, "url": "", "status": "error",
                    "title": f"Error: {name}", "error": str(e), "response_time": "error",
                })
        return results

    def _validate(self, phone: str) -> dict:
        """Validate phone number using phonenumbers library."""
        try:
            import phonenumbers
            # Try parsing with different assumptions
            parsed = None
            for region in [None, "US", "GB", "DE", "EG", "SA", "AE", "IN"]:
                try:
                    parsed = phonenumbers.parse(phone, region)
                    if phonenumbers.is_valid_number(parsed):
                        break
                except Exception:
                    continue

            if parsed and phonenumbers.is_valid_number(parsed):
                from phonenumbers import geocoder, carrier, timezone as tz_module
                country = geocoder.description_for_number(parsed, "en")
                carr = carrier.name_for_number(parsed, "en")
                timezones = tz_module.time_zones_for_number(parsed)
                number_type_map = {
                    0: "Fixed Line", 1: "Mobile", 2: "Fixed/Mobile",
                    3: "Toll Free", 4: "Premium Rate", 5: "Shared Cost",
                    6: "VOIP", 7: "Personal Number", 8: "Pager",
                    9: "UAN", 10: "Voicemail",
                }
                ntype = phonenumbers.number_type(parsed)
                type_str = number_type_map.get(ntype, "Unknown")
                intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
                e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
                nat = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)
                return {
                    "source": "Phone Validation", "url": "", "status": "found",
                    "title": f"📱 {intl}",
                    "description": (
                        f"Country: {country or 'N/A'} | Carrier: {carr or 'N/A'} | "
                        f"Type: {type_str} | E.164: {e164} | National: {nat} | "
                        f"Timezone: {', '.join(list(timezones)[:2]) if timezones else 'N/A'}"
                    ),
                    "response_time": "0.01s",
                    "extra": {
                        "country": country, "carrier": carr, "type": type_str,
                        "international": intl, "e164": e164, "national": nat,
                        "is_voip": ntype == 6, "country_code": parsed.country_code,
                    },
                }
            else:
                return {
                    "source": "Phone Validation", "url": "", "status": "error",
                    "title": f"Invalid phone number: {phone}",
                    "description": "Could not parse or validate the phone number",
                    "response_time": "0.01s",
                }
        except ImportError:
            return {
                "source": "Phone Validation", "url": "", "status": "found",
                "title": f"Phone: {phone}",
                "description": "Install 'phonenumbers' library for detailed analysis: pip install phonenumbers",
                "response_time": "0.01s",
            }

    def _carrier_lookup(self, phone: str) -> dict:
        """Get carrier information."""
        try:
            import phonenumbers
            from phonenumbers import carrier
            region = None if phone.startswith("+") else ("EG" if phone.startswith("01") else "US")
            parsed = phonenumbers.parse(phone, region)
            carr = carrier.name_for_number(parsed, "en")
            if carr:
                is_voip = any(v in carr.lower() for v in self.VOIP_CARRIERS)
                return {
                    "source": "Carrier Lookup", "url": "", "status": "found",
                    "title": f"Carrier: {carr}",
                    "description": f"Provider: {carr} | VOIP: {'Yes ⚠️' if is_voip else 'No'}",
                    "response_time": "0.01s",
                    "extra": {"carrier": carr, "is_voip": is_voip},
                }
        except Exception:
            pass
        return None


    def _voip_detection(self, phone: str) -> dict:
        """Detect if phone number is VOIP."""
        try:
            import phonenumbers
            region = None if phone.startswith("+") else ("EG" if phone.startswith("01") else "US")
            parsed = phonenumbers.parse(phone, region)
            ntype = phonenumbers.number_type(parsed)
            is_voip = ntype == 6  # VOIP type
            if is_voip:
                return {
                    "source": "VOIP Detection", "url": "", "status": "found",
                    "title": "⚠️ VOIP Number Detected",
                    "description": "This is a Voice over IP number — may be associated with online services rather than a physical device",
                    "response_time": "0.01s",
                    "extra": {"is_voip": True},
                }
        except Exception:
            pass
        return None

    def _timezone(self, phone: str) -> dict:
        """Get timezone for the phone number."""
        try:
            import phonenumbers
            from phonenumbers import timezone as tz_module
            parsed = phonenumbers.parse(phone, None) if phone.startswith("+") else phonenumbers.parse(phone, "US")
            timezones = tz_module.time_zones_for_number(parsed)
            if timezones:
                return {
                    "source": "Timezone Detection", "url": "", "status": "found",
                    "title": f"Timezone: {', '.join(list(timezones)[:3])}",
                    "description": f"Number is associated with {len(timezones)} timezone(s)",
                    "response_time": "0.01s",
                }
        except Exception:
            pass
        return None

    def _social_media_links(self, phone: str) -> list:
        """Generate social media lookup links."""
        clean = re.sub(r'[^\d+]', '', phone)
        links = [
            {"source": "WhatsApp Lookup", "url": f"https://wa.me/{clean.lstrip('+')}", "status": "unknown",
             "title": f"WhatsApp: {clean}", "description": "Click link to check WhatsApp", "response_time": "N/A"},
            {"source": "Telegram Lookup", "url": f"https://t.me/+{clean.lstrip('+')}", "status": "unknown",
             "title": f"Telegram: {clean}", "description": "Click link to check Telegram", "response_time": "N/A"},
            {"source": "Viber Lookup", "url": f"viber://chat?number={clean.lstrip('+')}", "status": "unknown",
             "title": f"Viber: {clean}", "description": "Click link to check Viber", "response_time": "N/A"},
            {"source": "Truecaller Lookup", "url": f"https://www.truecaller.com/search/{clean}", "status": "unknown",
             "title": f"Truecaller: {clean}", "description": "Search on Truecaller", "response_time": "N/A"},
            {"source": "Sync.ME Lookup", "url": f"https://sync.me/search/?q={clean}", "status": "unknown",
             "title": f"Sync.ME: {clean}", "description": "Search on Sync.ME", "response_time": "N/A"},
        ]
        return links

    def _google_search(self, phone: str) -> dict:
        """Search Google for the phone number."""
        clean = re.sub(r'[^\d+]', '', phone)
        return {
            "source": "Google Search", "url": f"https://www.google.com/search?q=%22{clean}%22",
            "status": "unknown", "title": f"Google: Search for \"{clean}\"",
            "description": "Click to search Google for this phone number",
            "response_time": "N/A",
        }

    def _whatsapp_check(self, phone: str) -> dict:
        """Check WhatsApp availability."""
        clean = re.sub(r'[^\d]', '', phone)
        try:
            url = f"https://api.whatsapp.com/send/?phone={clean}"
            start = time.time()
            with httpx.Client(timeout=8, follow_redirects=True) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            
            # If the page contains "Share on WhatsApp", it means the number exists and it's prompting to open app.
            # If the number is totally invalid, it might show "Phone number shared via url is invalid."
            text = resp.text.lower()
            is_valid = "is invalid" not in text
            
            return {
                "source": "WhatsApp Check", "url": url,
                "status": "found" if is_valid else "not_found",
                "title": f"WhatsApp: {'Available' if is_valid else 'Not found'}",
                "response_time": f"{elapsed}s",
            }
        except Exception:
            return None
