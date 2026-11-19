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
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationList(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = Field(default=0)

    model_config = {"from_attributes": True}


class ConversationDetail(ConversationRead):
    messages: List["MessageRead"] = Field(default_factory=list)
