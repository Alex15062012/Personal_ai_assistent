"""Pydantic schemas for conversations."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: Optional[str] = Field(default="Новый диалог", max_length=500)


class ConversationUpdate(BaseModel):
    title: str = Field(..., max_length=500)


class ConversationRead(BaseModel):
    id: int
    title: str
    parent_id: Optional[int] = None
    context_summary: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = Field(default=0)
    branch_suggested: bool = False

    model_config = {"from_attributes": True}


class ConversationList(BaseModel):
    id: int
    title: str
    parent_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = Field(default=0)
    branch_suggested: bool = False

    model_config = {"from_attributes": True}


class ConversationDetail(ConversationRead):
    messages: List["MessageRead"] = Field(default_factory=list)


class ConversationBranchCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)


from app.schemas.message import MessageRead  # noqa: E402

ConversationDetail.model_rebuild()
