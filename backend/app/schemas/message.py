"""Pydantic schemas for messages."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class MessageBase(BaseModel):
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: Optional[str] = None


class MessageCreate(MessageBase):
    conversation_id: int
    tool_calls: Optional[str] = None
    tool_responses: Optional[str] = None


class MessageRead(MessageBase):
    id: int
    conversation_id: int
    created_at: datetime
    tool_calls: Optional[str] = None
    tool_responses: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    attachments: List["MessageFileRead"] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class MessageFileRead(BaseModel):
    id: int
    original_filename: str
    stored_filename: str
    file_size: int
    file_type: str

    model_config = {"from_attributes": True}
