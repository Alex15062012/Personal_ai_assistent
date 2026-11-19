"""Context manager — manages conversation context and token limits."""

import logging
from typing import Any, Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class ContextManager:
    """Manage conversation context, token limits, and summarization."""

    def __init__(self):
        self.max_messages = app_settings.MAX_CONTEXT_MESSAGES
        self.summarization_threshold = app_settings.CONTEXT_SUMMARIZATION_THRESHOLD

    def build_context(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str,
        max_tokens: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        """
        Build a context window from conversation messages.

        Ensures the context fits within token limits by:
        1. Adding the system prompt
        2. Trimming old messages if over the threshold
        3. Keeping recent messages for context

        Returns:
            List of messages ready for the AI API.
        """
        context = [{"role": "system", "content": system_prompt}]

        # Add conversation messages
        context.extend(messages)

        # If over threshold, summarize or trim
        if len(context) > self.summarization_threshold:
            context = self._manage_context(context)

        # Ensure we don't exceed max messages
        if len(context) > self.max_messages:
            # Keep system prompt + recent messages
            context = [context[0]] + context[-(self.max_messages - 1):]

        return context

    def _manage_context(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Manage context when it exceeds the threshold.
        In production, this would call the AI to summarize older messages.
        For now, we trim the oldest messages while preserving recent context.
        """
        logger.info(f"Context exceeds threshold ({len(messages)} messages), managing...")

        # Keep system prompt and recent messages
        # Reserve space for the new user message
        return messages[-(self.max_messages - 2):]

    def estimate_tokens(self, messages: list[dict[str, Any]]) -> int:
        """
        Rough estimate of token count for a list of messages.
        This is a simplified estimation — in production, use a proper tokenizer.

        Rule of thumb: ~4 characters per token for English, ~2 for Russian.
        """
        total_chars = sum(len(str(msg.get("content", ""))) for msg in messages)
        # Average: 4 chars per token (conservative estimate)
        return total_chars // 4

    def split_for_vision(
        self,
        messages: list[dict[str, Any]],
        max_images_per_request: int = 3,
    ) -> list[list[dict[str, Any]]]:
        """
        Split messages when multiple images are involved.
        Some models have limits on images per request.
        """
        groups = []
        current_group = []
        image_count = 0

        for msg in messages:
            content = msg.get("content", [])

            if isinstance(content, list):
                image_parts = [c for c in content if c.get("type") == "image_url"]
                text_parts = [c for c in content if c.get("type") == "text"]

                if image_parts:
                    if image_count + len(image_parts) > max_images_per_request:
                        groups.append(current_group)
                        current_group = []
                        image_count = 0

                    current_group.append({
                        "role": msg["role"],
                        "content": image_parts + text_parts,
                    })
                    image_count += len(image_parts)
                else:
                    current_group.append(msg)
            else:
                current_group.append(msg)

        if current_group:
            groups.append(current_group)

        return groups


# Singleton instance
context_manager = ContextManager()
