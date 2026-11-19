"""Pydantic schemas for files."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class FileMetadata(BaseModel):
    original_filename: str
    file_size: int
    file_type: str
    stored_filename: str
    file_path: str


class ConversationFileRead(BaseModel):
    id: int
    original_filename: str
    file_size: int
    file_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageFileRead(BaseModel):
    id: int
    original_filename: str
    file_size: int
    file_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class FileDownloadResponse(BaseModel):
    file_path: str
    filename: str
    content_type: str
