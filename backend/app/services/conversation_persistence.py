"""Helpers for persisting conversations and deriving display titles."""

from datetime import datetime, timezone

from app.models.conversation import Conversation

DEFAULT_TITLES = frozenset({"Новый диалог", "Новый чат", ""})


def make_conversation_title(content: str, max_len: int = 60) -> str:
    """Build a short sidebar title from the first user message."""
    text = " ".join((content or "").split())
    if not text:
        return "Новый диалог"
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def touch_conversation(conversation: Conversation, user_content: str | None = None) -> None:
    """Bump updated_at and, for a default title, rename from the first message."""
    # Naive UTC — same convention as Conversation model (Postgres TIMESTAMP).
    conversation.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    if user_content is None:
        return
    current = (conversation.title or "").strip()
    if current in DEFAULT_TITLES:
        conversation.title = make_conversation_title(user_content)
