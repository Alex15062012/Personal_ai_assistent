"""File manager — handles file storage, validation, and cleanup."""

import logging
import shutil
import uuid
from pathlib import Path
from typing import Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class FileManagerError(Exception):
    """Error during file operations."""


class FileManager:
    """Manage file uploads, storage, and retrieval."""

    def __init__(self):
        self.upload_dir = app_settings.UPLOAD_DIR
        self.max_file_size = app_settings.MAX_FILE_SIZE_MB * 1024 * 1024
        self.allowed_extensions = app_settings.allowed_extensions_set

        # Ensure upload directory exists
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def validate_file(self, filename: str, file_size: int, content_type: str) -> None:
        """Validate file before upload."""
        # Check extension
        extension = Path(filename).suffix.lower()
        if extension not in self.allowed_extensions:
            raise FileManagerError(f"File extension '{extension}' is not allowed")

        # Check size
        if file_size > self.max_file_size:
            raise FileManagerError(
                f"File size ({file_size / 1024 / 1024:.1f} MB) exceeds maximum ({app_settings.MAX_FILE_SIZE_MB} MB)"
            )

        # Check for path traversal
        if ".." in filename or filename.startswith("/"):
            raise FileManagerError("Invalid filename: path traversal detected")

    def save_file(self, content: bytes, original_filename: str) -> str:
        """
        Save file content to disk.

        Returns:
            Path to the saved file.
        """
        self.validate_file(original_filename, len(content), "application/octet-stream")

        # Generate unique filename
        extension = Path(original_filename).suffix.lower()
        stored_filename = f"{uuid.uuid4().hex}{extension}"
        file_path = self.upload_dir / stored_filename

        # Write file
        file_path.write_bytes(content)
        logger.info(f"File saved: {file_path} ({len(content)} bytes)")

        return str(file_path)

    def get_file(self, file_path: str) -> bytes:
        """Read file content from disk."""
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        return path.read_bytes()

    def delete_file(self, file_path: str) -> None:
        """Delete a file from disk."""
        path = Path(file_path)

        if path.exists():
            path.unlink()
            logger.info(f"File deleted: {file_path}")

    def list_files(self, directory: Optional[str] = None) -> list[dict]:
        """List all files in the upload directory."""
        search_dir = Path(directory or self.upload_dir)
        files = []

        for file_path in search_dir.iterdir():
            if file_path.is_file():
                files.append({
                    "filename": file_path.name,
                    "size": file_path.stat().st_size,
                    "modified": file_path.stat().st_mtime,
                    "path": str(file_path),
                })

        return files

    def cleanup_old_files(self, max_age_hours: int = 24 * 7) -> int:
        """Delete files older than max_age_hours."""
        import time

        cutoff_time = time.time() - (max_age_hours * 3600)
        deleted = 0

        for file_path in self.upload_dir.iterdir():
            if file_path.is_file() and file_path.stat().st_mtime < cutoff_time:
                file_path.unlink()
                deleted += 1

        if deleted > 0:
            logger.info(f"Cleaned up {deleted} old files")

        return deleted


# Singleton instance
file_manager = FileManager()
