"""Spreadsheet processor — handles Excel files (XLSX, XLS, CSV)."""

import io
import json
import logging
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class SpreadsheetProcessor:
    """Process Excel and CSV files with pandas."""

    def __init__(self):
        self.upload_dir = app_settings.UPLOAD_DIR

    async def read_file(self, file_path: str) -> dict[str, Any]:
        """
        Read and analyze an Excel or CSV file.

        Returns:
            Dict with structured data, metadata, and analysis hints.
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        extension = path.suffix.lower()

        if extension in (".xlsx", ".xls"):
            return await self._read_excel(file_path, extension)
        elif extension == ".csv":
            return await self._read_csv(file_path)
        else:
            raise ValueError(f"Unsupported spreadsheet format: {extension}")

    async def _read_excel(self, file_path: str, extension: str) -> dict[str, Any]:
        """Read Excel file and extract all sheets."""
        try:
            if extension == ".xls":
                # Legacy Excel format
                df = pd.read_excel(file_path, engine="xlrd", sheet_name=None)
            else:
                # Modern Excel format
                df = pd.read_excel(file_path, engine="openpyxl", sheet_name=None)
        except Exception as e:
            raise ValueError(f"Error reading Excel file: {e}")

        result = {
            "sheets": {},
            "metadata": {
                "filename": Path(file_path).name,
                "format": extension.lstrip("."),
                "sheet_count": len(df),
                "file_size": Path(file_path).stat().st_size,
            },
        }

        for sheet_name, dataframe in df.items():
            result["sheets"][sheet_name] = {
                "rows": len(dataframe),
                "columns": len(dataframe.columns),
                "column_names": dataframe.columns.tolist(),
                "dtypes": {str(col): str(dtype) for col, dtype in dataframe.dtypes.items()},
                "head": dataframe.head(10).to_dict(orient="records"),
                "null_counts": {str(col): int(count) for col, count in dataframe.isnull().sum().items()},
                "summary": {
                    str(col): {
                        "mean": float(dataframe[col].mean()) if pd.api.types.is_numeric_dtype(dataframe[col]) else None,
                        "min": float(dataframe[col].min()) if pd.api.types.is_numeric_dtype(dataframe[col]) else None,
                        "max": float(dataframe[col].max()) if pd.api.types.is_numeric_dtype(dataframe[col]) else None,
                    }
                    for col in dataframe.columns
                    if dataframe[col].notna().any()
                },
            }

        return result

    async def _read_csv(self, file_path: str) -> dict[str, Any]:
        """Read CSV file."""
        encodings = ["utf-8", "utf-8-sig", "cp1251", "latin-1"]

        for encoding in encodings:
            try:
                dataframe = pd.read_csv(file_path, encoding=encoding)
                break
            except (UnicodeDecodeError, ValueError):
                continue
        else:
            raise ValueError(f"Unable to decode CSV file: {file_path}")

        return {
            "sheets": {
                "data": {
                    "rows": len(dataframe),
                    "columns": len(dataframe.columns),
                    "column_names": dataframe.columns.tolist(),
                    "dtypes": {str(col): str(dtype) for col, dtype in dataframe.dtypes.items()},
                    "head": dataframe.head(10).to_dict(orient="records"),
                    "null_counts": {str(col): int(count) for col, count in dataframe.isnull().sum().items()},
                }
            },
            "metadata": {
                "filename": Path(file_path).name,
                "format": "csv",
                "file_size": Path(file_path).stat().st_size,
            },
        }

    async def analyze(
        self,
        file_path: str,
        analysis_type: str = "general",
        sheet_name: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Perform analysis on a spreadsheet.

        Args:
            file_path: Path to the file.
            analysis_type: Type of analysis ('general', 'duplicates', 'errors', 'summary').
            sheet_name: Optional specific sheet to analyze.
        """
        path = Path(file_path)
        extension = path.suffix.lower()

        if extension == ".csv":
            df = pd.read_csv(file_path)
        else:
            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
            else:
                df = pd.read_excel(file_path)

        if analysis_type == "duplicates":
            return self._find_duplicates(df)
        elif analysis_type == "errors":
            return self._find_errors(df)
        elif analysis_type == "summary":
            return self._generate_summary(df)
        else:
            return {
                "general": self._generate_summary(df),
                "duplicates": self._find_duplicates(df),
                "errors": self._find_errors(df),
            }

    def _find_duplicates(self, df: pd.DataFrame) -> dict[str, Any]:
        """Find duplicate rows in a DataFrame."""
        if df.empty:
            return {"duplicates": [], "count": 0}

        # Check all columns for duplicates
        duplicate_mask = df.duplicated(keep=False)
        duplicates = df[duplicate_mask]

        return {
            "duplicate_count": len(duplicates),
            "duplicate_percentage": f"{len(duplicates) / len(df) * 100:.1f}%",
            "sample_duplicates": duplicates.head(20).to_dict(orient="records"),
        }

    def _find_errors(self, df: pd.DataFrame) -> dict[str, Any]:
        """Find errors and inconsistencies in a DataFrame."""
        errors = {
            "null_values": {},
            "empty_rows": 0,
            "empty_columns": 0,
            "inconsistent_types": [],
        }

        # Null values per column
        for col in df.columns:
            null_count = int(df[col].isnull().sum())
            if null_count > 0:
                errors["null_values"][str(col)] = null_count

        # Fully-empty rows / columns (count)
        errors["empty_rows"] = int(df.isnull().all(axis=1).sum())
        errors["empty_columns"] = int(df.isnull().all(axis=0).sum())

        return errors

    def _generate_summary(self, df: pd.DataFrame) -> dict[str, Any]:
        """Generate a summary of the DataFrame."""
        summary = {
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": df.columns.tolist(),
            "numeric_columns": {
                str(col): {
                    "mean": float(df[col].mean()) if df[col].notna().any() else None,
                    "median": float(df[col].median()) if df[col].notna().any() else None,
                    "std": float(df[col].std()) if df[col].notna().any() else None,
                    "min": float(df[col].min()) if df[col].notna().any() else None,
                    "max": float(df[col].max()) if df[col].notna().any() else None,
                }
                for col in df.select_dtypes(include="number").columns
            },
            "categorical_columns": {
                str(col): {
                    "unique_values": int(df[col].nunique()),
                    "top_values": df[col].value_counts().head(5).to_dict(),
                }
                for col in df.select_dtypes(include=["object", "category"]).columns
            },
        }
        return summary

    async def create_excel(
        self,
        filename: str,
        data: list[dict[str, Any]],
        sheet_name: str = "Sheet1",
        output_dir: Optional[str] = None,
    ) -> str:
        """
        Create a new Excel file from data.

        Returns:
            Path to the generated file.
        """
        if not data:
            raise ValueError("Data is empty")

        df = pd.DataFrame(data)
        output_path = Path(output_dir or self.upload_dir) / filename

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name=sheet_name, index=False)

        logger.info(f"Created Excel file: {output_path}")
        return str(output_path)

    async def create_excel_from_dataframe(
        self,
        filename: str,
        dataframe: pd.DataFrame,
        sheet_name: str = "Sheet1",
        output_dir: Optional[str] = None,
    ) -> str:
        """Create an Excel file from an existing DataFrame."""
        output_path = Path(output_dir or self.upload_dir) / filename

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            dataframe.to_excel(writer, sheet_name=sheet_name, index=False)

        logger.info(f"Created Excel file from DataFrame: {output_path}")
        return str(output_path)


# Singleton instance
spreadsheet_processor = SpreadsheetProcessor()
