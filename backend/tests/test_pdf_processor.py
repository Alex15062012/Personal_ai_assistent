"""Tests for PDF text extraction (OCR requires Tesseract, checked separately)."""

import pytest

from app.services.pdf_processor import pdf_processor


@pytest.mark.asyncio
async def test_extract_text_pdf(sample_pdf):
    result = await pdf_processor.read_file(sample_pdf)
    assert "Hello PDF extraction test" in result["text"]
    assert "12345" in result["text"]
    assert result["metadata"]["format"] == "pdf"
    assert result["metadata"]["page_count"] >= 1


@pytest.mark.asyncio
async def test_is_ocr_needed_text_pdf(sample_pdf):
    # A born-digital PDF with a text layer should not need OCR.
    assert pdf_processor.is_ocr_needed(sample_pdf) is False


def test_tesseract_detection_is_boolean():
    assert isinstance(pdf_processor._tesseract_available, bool)
