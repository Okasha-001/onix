"""
Image Analysis Pipeline — 3 separate search modes:
1. Image Provenance: Where did this image come from? (reverse search)
2. Face Similarity: Find similar faces (opt-in, legal sources only)
3. OCR Text: Extract text from image

IMPORTANT: Face similarity only runs on explicitly opted-in searches,
never automatically. Results show confidence scores and require 
verification before any conclusions.
"""

import hashlib
from pathlib import Path

class ImageAnalyzer:

    def analyze(self, image_path: str, api_keys: dict,
                enable_face_search: bool = False) -> list:
        results = []
        
        # Step 1: File validation
        if not self._validate_image(image_path):
            return [{"error": "Invalid or corrupted image file"}]
        
        # Step 2: Basic metadata
        results.extend(self._extract_metadata(image_path))
        
        # Step 3: Perceptual hash fingerprint
        phash = self._compute_phash(image_path)
        results.append({
            "source": "Local Analysis",
            "title": "Image Fingerprint",
            "description": f"pHash: {phash}",
            "status": "found"
        })

        # Step 3b: Local image lake similarity, if the user has indexed images.
        results.extend(self._local_similarity(image_path))
        
        # Step 4: OCR text extraction
        results.extend(self._extract_text(image_path))
        
        # Step 5: Reverse image search (keyless browser-launch links)
        results.extend(self._reverse_search(image_path))
        
        # Step 6: Face similarity (ONLY if explicitly enabled by user)
        if enable_face_search:
            results.extend(self._face_search(image_path, api_keys))
        
        return results
    
    def _validate_image(self, path: str) -> bool:
        from PIL import Image
        try:
            Image.open(path).verify()
            return True
        except Exception:
            return False
    
    def _extract_metadata(self, path: str) -> list:
        from PIL import Image
        from PIL.ExifTags import TAGS
        results = []
        try:
            img = Image.open(path)
            exif_data = img._getexif() or {}
            metadata = {TAGS.get(k, k): str(v)[:100] for k, v in exif_data.items()}
            if metadata:
                results.append({
                    "source": "EXIF Metadata",
                    "title": f"Image: {img.size[0]}x{img.size[1]}px, {img.mode}",
                    "description": " | ".join(f"{k}: {v}" for k, v in list(metadata.items())[:10]),
                    "status": "found",
                    "confidence": 1.0
                })
        except Exception as e:
            results.append({"source": "EXIF", "status": "error", "title": str(e)[:80]})
        return results
    
    def _extract_text(self, path: str) -> list:
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(path)
            text = pytesseract.image_to_string(img, lang='ara+eng')
            if text.strip():
                return [{
                    "source": "OCR (Tesseract)",
                    "title": "Text extracted from image",
                    "description": text.strip()[:500],
                    "status": "found",
                    "confidence": 0.75
                }]
        except ImportError:
            return [{"source": "OCR", "status": "error", 
                     "title": "Install pytesseract for OCR: pip install pytesseract"}]
        except Exception:
            pass
        return []
    
    def _face_search(self, path: str, api_keys: dict) -> list:
        """
        Face similarity search — OPT-IN ONLY.
        Uses DeepFace for local comparison against known faces database.
        Never sends faces to external APIs without explicit user consent.
        """
        results = []
        try:
            from deepface import DeepFace
            # Only compare against LOCAL known faces database
            db_path = "data/known_faces/"
            Path(db_path).mkdir(parents=True, exist_ok=True)
            
            db_files = list(Path(db_path).glob("*.jpg")) + \
                       list(Path(db_path).glob("*.png"))
            
            if not db_files:
                return [{
                    "source": "Face Search",
                    "status": "not_found",
                    "title": "Local faces database is empty",
                    "description": "Add reference images to data/known_faces/ to enable local face matching",
                    "confidence": 0.0
                }]
            
            # Compare against local database only
            dfs = DeepFace.find(img_path=path, db_path=db_path, 
                               enforce_detection=False, silent=True)
            
            for df in dfs:
                if not df.empty:
                    for _, row in df.iterrows():
                        results.append({
                            "source": "DeepFace (Local DB)",
                            "title": f"Possible match: {Path(row['identity']).stem}",
                            "confidence": max(0, 1 - row.get('distance', 1)),
                            "status": "found",
                            "description": "⚠️ Visual similarity only — requires human verification",
                        })
        except ImportError:
            results.append({
                "source": "Face Search",
                "status": "error",
                "title": "Install deepface: pip install deepface"
            })
        except Exception as e:
            results.append({
                "source": "Face Search", 
                "status": "error",
                "title": f"Face analysis error: {str(e)[:80]}"
            })
        return results
    
    def _compute_phash(self, path: str) -> str:
        try:
            from PIL import Image
            img = Image.open(path).resize((8, 8), Image.LANCZOS).convert('L')
            pixels = list(img.getdata())
            avg = sum(pixels) / len(pixels)
            return ''.join('1' if p > avg else '0' for p in pixels)
        except Exception:
            return "unknown"
    
    def _reverse_search(self, path: str) -> list:
        results = []

        # Keyless: reverse search runs in the browser (these engines block
        # automated upload via ToS), so we surface manual-upload links.
        browser_engines = [
            ("Google Lens", "https://lens.google.com/"),
            ("Yandex Images", "https://yandex.com/images/"),
            ("TinEye", "https://tineye.com/"),
        ]
        for name, url in browser_engines:
            results.append({
                "source": name,
                "title": f"Search on {name} (opens browser)",
                "url": url,
                "status": "found",
                "confidence": 0.0,  # Can't auto-verify
                "description": "Upload image manually for reverse search"
            })
        
        return results

    def _local_similarity(self, path: str) -> list:
        try:
            from core.ai.image_db import ImageDatabase
            matches = ImageDatabase().search_similar(path)
        except Exception:
            return []

        results = []
        for match in matches[:5]:
            sources = match.get("sources", [])
            label = match.get("identity") or match.get("label") or "Local image match"
            results.append({
                "source": "Local Image Lake",
                "title": label,
                "description": f"Similarity: {round(match.get('similarity', 0), 1)}% | Sources: {len(sources)}",
                "status": "found",
                "confidence": min(1.0, match.get("similarity", 0) / 100),
                "url": sources[0] if sources else "",
                "raw_data": {
                    "hash": match.get("hash"),
                    "thumbnail": match.get("thumbnail"),
                    "sources": sources[:5],
                },
            })
        return results
