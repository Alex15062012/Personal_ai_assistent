"""Conversation CRUD endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings as app_settings
from app.database import get_db
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.conversation import (
    ConversationBranchCreate,
    ConversationCreate,
    ConversationDetail,
    ConversationList,
    ConversationRead,
    ConversationUpdate,
)
from app.services.conversation_branch import create_branch

router = APIRouter()


def _branch_suggested(message_count: int) -> bool:
    return message_count >= app_settings.CONVERSATION_BRANCH_THRESHOLD


@router.get("/", response_model=list[ConversationList])
async def list_conversations(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List all conversations with optional search by title."""
    message_count = (
        select(func.count(Message.id))
        .where(Message.conversation_id == Conversation.id)
        .correlate(Conversation)
        .scalar_subquery()
    )
    query = select(Conversation, message_count.label("message_count"))

    if search:
        query = query.where(Conversation.title.ilike(f"%{search}%"))

    query = query.order_by(Conversation.updated_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    rows = result.all()

    return [
        ConversationList(
            id=conversation.id,
            title=conversation.title,
            parent_id=conversation.parent_id,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            message_count=int(count or 0),
            branch_suggested=_branch_suggested(int(count or 0)),
        )
        for conversation, count in rows
    ]


@router.post("/", response_model=ConversationRead, status_code=201)
async def create_conversation(
    data: ConversationCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new conversation."""
    conversation = Conversation(title=data.title or "Новый диалог")
    db.add(conversation)
    await db.flush()
    await db.refresh(conversation)
    return ConversationRead(
        id=conversation.id,
        title=conversation.title,
        parent_id=conversation.parent_id,
        context_summary=conversation.context_summary,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=0,
        branch_suggested=False,
    )


@router.post("/{conversation_id}/branch", response_model=ConversationRead, status_code=201)
async def branch_conversation(
    conversation_id: int,
    data: ConversationBranchCreate | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Create a new branch that keeps memory of the current dialogue."""
    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail="Conversation not found")

    title = data.title if data and data.title else None
    branch = await create_branch(db, source, title=title)
    count_result = await db.execute(
        select(func.count(Message.id)).where(Message.conversation_id == branch.id)
    )
    message_count = int(count_result.scalar_one() or 0)
    return ConversationRead(
        id=branch.id,
        title=branch.title,
        parent_id=branch.parent_id,
        context_summary=branch.context_summary,
        created_at=branch.created_at,
        updated_at=branch.updated_at,
        message_count=message_count,
        branch_suggested=_branch_suggested(message_count),
    )


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get conversation details with messages."""
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages).selectinload(Message.attachments))
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    message_count = len(conversation.messages)
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        parent_id=conversation.parent_id,
        context_summary=conversation.context_summary,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=message_count,
        branch_suggested=_branch_suggested(message_count),
        messages=conversation.messages,
    )


@router.patch("/{conversation_id}", response_model=ConversationRead)
async def update_conversation(
    conversation_id: int,
    data: ConversationUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update conversation title."""
    result = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conversation.title = data.title
    await db.flush()
    await db.refresh(conversation)
    count_result = await db.execute(
        select(func.count(Message.id)).where(Message.conversation_id == conversation.id)
    )
    message_count = int(count_result.scalar_one() or 0)
    return ConversationRead(
        id=conversation.id,
        title=conversation.title,
        parent_id=conversation.parent_id,
        context_summary=conversation.context_summary,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=message_count,
        branch_suggested=_branch_suggested(message_count),
    )


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a conversation and all its messages."""
    result = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    await db.delete(conversation)
    await db.flush()


@router.get("/search")
async def search_conversations(
    query: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Search conversations by title."""
    result = await db.execute(
        select(Conversation)
        .where(Conversation.title.ilike(f"%{query}%"))
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    conversations = result.scalars().all()

    return [
        {
            "id": c.id,
            "title": c.title,
            "parent_id": c.parent_id,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in conversations
    ]
