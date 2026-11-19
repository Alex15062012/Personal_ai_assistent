"""File export service — generates Excel, Word, and PDF files."""

import logging
from pathlib import Path
from typing import Any, Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class FileExportService:
    """Generate and export files in various formats."""

    def __init__(self):
        self.upload_dir = app_settings.UPLOAD_DIR
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    async def export_excel(
        self,
        filename: str,
        data: list[dict[str, Any]],
        sheet_name: str = "Sheet1",
    ) -> dict[str, Any]:
        """Export data to Excel file."""
        try:
            import pandas as pd

            if not data:
                raise ValueError("Data is empty")

            df = pd.DataFrame(data)
            output_path = self.upload_dir / filename

            with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
                df.to_excel(writer, sheet_name=sheet_name, index=False)

            logger.info(f"Exported Excel: {output_path} ({len(data)} rows)")

            return {
                "success": True,
                "file_path": str(output_path),
                "filename": filename,
                "download_url": f"/uploads/{filename}",
                "rows": len(data),
                "columns": len(df.columns),
            }

        except Exception as e:
            logger.error(f"Excel export error: {e}")
            return {"success": False, "error": str(e)}

    async def export_docx(
        self,
        filename: str,
        title: str,
        paragraphs: list[str],
        tables: Optional[list[list[list[str]]]] = None,
    ) -> dict[str, Any]:
        """Export content to Word document."""
        try:
            from docx import Document

            doc = Document()
            doc.add_heading(title, level=1)

            for para_text in paragraphs:
                doc.add_paragraph(para_text)

            if tables:
                for table_data in tables:
                    if table_data:
                        table = doc.add_table(rows=len(table_data), cols=len(table_data[0]))
                        for row_idx, row_data in enumerate(table_data):
                            for col_idx, cell_data in enumerate(row_data):
                                table.rows[row_idx].cells[col_idx].text = str(cell_data)

            output_path = self.upload_dir / filename
            doc.save(str(output_path))

            logger.info(f"Exported DOCX: {output_path}")

            return {
                "success": True,
                "file_path": str(output_path),
                "filename": filename,
                "download_url": f"/uploads/{filename}",
                "paragraphs": len(paragraphs),
            }

        except Exception as e:
            logger.error(f"DOCX export error: {e}")
            return {"success": False, "error": str(e)}

    async def export_csv(
        self,
        filename: str,
        data: list[dict[str, Any]],
        encoding: str = "utf-8-sig",
    ) -> dict[str, Any]:
        """Export data to CSV file."""
        try:
            import csv

            if not data:
                raise ValueError("Data is empty")

            output_path = self.upload_dir / filename

            with open(output_path, "w", newline="", encoding=encoding) as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=data[0].keys())
                writer.writeheader()
                writer.writerows(data)

            logger.info(f"Exported CSV: {output_path} ({len(data)} rows)")

            return {
                "success": True,
                "file_path": str(output_path),
                "filename": filename,
                "download_url": f"/uploads/{filename}",
                "rows": len(data),
            }

        except Exception as e:
            logger.error(f"CSV export error: {e}")
            return {"success": False, "error": str(e)}

    async def export_text(
        self,
        filename: str,
        content: str,
        encoding: str = "utf-8",
    ) -> dict[str, Any]:
        """Export text content to a file."""
        try:
            output_path = self.upload_dir / filename
            output_path.write_text(content, encoding=encoding)

            logger.info(f"Exported text: {output_path}")

            return {
                "success": True,
                "file_path": str(output_path),
                "filename": filename,
                "download_url": f"/uploads/{filename}",
                "characters": len(content),
            }

        except Exception as e:
            logger.error(f"Text export error: {e}")
            return {"success": False, "error": str(e)}


# Singleton instance
file_export = FileExportService()
