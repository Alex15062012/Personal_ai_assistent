"""Document processor — handles DOCX, DOC, TXT, RTF, MD files.

Features:
- DOCX: Full text and table extraction via python-docx
- DOC: Conversion via LibreOffice headless mode
- TXT/RTF/MD: Text extraction with encoding detection
- DOC generation
"""

import asyncio
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class DocumentProcessorError(Exception):
    """Error during document processing."""


class DocumentProcessor:
    """Process Word documents, text files, and markdown."""

    def __init__(self):
        self.upload_dir = app_settings.UPLOAD_DIR
        self._soffice_bin: Optional[str] = None
        self._check_libreoffice()

    @property
    def _libreoffice_available(self) -> bool:
        return self._soffice_bin is not None

    def _check_libreoffice(self) -> None:
        """Locate the LibreOffice binary without touching the event loop.

        Both ``soffice`` and ``libreoffice`` are accepted. Resolution is done
        with ``shutil.which`` so this is safe to call at import time (the old
        implementation ran an event loop in ``__init__`` which is fragile under
        an already-running ASGI loop).
        """
        for candidate in ("soffice", "libreoffice"):
            path = shutil.which(candidate)
            if path:
                self._soffice_bin = path
                logger.info(f"LibreOffice available for DOC conversion: {path}")
                return
        logger.warning("LibreOffice not available — DOC format support limited")

    async def read_file(self, file_path: str) -> dict[str, str]:
        """
        Read and extract text from a document file.

        Returns:
            Dict with 'text' (full text) and 'metadata' (file info).
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        extension = path.suffix.lower()
        file_size = path.stat().st_size

        try:
            if extension == ".docx":
                text = self._read_docx(file_path)
            elif extension == ".doc":
                text = await self._read_doc(file_path)
            elif extension in (".txt", ".rtf", ".md"):
                text = self._read_text(file_path, extension)
            else:
                raise ValueError(f"Unsupported document format: {extension}")

        except DocumentProcessorError:
            raise
        except Exception as e:
            logger.error(f"Failed to read document {file_path}: {e}")
            raise DocumentProcessorError(f"Document read error: {e}")

        return {
            "text": text,
            "metadata": {
                "filename": path.name,
                "size": file_size,
                "format": extension.lstrip("."),
                "word_count": len(text.split()) if text else 0,
                "char_count": len(text) if text else 0,
            },
        }

    def _read_docx(self, file_path: str) -> str:
        """Extract text from DOCX file, including paragraphs and tables."""
        from docx import Document as DocxDocument

        doc = DocxDocument(file_path)
        elements = []

        # Extract paragraphs
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                elements.append(paragraph.text)

        # Extract tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells)
                if row_text.strip():
                    elements.append(row_text)

        return "\n\n".join(elements)

    async def _read_doc(self, file_path: str) -> str:
        """
        Read legacy DOC file via LibreOffice headless conversion.

        Process:
        1. Convert DOC to DOCX or PDF using LibreOffice
        2. Extract text from the converted file
        3. Clean up temporary files

        Returns:
            Extracted text from the document.
        """
        temp_dir = None

        try:
            if not self._libreoffice_available:
                logger.warning("LibreOffice not available for DOC conversion")
                return (
                    "[DOC format detected. LibreOffice is not installed.\n"
                    "Install LibreOffice to enable DOC support.\n"
                    "File: " + str(file_path) + "]"
                )

            # Create temporary directory for conversion
            temp_dir = Path(tempfile.mkdtemp(prefix="doc_convert_"))
            input_file = Path(file_path)
            output_file = temp_dir / input_file.stem

            # Convert DOC to DOCX using LibreOffice headless
            conversion_result = await self._convert_with_libreoffice(
                str(input_file),
                str(output_file),
                "docx",
            )

            if not conversion_result:
                # Try converting to PDF as fallback
                logger.info("DOCX conversion failed, trying PDF conversion")
                pdf_output = temp_dir / (input_file.stem + ".pdf")
                conversion_result = await self._convert_with_libreoffice(
                    str(input_file),
                    str(pdf_output),
                    "pdf",
                )

                if conversion_result:
                    # Extract text from the converted PDF
                    from app.services.pdf_processor import pdf_processor
                    result = await pdf_processor.read_file(str(pdf_output))
                    return result["text"]

                raise DocumentProcessorError(
                    "Failed to convert DOC file with LibreOffice"
                )

            # Read the converted DOCX
            converted_path = output_file.with_suffix(".docx")
            if converted_path.exists():
                return self._read_docx(str(converted_path))

            raise DocumentProcessorError("Converted file not found after LibreOffice conversion")

        except DocumentProcessorError:
            raise
        except Exception as e:
            logger.error(f"DOC conversion error: {e}")
            raise DocumentProcessorError(f"DOC conversion error: {e}")
        finally:
            # Clean up temporary directory
            if temp_dir and temp_dir.exists():
                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except Exception as e:
                    logger.warning(f"Failed to cleanup temp dir: {e}")

    async def _convert_with_libreoffice(
        self,
        input_path: str,
        output_path: str,
        output_format: str,
    ) -> bool:
        """
        Convert a document using LibreOffice in headless mode.

        Args:
            input_path: Path to the input file.
            output_path: Path for the output file (without extension).
            output_format: Target format (docx, pdf, etc.).

        Returns:
            True if conversion succeeded, False otherwise.
        """
        result = await self._run_command([
            self._soffice_bin or "soffice",
            "--headless",
            "--invisible",
            "--convert-to", output_format,
            "--outdir", str(Path(output_path).parent),
            input_path,
        ])

        if result["returncode"] == 0:
            logger.info(f"LibreOffice conversion successful: {input_path} -> {output_format}")
            return True

        logger.warning(f"LibreOffice conversion failed: {result.get('stderr', '')}")
        return False

    async def _run_command(self, cmd: list[str]) -> dict:
        """Run a command and return the result."""
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await process.communicate()

            return {
                "returncode": process.returncode,
                "stdout": stdout.decode("utf-8", errors="replace").strip(),
                "stderr": stderr.decode("utf-8", errors="replace").strip(),
            }
        except FileNotFoundError:
            return {"returncode": 1, "stdout": "", "stderr": "Command not found"}

    def _read_text(self, file_path: str, extension: str) -> str:
        """Read plain text, RTF, or markdown file."""
        encodings = ["utf-8", "utf-16", "cp1251", "latin-1"]

        for encoding in encodings:
            try:
                content = Path(file_path).read_text(encoding=encoding)
                # Strip RTF braces if present
                if extension == ".rtf" and content.startswith("{"):
                    content = self._strip_rtf(content)
                return content
            except (UnicodeDecodeError, ValueError):
                continue

        raise ValueError(f"Unable to decode file with any supported encoding: {file_path}")

    def _strip_rtf(self, rtf_content: str) -> str:
        """Basic RTF tag stripping."""
        import re

        # Remove RTF control sequences
        text = re.sub(r"\\[a-z]+\s?", "", rtf_content)
        text = re.sub(r"[{}]", "", text)
        return text

    async def generate_docx(
        self,
        filename: str,
        title: str,
        paragraphs: list[str],
        tables: Optional[list[list[list[str]]]] = None,
        output_dir: Optional[str] = None,
    ) -> str:
        """
        Generate a new DOCX file with text and optional tables.

        Returns:
            Path to the generated file.
        """
        from docx import Document

        doc = Document()
        doc.add_heading(title, level=1)

        for para_text in paragraphs:
            doc.add_paragraph(para_text)

        if tables:
            for table_data in tables:
                if table_data:
                    table = doc.add_table(
                        rows=len(table_data),
                        cols=len(table_data[0]),
                    )
                    for row_idx, row_data in enumerate(table_data):
                        for col_idx, cell_data in enumerate(row_data):
                            table.rows[row_idx].cells[col_idx].text = str(cell_data)

        output_path = Path(output_dir or self.upload_dir) / filename
        doc.save(str(output_path))
        logger.info(f"Generated DOCX file: {output_path}")
        return str(output_path)


# Singleton instance
document_processor = DocumentProcessor()
