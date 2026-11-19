"""Tests for DOCX/DOC/text document processing."""

import pytest

from app.services.document_processor import DocumentProcessor, document_processor


@pytest.mark.asyncio
async def test_read_docx_text_and_tables(sample_docx):
    result = await document_processor.read_file(sample_docx)
    text = result["text"]
    assert "First paragraph with content." in text
    assert "Second paragraph." in text
    # Table cells extracted as pipe-joined rows.
    assert "H1 | H2" in text
    assert "v1 | v2" in text
    assert result["metadata"]["format"] == "docx"
    assert result["metadata"]["word_count"] > 0


@pytest.mark.asyncio
async def test_read_text_file(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("Привет мир\nhello world", encoding="utf-8")
    result = await document_processor.read_file(str(p))
    assert "Привет мир" in result["text"]
    assert result["metadata"]["format"] == "txt"


@pytest.mark.asyncio
async def test_generate_docx(tmp_path):
    out = await document_processor.generate_docx(
        filename="gen.docx",
        title="Report",
        paragraphs=["Para 1", "Para 2"],
        tables=[[["a", "b"], ["1", "2"]]],
        output_dir=str(tmp_path),
    )
    from pathlib import Path

    assert Path(out).exists()
    # Round-trip read.
    rt = await document_processor.read_file(out)
    assert "Report" in rt["text"]
    assert "Para 1" in rt["text"]
    assert "a | b" in rt["text"]


def test_libreoffice_detection_is_safe():
    """Detection must not raise even when LibreOffice is absent."""
    dp = DocumentProcessor()  # constructs without touching the event loop
    assert isinstance(dp._libreoffice_available, bool)


@pytest.mark.asyncio
async def test_doc_without_libreoffice_degrades_gracefully(tmp_path, monkeypatch):
    """A .doc read without LibreOffice returns an informative message, not a crash."""
    dp = DocumentProcessor()
    monkeypatch.setattr(dp, "_soffice_bin", None)
    fake_doc = tmp_path / "legacy.doc"
    fake_doc.write_bytes(b"\xd0\xcf\x11\xe0fake-doc-binary")
    result = await dp.read_file(str(fake_doc))
    assert "DOC" in result["text"]
    assert result["metadata"]["format"] == "doc"
