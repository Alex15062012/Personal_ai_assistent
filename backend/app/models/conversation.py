"""Conversation model — represents a single chat/dialogue."""

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


def _naive_utc_now() -> datetime:
    """UTC timestamp without tzinfo — matches Postgres TIMESTAMP WITHOUT TIME ZONE."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Conversation(Base):
    """User conversation (chat session)."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), default="Новый диалог")
    parent_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    context_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        default=_naive_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=_naive_utc_now,
        onupdate=_naive_utc_now,
        server_default=func.now(),
    )

    # Relationships
    messages: Mapped[List["Message"]] = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )

    files: Mapped[List["ConversationFile"]] = relationship(
        "ConversationFile", back_populates="conversation", cascade="all, delete-orphan"
    )
    parent: Mapped[Optional["Conversation"]] = relationship(
        "Conversation",
        remote_side="Conversation.id",
        foreign_keys=[parent_id],
    )

    def __repr__(self) -> str:
        return f"<Conversation(id={self.id}, title='{self.title}')>"


# Import must be after class definition to avoid circular imports
from app.models.message import Message  # noqa: E402
from app.models.file import ConversationFile  # noqa: E402
