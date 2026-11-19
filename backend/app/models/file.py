"""File models — track uploaded files attached to conversations and messages."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ConversationFile(Base):
    """File attached at the conversation level (available for all messages)."""

    __tablename__ = "conversation_files"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_type: Mapped[str] = mapped_column(String(50), nullable=False)  # MIME type
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), server_default=func.now()
    )

    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="files")

    def __repr__(self) -> str:
        return f"<ConversationFile(id={self.id}, filename='{self.original_filename}')>"


class MessageFile(Base):
    """File attached to a specific message."""

    __tablename__ = "message_files"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_type: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), server_default=func.now()
    )

    message: Mapped["Message"] = relationship("Message", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<MessageFile(id={self.id}, filename='{self.original_filename}')>"


from app.models.conversation import Conversation  # noqa: E402
from app.models.message import Message  # noqa: E402
