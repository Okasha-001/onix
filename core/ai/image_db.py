import os
import json
import hashlib
import cv2
import numpy as np
from datetime import datetime

class ImageDatabase:
    """
    Self-Growing Local Image Intelligence Lake
    Aggressively optimized for storage: only stores WebP thumbnails and Hashes.
    """
    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(os.getcwd(), "datasets", "images")
        self.thumb_dir = os.path.join(self.base_dir, "thumbnails")
        self.meta_dir = os.path.join(self.base_dir, "metadata")
        self.index_file = os.path.join(self.base_dir, "index.json")
        
        os.makedirs(self.thumb_dir, exist_ok=True)
        os.makedirs(self.meta_dir, exist_ok=True)
        
        self.index = self._load_index()

    def _load_index(self):
        if os.path.exists(self.index_file):
            try:
                with open(self.index_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                import logging
                logging.exception("Failed to load index file: %s", e)
                return {}
        return {}

    def _save_index(self):
        with open(self.index_file, 'w', encoding='utf-8') as f:
            json.dump(self.index, f, indent=4)

    def _dhash(self, image):
        """Calculate Perceptual Difference Hash"""
        resized = cv2.resize(image, (9, 8))
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        diff = gray[:, 1:] > gray[:, :-1]
        return sum([2 ** i for (i, v) in enumerate(diff.flatten()) if v])

    def index_image(self, image_path: str, source_url: str = "Local Upload", identity: str = "Unknown", extra_data: dict = None):
        """
        Processes a full image, compresses it to a 128x128 WebP thumbnail, 
        generates perceptual hashes, and stores the metadata.
        """
        img = cv2.imread(image_path)
        if img is None: return None

        # 1. Generate Perceptual Hash
        phash = str(self._dhash(img))
        
        # 2. Check if it already exists (Duplicate Detection)
        if phash in self.index:
            print(f"[ImageDB] Duplicate detected. Appending source...")
            if source_url not in self.index[phash]['sources']:
                self.index[phash]['sources'].append(source_url)
                self._save_index()
            return self.index[phash]

        # 3. Aggressive Storage Optimization (Thumbnail as WebP)
        thumb_path = os.path.join(self.thumb_dir, f"{phash}.webp")
        thumb = cv2.resize(img, (128, 128), interpolation=cv2.INTER_AREA)
        cv2.imwrite(thumb_path, thumb, [cv2.IMWRITE_WEBP_QUALITY, 50])

        # 4. Save Metadata
        meta = {
            "hash": phash,
            "identity": identity,
            "sources": [source_url],
            "thumbnail": thumb_path,
            "added_on": datetime.now().isoformat(),
            "extra": extra_data or {}
        }
        
        meta_path = os.path.join(self.meta_dir, f"{phash}.json")
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(meta, f)

        self.index[phash] = meta
        self._save_index()
        print(f"[ImageDB] Indexed new image successfully. Highly compressed WebP saved.")
        return meta

    def search_similar(self, image_path: str, threshold: int = 5):
        """
        Performs blazing fast local reverse image search using Hamming distance on dHash.
        """
        img = cv2.imread(image_path)
        if img is None: return []

        target_hash = self._dhash(img)
        target_bin = bin(target_hash)[2:].zfill(64)
        
        results = []
        for phash, meta in self.index.items():
            db_bin = bin(int(phash))[2:].zfill(64)
            # Calculate Hamming distance
            distance = sum(c1 != c2 for c1, c2 in zip(target_bin, db_bin))
            if distance <= threshold:
                meta['similarity'] = 100 - (distance * 1.5)
                results.append(meta)
                
        # Sort by most similar
        results.sort(key=lambda x: x['similarity'], reverse=True)
        return results
