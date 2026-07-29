"""
Document text extraction, handling mixed-quality input (clean PDFs,
scanned/photographed pages, plain text) without failing the whole
bundle if one file is bad. Each document is processed in isolation.
"""
from __future__ import annotations
import logging
import os

logger = logging.getLogger("secureclaim.ocr")


def extract_text_and_confidence(file_path: str) -> tuple[str, float, int, str | None]:
    """Returns (raw_text, confidence, page_count, error).
    Never raises: a failure on one document must not take down the bundle
    (constraint: 'degrade gracefully on malformed... documents rather
    than failing the whole claim')."""
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".txt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            return text, 1.0, 1, None

        if ext == ".pdf":
            return _extract_pdf(file_path)

        if ext in (".png", ".jpg", ".jpeg", ".tiff", ".bmp"):
            return _extract_image(file_path)

        return "", 0.0, 0, f"Unsupported file type: {ext}"
    except Exception as e:  # noqa: BLE001
        logger.warning("Extraction failed for %s: %s", file_path, e)
        return "", 0.0, 0, str(e)


def _extract_pdf(file_path: str) -> tuple[str, float, int, str | None]:
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                t = page.extract_text() or ""
                text_parts.append(t)
        text = "\n".join(text_parts)
        if text.strip():
            return text, 0.95, page_count, None
        # No extractable text -> likely a scanned PDF; fall through to OCR
        return _ocr_pdf(file_path)
    except Exception as e:  # noqa: BLE001
        return "", 0.0, 0, f"PDF parse error: {e}"


def _ocr_pdf(file_path: str) -> tuple[str, float, int, str | None]:
    try:
        from pdf2image import convert_from_path
        import pytesseract
        pages = convert_from_path(file_path)
        text_parts = []
        confidences = []
        for img in pages:
            text_parts.append(pytesseract.image_to_string(img))
            confidences.append(0.7)  # OCR is inherently lower-confidence
        return "\n".join(text_parts), (sum(confidences) / len(confidences) if confidences else 0.5), len(pages), None
    except Exception as e:  # noqa: BLE001
        return "", 0.3, 0, f"OCR unavailable/failed ({e}); document flagged low-confidence"


def _extract_image(file_path: str) -> tuple[str, float, int, str | None]:
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(file_path)
        text = pytesseract.image_to_string(img)
        conf = 0.7 if text.strip() else 0.3
        return text, conf, 1, None
    except Exception as e:  # noqa: BLE001
        return "", 0.3, 0, f"Image OCR unavailable/failed ({e}); document flagged low-confidence"
