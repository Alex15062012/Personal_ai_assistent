"""Vision processor — handles image analysis via AI Vision models."""

import base64
import logging
from pathlib import Path
from typing import Any, Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class VisionProcessor:
    """Process and prepare images for AI vision models."""

    SUPPORTED_FORMATS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

    def __init__(self):
        self.upload_dir = app_settings.UPLOAD_DIR

    def get_image_message(self, file_path: str, prompt: Optional[str] = None) -> dict[str, Any]:
        """
        Prepare an image for sending to a vision-capable AI model.

        Returns:
            Message dict compatible with OpenAI vision API.
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Image not found: {file_path}")

        extension = path.suffix.lower()
        if extension not in self.SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported image format: {extension}")

        # Read and encode image
        image_data = path.read_bytes()
        base64_image = base64.b64encode(image_data).decode("utf-8")
        mime_type = f"image/{extension.lstrip('.')}"

        message = {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{mime_type};base64,{base64_image}",
                    },
                }
            ],
        }

        if prompt:
            message["content"].append(
                {
                    "type": "text",
                    "text": prompt,
                }
            )

        return message

    def get_image_metadata(self, file_path: str) -> dict[str, Any]:
        """Get metadata about an image file."""
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Image not found: {file_path}")

        try:
            from PIL import Image

            with Image.open(file_path) as img:
                return {
                    "filename": path.name,
                    "format": img.format,
                    "width": img.width,
                    "height": img.height,
                    "mode": img.mode,
                    "size_bytes": path.stat().st_size,
                }
        except ImportError:
            return {
                "filename": path.name,
                "size_bytes": path.stat().st_size,
                "format": path.suffix.lstrip(".").upper(),
            }

    def prepare_multiple_images(
        self,
        file_paths: list[str],
        prompt: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Prepare multiple images for a single message.

        Note: Not all vision models support multiple images in one message.
        This method returns a list of message parts that can be combined.
        """
        messages = []

        for file_path in file_paths:
            msg = self.get_image_message(file_path, prompt)
            messages.append(msg)

        return messages

    def compress_image(self, file_path: str, max_size: tuple[int, int] = (2048, 2048)) -> str:
        """
        Compress an image to reduce token usage in vision models.

        Returns:
            Path to the compressed image.
        """
        try:
            from PIL import Image

            path = Path(file_path)
            with Image.open(path) as img:
                # Convert to RGB if necessary (for JPEG compatibility)
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")

                # Resize if too large
                img.thumbnail(max_size)

                # Save compressed version
                output_path = path.with_name(f"{path.stem}_compressed{path.suffix}")
                img.save(output_path, quality=85, optimize=True)

                logger.info(f"Compressed image: {path} -> {output_path}")
                return str(output_path)

        except ImportError:
            logger.warning("PIL not available, returning original image")
            return file_path


# Singleton instance
vision_processor = VisionProcessor()
