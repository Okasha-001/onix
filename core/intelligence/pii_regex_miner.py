"""
ONIX — Local PII RegEx Miner & Pattern Classifier
===================================================
Provides pure local text mining capabilities. Implements compiled, optimized
Regular Expressions to scan text and automatically extract Egyptian National ID
numbers, Egyptian phone numbers, standard IPv4 addresses, and email structures.
Classifies extracted patterns into structured evidence nodes for the inbox.
"""
import re
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class PIIRegExMiner:
    """Mines and classifies personally identifiable information (PII) from unstructured texts."""

    def __init__(self):
        # 1. Egyptian National ID: 14 digits
        # Format: century (2 for 1900-1999, 3 for 2000-2099) followed by 12 digits
        self.national_id_regex = re.compile(r"\b([23]\d{13})\b")

        # 2. Egyptian Mobile Phone: starts with 010, 011, 012, 015 (optional international +20)
        self.egyptian_phone_regex = re.compile(r"\b(?:\+?20|0)?(1[0125]\d{8})\b")

        # 3. Standard IPv4 Address
        self.ipv4_regex = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")

        # 4. Standard Email Address
        self.email_regex = re.compile(r"\b[A-Za-z0-9\._%\+\-]+@[A-Za-z0-9\.\-]+\.[A-Za-z]{2,}\b")

    def mine_text(self, text: str) -> List[Dict[str, Any]]:
        """
        Scans a text block for sensitive pattern signatures and extracts them.
        
        Returns:
            List of dictionaries, each describing an extracted PII entity.
        """
        extracted = []
        if not text:
            return extracted

        # 1. Match Egyptian National IDs
        id_matches = self.national_id_regex.findall(text)
        for val in set(id_matches):
            # Basic validation: length is 14
            if len(val) == 14:
                # Decipher basic details (Egyptian ID encoding)
                century_digit = int(val[0])
                birth_year = ("19" if century_digit == 2 else "20") + val[1:3]
                birth_month = val[3:5]
                birth_day = val[5:7]
                gov_code = val[7:9]
                gender_digit = int(val[12])
                gender = "Male" if gender_digit % 2 != 0 else "Female"
                
                extracted.append({
                    "value": val,
                    "type": "egyptian_national_id",
                    "category": "personal_identifier",
                    "confidence": 0.95,
                    "metadata": {
                        "date_of_birth": f"{birth_year}-{birth_month}-{birth_day}",
                        "gender": gender,
                        "governorate_code": gov_code
                    },
                    "reason": f"Extracted Egyptian National ID ({gender}, born {birth_year}-{birth_month}-{birth_day})."
                })

        # 2. Match Egyptian Phone Numbers
        phone_matches = self.egyptian_phone_regex.findall(text)
        for val in set(phone_matches):
            clean_num = "0" + val # Standard local representation
            extracted.append({
                "value": clean_num,
                "type": "egyptian_phone",
                "category": "contact_info",
                "confidence": 0.90,
                "metadata": {
                    "carrier": self._guess_egyptian_carrier(clean_num)
                },
                "reason": f"Extracted Egyptian mobile number ({clean_num})."
            })

        # 3. Match IP Addresses
        ip_matches = self.ipv4_regex.findall(text)
        for val in set(ip_matches):
            # Validate IP octets are within 0-255
            octets = val.split('.')
            if all(0 <= int(o) <= 255 for o in octets):
                extracted.append({
                    "value": val,
                    "type": "ip_address",
                    "category": "network_identifier",
                    "confidence": 0.99,
                    "metadata": {},
                    "reason": f"Extracted network IP address ({val})."
                })

        # 4. Match Email Addresses
        email_matches = self.email_regex.findall(text)
        for val in set(email_matches):
            extracted.append({
                "value": val.lower(),
                "type": "email",
                "category": "contact_info",
                "confidence": 0.99,
                "metadata": {
                    "domain": val.split('@')[1].lower()
                },
                "reason": f"Extracted email address ({val.lower()})."
            })

        return extracted

    def _guess_egyptian_carrier(self, phone: str) -> str:
        """Guesses Egyptian mobile operator based on number prefix."""
        if phone.startswith("010"):
            return "Vodafone Egypt"
        elif phone.startswith("011"):
            return "Etisalat Egypt"
        elif phone.startswith("012"):
            return "Orange Egypt"
        elif phone.startswith("015"):
            return "WE (Telecom Egypt)"
        return "Unknown Egyptian Operator"
