"""
ONIX — Image Integrity & Error Level Analysis (ELA)
===================================================
Uses Error Level Analysis (ELA) to identify parts of an image that have
different levels of compression. Regions that were edited (e.g. cloned,
pasted, or modified) typically display a different brightness/error rate
compared to original regions when re-saved and compared.
"""
import os
import logging
from PIL import Image, ImageChops, ImageEnhance

logger = logging.getLogger(__name__)

class ELAAnalyzer:
    """Performs Error Level Analysis on images to identify potential tampers."""

    @staticmethod
    def analyze(filepath: str, output_path: str, quality: int = 95, scale: float = 15.0) -> bool:
        """
        Perform Error Level Analysis (ELA) on an image and save the heatmap.
        
        Args:
            filepath: Path to the original image
            output_path: Path where the ELA heatmap image will be saved
            quality: JPEG quality to use for the comparison resave (default 95)
            scale: Brightness enhancement factor for the differences (default 15.0)
            
        Returns:
            True if ELA was generated successfully, False otherwise
        """
        if not filepath or not os.path.exists(filepath):
            logger.warning("Image path does not exist: %s", filepath)
            return False

        temp_resaved = filepath + ".tmp.resaved.jpg"

        try:
            # 1. Open original image
            with Image.open(filepath) as original:
                # ELA works by comparing JPEG quality differences, so convert to RGB if not already
                original_rgb = original.convert("RGB")
                
                # 2. Resave as JPEG at specified quality
                original_rgb.save(temp_resaved, "JPEG", quality=quality)
                
                # 3. Open resaved copy
                with Image.open(temp_resaved) as resaved:
                    # 4. Calculate absolute difference
                    diff = ImageChops.difference(original_rgb, resaved)
                    
                    # 5. Scale/Enhance differences
                    extrema = diff.getextrema()
                    max_diff = max([ex[1] for ex in extrema])
                    if max_diff == 0:
                        max_diff = 1
                    
                    # Apply enhancement factor to make subtle differences highly visible
                    enhancer = ImageEnhance.Brightness(diff)
                    enhanced_diff = enhancer.enhance(scale)
                    
                    # Make sure target directory exists
                    os.makedirs(os.path.dirname(output_path), exist_ok=True)
                    
                    # 6. Save the heatmap
                    enhanced_diff.save(output_path)
            
            return True

        except Exception as e:
            logger.exception("Failed to run ELA on %s: %s", filepath, e)
            return False

        finally:
            # Always clean up temporary file
            if os.path.exists(temp_resaved):
                try:
                    os.remove(temp_resaved)
                except Exception:
                    pass
