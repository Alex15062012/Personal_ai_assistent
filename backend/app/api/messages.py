"""Message history endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.message import MessageCreate, MessageRead

router = APIRouter()


@router.get("/conversation/{conversation_id}", response_model=list[MessageRead])
async def get_message_history(
    conversation_id: int,
    limit: Optional[int] = None,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """Get message history for a conversation."""
    # Verify conversation exists
    result = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Conversation not found")

    query = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .options(selectinload(Message.attachments))
        .order_by(Message.created_at.asc())
        .offset(offset)
    )

    if limit:
        query = query.limit(limit)

    result = await db.execute(query)
    messages = result.scalars().all()
    return messages


@router.post("/", response_model=MessageRead, status_code=201)
async def create_message(
    data: MessageCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new message in a conversation."""
    # Verify conversation exists
    conv_result = await db.execute(
        select(Conversation).where(Conversation.id == data.conversation_id)
    )
    if not conv_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Conversation not found")

    message = Message(
        conversation_id=data.conversation_id,
        role=data.role,
        content=data.content,
        tool_calls=data.tool_calls,
        tool_responses=data.tool_responses,
    )
    db.add(message)
    await db.flush()
    result = await db.execute(
        select(Message)
        .where(Message.id == message.id)
        .options(selectinload(Message.attachments))
    )
    return result.scalar_one()


@router.patch("/{message_id}")
async def update_message(
    message_id: int,
    content: str,
    db: AsyncSession = Depends(get_db),
):
    """Update message content (for editing user messages)."""
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    message.content = content
    await db.flush()
    await db.refresh(message)
    return message


@router.delete("/{message_id}", status_code=204)
async def delete_message(
    message_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a single message."""
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    await db.delete(message)
    await db.flush()
