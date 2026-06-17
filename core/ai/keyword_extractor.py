"""
ONIX — Keyword Extractor
Extract keywords and key phrases using RAKE and frequency analysis
"""
import re
from collections import Counter


class KeywordExtractor:
    def extract(self, text: str, top_n: int = 30) -> list[str]:
        if not text or len(text.strip()) < 10:
            return []
        try:
            from rake_nltk import Rake
            rake = Rake(min_length=1, max_length=3)
            rake.extract_keywords_from_text(text)
            keywords = rake.get_ranked_phrases()[:top_n]
            return keywords
        except Exception:
            return self._fallback_extract(text, top_n)

    def _fallback_extract(self, text: str, top_n: int) -> list[str]:
        stop_words = {
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
            'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
            'would', 'could', 'should', 'may', 'might', 'can', 'shall',
            'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from',
            'as', 'into', 'through', 'during', 'before', 'after', 'and',
            'but', 'or', 'nor', 'not', 'so', 'yet', 'both', 'either',
            'neither', 'each', 'every', 'all', 'any', 'few', 'more',
            'most', 'other', 'some', 'such', 'no', 'only', 'own',
            'same', 'than', 'too', 'very', 'just', 'because', 'about',
            'this', 'that', 'these', 'those', 'it', 'its', 'i', 'me',
            'my', 'we', 'our', 'you', 'your', 'he', 'him', 'his',
            'she', 'her', 'they', 'them', 'their', 'what', 'which',
            'who', 'whom', 'how', 'when', 'where', 'why',
        }
        words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
        filtered = [w for w in words if w not in stop_words]
        counter = Counter(filtered)
        return [word for word, _ in counter.most_common(top_n)]

    def word_frequency(self, text: str, top_n: int = 50) -> list[tuple[str, int]]:
        words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
        return Counter(words).most_common(top_n)
