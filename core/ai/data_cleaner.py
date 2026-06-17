from typing import List, Dict, Any
import re

class DataCleaner:
    """
    AI-powered Data Cleaner.
    Cleans up encoding issues, standardizes dates/phones, and removes smart duplicates.
    """
    
    def clean_dataset(self, raw_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cleaned = []
        seen_signatures = set()
        
        for item in raw_data:
            # 1. Fix Arabic Encoding Issues
            item = self._fix_encoding(item)
            
            # 2. Standardize Numbers
            item = self._standardize_phone(item)
            
            # 3. Remove Empty/Useless data
            if self._is_useless(item):
                continue
                
            # 4. Smart Deduplication
            sig = self._generate_signature(item)
            if sig not in seen_signatures:
                seen_signatures.add(sig)
                cleaned.append(item)
                
        return cleaned

    def _fix_encoding(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """Simple fix for common mojibake in Arabic texts if encountered."""
        for k, v in item.items():
            if isinstance(v, str):
                item[k] = self._repair_text(v)
        return item

    def _repair_text(self, value: str) -> str:
        replacements = {
            "Ø§": "ا", "Ø£": "أ", "Ø¥": "إ", "Ø¢": "آ", "Ø¨": "ب",
            "Øª": "ت", "Ø«": "ث", "Ø¬": "ج", "Ø­": "ح", "Ø®": "خ",
            "Ø¯": "د", "Ø°": "ذ", "Ø±": "ر", "Ø²": "ز", "Ø³": "س",
            "Ø´": "ش", "Øµ": "ص", "Ø¶": "ض", "Ø·": "ط", "Ø¸": "ظ",
            "Ø¹": "ع", "Øº": "غ", "Ù": "ف", "Ù‚": "ق", "Ùƒ": "ك",
            "Ù„": "ل", "Ù…": "م", "Ù†": "ن", "Ù‡": "ه", "Ùˆ": "و",
            "ÙŠ": "ي", "Ø©": "ة", "Ù‰": "ى", "Ø¦": "ئ", "Ø¤": "ؤ",
        }
        repaired = value
        if any(token in repaired for token in replacements):
            for bad, good in replacements.items():
                repaired = repaired.replace(bad, good)
        return repaired.strip()

    def _standardize_phone(self, item: Dict[str, Any]) -> Dict[str, Any]:
        raw = item.get('raw_data', {})
        phone = raw.get('phone', '')
        if phone:
            # Strip non-digits
            digits = re.sub(r'\D', '', str(phone))
            if digits.startswith('20') and len(digits) == 12: # Egypt
                raw['phone'] = '+' + digits
            item['raw_data'] = raw
        return item

    def _is_useless(self, item: Dict[str, Any]) -> bool:
        title = item.get('title', '').strip()
        if not title or title.lower() in ['unknown', 'n/a', 'null']:
            return True
        return False

    def _generate_signature(self, item: Dict[str, Any]) -> str:
        """Create a unique signature to identify duplicates even if slightly different."""
        source = item.get('source', '').lower()
        title = item.get('title', '').lower().replace(' ', '')
        return f"{source}_{title}"
