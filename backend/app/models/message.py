"""Message model — represents a single message in a conversation."""

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Message(Base):
    """Single message within a conversation."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # "user", "assistant", "system"
    content: Mapped[Optional[str]] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), server_default=func.now()
    )

    # Tool call tracking
    tool_calls: Mapped[Optional[str]] = mapped_column(Text, default=None)  # JSON array of tool calls
    tool_responses: Mapped[Optional[str]] = mapped_column(Text, default=None)  # JSON array of tool responses

    # Token usage tracking
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    total_tokens: Mapped[Optional[int]] = mapped_column(Integer, default=None)

    # Relationships
    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")
    attachments: Mapped[List["MessageFile"]] = relationship(
        "MessageFile", back_populates="message", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Message(id={self.id}, role='{self.role}', conversation_id={self.conversation_id})>"


from app.models.file import MessageFile  # noqa: E402
