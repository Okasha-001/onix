import re
from typing import Any

def normalize_query(query: str, search_type: Any) -> str:
    """Normalize query based on search type."""
    if not query:
        return ""
    
    query = query.strip()
    
    if search_type.value == "email":
        return query.lower()
    elif search_type.value == "username":
        return query.replace("@", "").lower()
    elif search_type.value == "phone":
        return re.sub(r"[^\d+]", "", query)
    elif search_type.value == "domain":
        query = query.lower()
        if query.startswith("http://"):
            query = query[7:]
        elif query.startswith("https://"):
            query = query[8:]
        if query.startswith("www."):
            query = query[4:]
        return query.split("/")[0]
        
    return query
