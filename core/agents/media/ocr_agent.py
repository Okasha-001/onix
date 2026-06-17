"""
ONIX — OCR Agent (Layer 2: Media Understanding)
=================================================
Extracts text from images using Tesseract OCR.
Supports English and Arabic text extraction.
Results are fed into the Evidence Workspace as new evidence cards.
"""
import logging
from pathlib import Path
from typing import Optional

from core.agents.agent_base import BaseAgent

logger = logging.getLogger(__name__)


class OCRAgent(BaseAgent):
    """
    Layer 2 Agent: Extracts text from images using local Tesseract OCR.
    No paid APIs — everything runs locally.
    
    Usage:
        agent = OCRAgent()
        result = agent.process(filepath="/path/to/image.png")
    """

    def __init__(self, mode=None):
        from core.agents.agent_base import ExecutionMode
        super().__init__(
            name="OCRAgent",
            description="Extracts text from images using Tesseract OCR",
            mode=mode or ExecutionMode.LOW_NOISE,
        )
        self.agent_type = "media"
        self._tesseract_available = False
        try:
            import pytesseract
            self._tesseract_available = True
        except ImportError:
            logger.warning("pytesseract not installed — OCR disabled")

    def execute(self, query: str, context: dict = None, **kwargs):
        """Execute OCR on a file path from context."""
        from core.agents.agent_base import AgentResult
        filepath = (context or {}).get("filepath", query)
        data = self.process(filepath=filepath)
        return AgentResult(agent_name=self.name, success=True, data=data)

    def process(self, filepath: str = "", language: str = "eng+ara",
                **kwargs) -> dict:
        """
        Extract text from an image file.
        
        Args:
            filepath: Path to the image file
            language: Tesseract language code (eng, ara, eng+ara)
            
        Returns:
            Dict with extracted text, confidence, and metadata
        """
        result = {
            "agent": self.name,
            "filepath": filepath,
            "language": language,
            "text": "",
            "confidence": 0.0,
            "word_count": 0,
            "lines": [],
            "status": "pending",
        }

        if not self._tesseract_available:
            result["status"] = "error"
            result["error"] = "pytesseract not installed"
            return result

        path = Path(filepath)
        if not path.exists():
            result["status"] = "error"
            result["error"] = f"File not found: {filepath}"
            return result

        try:
            import pytesseract
            from PIL import Image

            img = Image.open(path)

            # Extract text
            text = pytesseract.image_to_string(img, lang=language)
            result["text"] = text.strip()
            result["word_count"] = len(text.split()) if text.strip() else 0
            result["lines"] = [l for l in text.split("\n") if l.strip()]

            # Extract with confidence data
            try:
                data = pytesseract.image_to_data(img, lang=language,
                                                  output_type=pytesseract.Output.DICT)
                confidences = [int(c) for c in data.get("conf", []) if int(c) > 0]
                if confidences:
                    result["confidence"] = sum(confidences) / len(confidences)
            except Exception:
                result["confidence"] = 50.0 if text.strip() else 0.0

            result["status"] = "completed"
            result["image_size"] = f"{img.width}x{img.height}"
            result["image_mode"] = img.mode

            logger.info("OCR completed: %d words extracted from %s",
                        result["word_count"], path.name)

        except Exception as e:
            result["status"] = "error"
            result["error"] = str(e)
            logger.warning("OCR failed for %s: %s", filepath, e)

        return result

    def process_batch(self, filepaths: list[str], **kwargs) -> list[dict]:
        """Process multiple images."""
        return [self.process(fp, **kwargs) for fp in filepaths]
