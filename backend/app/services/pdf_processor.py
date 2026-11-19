"""PDF processor — handles text extraction and OCR for PDF files.

Features:
- Smart text extraction (pdfplumber > pymupdf)
- Automatic OCR detection for scanned pages
- Tesseract OCR with Russian and English language support
- Page order preservation
- Error handling for corrupted files
"""

import io
import logging
import re
from pathlib import Path
from typing import Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class PDFProcessorError(Exception):
    """Error during PDF processing."""


class PDFProcessor:
    """Process PDF files — extract text and perform OCR on scanned pages."""

    # Minimum text threshold to consider a page as having text
    MIN_TEXT_THRESHOLD = 20

    def __init__(self):
        self.upload_dir = app_settings.UPLOAD_DIR
        self._tesseract_available = False
        self._check_tesseract()

    def _check_tesseract(self) -> None:
        """Check if Tesseract OCR is available."""
        try:
            import pytesseract
            # Verify tesseract binary exists
            version = pytesseract.get_tesseract_version()
            self._tesseract_available = True
            logger.info(f"Tesseract OCR available: {version}")
        except Exception:
            logger.warning("Tesseract OCR not available — OCR will be skipped for scanned PDFs")

    async def read_file(self, file_path: str) -> dict[str, str]:
        """
        Read and extract text from a PDF file.

        Strategy:
        1. Try text extraction first (pdfplumber or pymupdf)
        2. If insufficient text, apply OCR only to pages that need it
        3. Preserve page order

        Returns:
            Dict with 'text' (extracted text) and 'metadata'.
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        try:
            # Try text extraction first
            text, metadata = self._extract_text(file_path)

            # Check if we got enough text
            if text.strip() and len(text) > self.MIN_TEXT_THRESHOLD:
                logger.info(f"Text extraction successful: {len(text)} chars")
            elif self._tesseract_available:
                # Apply OCR to scanned pages
                logger.info(f"Insufficient text ({len(text)} chars), applying OCR: {file_path}")
                text, metadata = self._ocr_pdf(file_path)
            else:
                logger.warning(f"No text extracted and OCR unavailable: {file_path}")
                metadata["ocr_unavailable"] = True

            return {
                "text": text,
                "metadata": {
                    **metadata,
                    "filename": path.name,
                    "format": "pdf",
                    "file_size": path.stat().st_size,
                },
            }

        except Exception as e:
            logger.error(f"Failed to process PDF {file_path}: {e}")
            raise PDFProcessorError(f"PDF processing error: {e}")

    def _extract_text(self, file_path: str) -> tuple[str, dict]:
        """
        Extract text from PDF using pdfplumber (primary) and pymupdf (fallback).

        Returns:
            Tuple of (full_text, metadata_dict).
        """
        # Try pdfplumber first (better for tables and layout)
        try:
            import pdfplumber

            pages_text = []
            page_count = 0
            pages_with_text = 0

            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)

                for page in pdf.pages:
                    text = page.extract_text() or ""

                    # Extract tables
                    tables = page.extract_tables()
                    for table in tables:
                        table_text = "\n".join(
                            " | ".join(str(cell or "").strip() for cell in row)
                            for row in table
                            if any(cell for cell in row)
                        )
                        if table_text:
                            text += "\n\n[TABLE]\n" + table_text + "\n[/TABLE]"

                    if text.strip():
                        pages_text.append(text)
                        pages_with_text += 1

            full_text = "\n\n".join(pages_text)
            return full_text, {
                "page_count": page_count,
                "pages_with_text": pages_with_text,
                "extraction_method": "pdfplumber",
            }

        except ImportError:
            logger.debug("pdfplumber not available")

        # Fallback to pymupdf
        try:
            import fitz  # pymupdf

            doc = fitz.open(file_path)
            page_count = len(doc)
            pages_text = []

            for page_num in range(page_count):
                page = doc.load_page(page_num)
                text = page.get_text()
                if text.strip():
                    pages_text.append(text)

            doc.close()
            full_text = "\n\n".join(pages_text)
            return full_text, {
                "page_count": page_count,
                "pages_with_text": len(pages_text),
                "extraction_method": "pymupdf",
            }

        except Exception as e:
            logger.error(f"Text extraction failed: {e}")
            return "", {"page_count": 0, "extraction_method": "failed", "error": str(e)}

    def _ocr_pdf(self, file_path: str) -> tuple[str, dict]:
        """
        Perform OCR on PDF pages that lack text content.

        Uses pymupdf to render pages to images, then Tesseract for OCR.
        Only processes pages that appear to be scanned (no text layer).

        Returns:
            Tuple of (full_text, metadata_dict).
        """
        try:
            import fitz  # pymupdf
            from PIL import Image
            import pytesseract

            doc = fitz.open(file_path)
            page_count = len(doc)
            pages_text = []
            ocr_pages = 0

            for page_num in range(page_count):
                page = doc.load_page(page_num)

                # Check if page already has text
                page_text = page.get_text().strip()
                if len(page_text) > self.MIN_TEXT_THRESHOLD:
                    # Page has text layer, skip OCR
                    pages_text.append(f"[PAGE {page_num + 1}]\n{page_text}")
                    continue

                # Render page to image at high resolution
                mat = fitz.Matrix(2, 2)  # 2x zoom for better OCR quality
                pix = page.get_pixmap(matrix=mat)
                img_data = pix.tobytes("png")
                pix.close()

                # Perform OCR with Russian and English
                image = Image.open(io.BytesIO(img_data))
                text = pytesseract.image_to_string(
                    image,
                    lang="rus+eng",
                    config="--psm 6",  # Assume uniform block of text
                )

                if text.strip():
                    pages_text.append(f"[PAGE {page_num + 1}]\n{text.strip()}")
                    ocr_pages += 1

            doc.close()
            full_text = "\n\n".join(pages_text)

            return full_text, {
                "page_count": page_count,
                "pages_with_text": page_count - ocr_pages,
                "pages_ocr": ocr_pages,
                "extraction_method": "ocr",
                "languages": ["rus", "eng"],
            }

        except ImportError as e:
            logger.error(f"OCR dependencies not available: {e}")
            return "", {
                "page_count": 0,
                "extraction_method": "ocr_unavailable",
                "error": f"OCR not available: {e}",
            }
        except Exception as e:
            logger.error(f"OCR processing error: {e}")
            return "", {
                "page_count": 0,
                "extraction_method": "ocr_failed",
                "error": str(e),
            }

    async def extract_images(self, file_path: str) -> list[dict]:
        """
        Extract images from a PDF file.

        Returns:
            List of dicts with image metadata and base64 data.
        """
        try:
            import fitz  # pymupdf
            import base64

            doc = fitz.open(file_path)
            extracted_images = []

            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                image_list = page.get_images(full=True)

                for img_index, img in enumerate(image_list):
                    xref = img[0]
                    base_image = doc.extract_image(xref)

                    if base_image:
                        image_bytes = base_image["image"]
                        extension = base_image["ext"]

                        # Store image
                        image_filename = f"page{page_num + 1}_img{img_index}.{extension}"
                        image_path = Path(self.upload_dir) / image_filename
                        image_path.write_bytes(image_bytes)

                        extracted_images.append({
                            "page": page_num + 1,
                            "index": img_index,
                            "filename": image_filename,
                            "path": str(image_path),
                            "format": extension,
                            "size": len(image_bytes),
                        })

            doc.close()
            return extracted_images

        except ImportError:
            logger.error("pymupdf not available for image extraction")
            return []
        except Exception as e:
            logger.error(f"Image extraction error: {e}")
            return []

    def is_ocr_needed(self, file_path: str) -> bool:
        """
        Check if OCR is needed for a PDF file.

        Returns True if the file appears to be a scanned document
        without a text layer.
        """
        try:
            import pdfplumber

            with pdfplumber.open(file_path) as pdf:
                total_pages = len(pdf.pages)
                pages_with_text = 0

                for page in pdf.pages:
                    text = page.extract_text()
                    if text and len(text.strip()) > self.MIN_TEXT_THRESHOLD:
                        pages_with_text += 1

                # If less than 50% of pages have text, OCR is likely needed
                return pages_with_text < total_pages * 0.5

        except Exception:
            # If we can't determine, assume OCR might be needed
            return True


# Singleton instance
pdf_processor = PDFProcessor()
