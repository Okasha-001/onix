"""
ONIX — Data Normalization Engine
مسؤول عن تنظيف البيانات وتوحيدها وإزالة الضوضاء استعداداً للـ Correlation.
"""
import re
import unicodedata
import urllib.parse
from typing import Dict, Any, List, Optional
import logging
import tldextract

# محاولة استيراد المكتبات الاختيارية
try:
    import ftfy
    FTFY_AVAILABLE = True
except ImportError:
    FTFY_AVAILABLE = False

try:
    from rapidfuzz import fuzz
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False

logger = logging.getLogger(__name__)


class DataNormalizer:
    """
    يقوم بتنظيف النصوص واستخراج وتوحيد الكيانات (Emails, Phones, URLs, Domains).
    """

    def clean_text(self, text: str) -> str:
        """تنظيف النص من الضوضاء واليونيكود المعطوب."""
        if not text:
            return ""
        
        # 1. إصلاح مشاكل الـ Encoding
        if FTFY_AVAILABLE:
            text = ftfy.fix_text(text)
            
        # 2. Unicode normalization (إزالة التشكيل وتوحيد الحروف)
        text = unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('utf-8')
        
        # 3. إزالة الـ Whitespaces الزائدة
        text = re.sub(r'\s+', ' ', text).strip()
        
        # 4. إزالة أكواد الـ HTML إذا وجدت
        text = re.sub(r'<[^>]+>', '', text)
        
        return text.lower()

    def normalize_email(self, email: str) -> Optional[str]:
        """توحيد الإيميلات (مثل تنظيف إيميلات Gmail)."""
        email = self.clean_text(email)
        if not email or "@" not in email:
            return None
            
        local_part, domain = email.split('@', 1)
        
        # Gmail normalization (تجاهل النقط والـ +)
        if domain in ['gmail.com', 'googlemail.com']:
            domain = 'gmail.com'
            local_part = local_part.replace('.', '')
            if '+' in local_part:
                local_part = local_part.split('+')[0]
                
        return f"{local_part}@{domain}"

    def normalize_phone(self, phone: str) -> Optional[str]:
        """توحيد أرقام الهواتف للمعيار الدولي E.164 تقريباً."""
        if not phone:
            return None
        # إزالة كل شيء عدا الأرقام والـ +
        cleaned = re.sub(r'[^\d+]', '', phone)
        if not cleaned:
            return None
        # إضافة + إذا لم تكن موجودة وبدأ بـ 00
        if cleaned.startswith('00'):
            cleaned = '+' + cleaned[2:]
        return cleaned

    def normalize_domain(self, url_or_domain: str) -> Optional[str]:
        """استخراج وتوحيد الـ Root Domain."""
        if not url_or_domain:
            return None
            
        url_or_domain = url_or_domain.lower().strip()
        
        # إضافة http لتسهيل البارسينج لو كان مجرد دومين
        if not url_or_domain.startswith(('http://', 'https://')):
            url_or_domain = 'http://' + url_or_domain
            
        extracted = tldextract.extract(url_or_domain)
        if extracted.domain and extracted.suffix:
            return f"{extracted.domain}.{extracted.suffix}"
        return None

    def normalize_username(self, username: str) -> str:
        """تنظيف أسماء المستخدمين (إزالة @ والمسافات)."""
        if not username:
            return ""
        username = self.clean_text(username)
        username = username.lstrip('@')
        # إزالة الأحرف غير المسموح بها في معظم المنصات
        username = re.sub(r'[^a-z0-9_.-]', '', username)
        return username

    def deduplicate_entities(self, entities: List[Dict[str, Any]], 
                             threshold: float = 90.0) -> List[Dict[str, Any]]:
        """
        إزالة الكيانات المتكررة باستخدام Fuzzy Matching (Rapidfuzz).
        """
        if not entities or not RAPIDFUZZ_AVAILABLE:
            return entities

        unique_entities = []
        for entity in entities:
            text = str(entity.get('value', entity.get('text', ''))).lower()
            is_duplicate = False
            
            for unique_ent in unique_entities:
                unique_text = str(unique_ent.get('value', unique_ent.get('text', ''))).lower()
                
                # استخدام RapidFuzz للمقارنة
                similarity = fuzz.token_sort_ratio(text, unique_text)
                
                if similarity >= threshold:
                    is_duplicate = True
                    # دمج الـ Evidence أو المصادر
                    if 'sources' in entity and 'sources' in unique_ent:
                        unique_ent['sources'] = list(set(unique_ent['sources'] + entity['sources']))
                    break
                    
            if not is_duplicate:
                unique_entities.append(entity)
                
        return unique_entities

    def normalize_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """تطبيق التوحيد على سجل كامل."""
        normalized = record.copy()
        
        if 'email' in normalized:
            normalized['email'] = self.normalize_email(normalized['email'])
            
        if 'phone' in normalized:
            normalized['phone'] = self.normalize_phone(normalized['phone'])
            
        if 'domain' in normalized:
            normalized['domain'] = self.normalize_domain(normalized['domain'])
            
        if 'url' in normalized:
            domain = self.normalize_domain(normalized['url'])
            if domain:
                normalized['extracted_domain'] = domain
                
        if 'username' in normalized:
            normalized['username'] = self.normalize_username(normalized['username'])
            
        if 'text' in normalized:
            normalized['text_cleaned'] = self.clean_text(normalized['text'])
            
        return {k: v for k, v in normalized.items() if v is not None}
