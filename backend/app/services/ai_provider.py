"""AI Provider — integration with ProxyAPI (OpenAI-compatible)."""

import json
import logging
from typing import Any, AsyncIterator, Optional

import httpx
from openai import AsyncOpenAI

from app.config import settings as app_settings

logger = logging.getLogger(__name__)


class AIProviderError(Exception):
    """Custom exception for AI provider errors."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class AIProvider:
    """Handles all interactions with the AI model via ProxyAPI."""

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=app_settings.PROXY_API_KEY,
            base_url=app_settings.PROXY_API_BASE_URL,
            timeout=app_settings.TIMEOUT,
        )
        self.model = app_settings.AI_MODEL

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict]] = None,
        stream: bool = False,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> dict[str, Any] | AsyncIterator:
        """
        Send a chat completion request to the AI model.

        Args:
            messages: List of message dicts with 'role' and 'content'.
            tools: Optional list of tool definitions for Function Calling.
            stream: Whether to stream the response.
            temperature: Override default temperature.
            max_tokens: Override default max tokens.

        Returns:
            If stream=False: dict with completion data.
            If stream=True: AsyncIterator of JSON strings.
        """
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tools,
                stream=stream,
                temperature=temperature or app_settings.TEMPERATURE,
                max_tokens=max_tokens or app_settings.MAX_TOKENS,
                top_p=0.9,
                frequency_penalty=0.0,
                presence_penalty=0.0,
            )

            if stream:
                return self._stream_response(response)
            else:
                return self._parse_response(response)

        except httpx.TimeoutException:
            logger.error("Request to ProxyAPI timed out")
            raise AIProviderError("Request timed out. Please try again.", status_code=408)
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error from ProxyAPI: {e.response.status_code} - {e.response.text}")
            raise AIProviderError(
                f"AI service error ({e.response.status_code})",
                status_code=e.response.status_code,
            )
        except Exception as e:
            logger.error(f"Unexpected error from AI provider: {e}")
            # Surface the provider's own message (e.g. "Invalid API Key") when present.
            body = getattr(e, "body", None)
            detail = body.get("detail") if isinstance(body, dict) else None
            raise AIProviderError(f"AI service error: {detail or str(e)}")

    async def _stream_response(self, response) -> AsyncIterator[str]:
        """Stream response chunks as JSON strings."""
        async for chunk in response:
            yield chunk.model_dump_json()

    def _parse_response(self, response) -> dict[str, Any]:
        """Parse a non-streamed response."""
        choice = response.choices[0]
        result = {
            "content": choice.message.content,
            "role": choice.message.role,
            "finish_reason": choice.finish_reason,
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            },
        }

        # Handle tool calls
        if hasattr(choice.message, "tool_calls") and choice.message.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in choice.message.tool_calls
            ]

        return result

    async def check_compatibility(self, features: list[str]) -> dict[str, bool]:
        """
        Check if the current model supports specific features.

        Args:
            features: List of features to check (e.g., 'tools', 'vision', 'function_calling').

        Returns:
            Dict mapping feature names to boolean support status.
        """
        results = {}

        for feature in features:
            try:
                if feature == "tools" or feature == "function_calling":
                    results[feature] = await self._check_tool_support()
                elif feature == "vision":
                    results[feature] = await self._check_vision_support()
                else:
                    results[feature] = False
            except Exception:
                results[feature] = False

        return results

    async def _check_tool_support(self) -> bool:
        """Check if the model supports tool calling."""
        try:
            await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "test"}],
                tools=[{
                    "type": "function",
                    "function": {
                        "name": "test_function",
                        "description": "Test function",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                        },
                    },
                }],
                max_tokens=5,
            )
            return True
        except Exception:
            return False

    async def _check_vision_support(self) -> bool:
        """Check if the model supports vision (image input)."""
        # Models that support vision typically have 'vision', 'img', or 'image' in their name
        vision_keywords = ["vision", "img", "image", "4o", "grok", "claude", "gemini", "opus", "sonnet"]
        return any(kw in self.model.lower() for kw in vision_keywords)

    def update_model(self, model_name: str) -> None:
        """Update the model being used."""
        self.model = model_name
        logger.info(f"Model updated to: {model_name}")


# Singleton instance
ai_provider = AIProvider()
