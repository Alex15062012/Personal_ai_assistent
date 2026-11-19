"""File upload and download endpoints."""

import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as app_settings
from app.database import get_db
from app.models.conversation import Conversation
from app.models.file import ConversationFile, MessageFile
from app.models.message import Message
from app.schemas.file import ConversationFileRead, FileDownloadResponse, MessageFileRead
from app.utils.auth import require_auth

router = APIRouter()

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/csv",
    "text/plain",
    "application/rtf",
    "text/markdown",
    "text/x-markdown",
    "image/png",
    "image/jpeg",
    "image/webp",
}


def validate_file(file: UploadFile) -> None:
    """Validate file type and size."""
    # Check MIME type
    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{file.content_type}' is not allowed",
        )

    # Check file size
    file.file.seek(0, 2)  # Seek to end
    size = file.file.tell()
    file.file.seek(0)  # Reset position

    max_size = app_settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if size > max_size:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({size / 1024 / 1024:.1f} MB) exceeds maximum allowed ({app_settings.MAX_FILE_SIZE_MB} MB)",
        )


@router.post("/upload/conversation/{conversation_id}", response_model=ConversationFileRead)
async def upload_conversation_file(
    conversation_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a file attached to a conversation."""
    # Verify conversation exists
    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Conversation not found")

    validate_file(file)

    # Generate unique filename
    original_name = Path(file.filename or "file").name
    extension = Path(original_name).suffix.lower()
    stored_name = f"{uuid.uuid4().hex}{extension}"
    file_path = app_settings.UPLOAD_DIR / stored_name

    # Save file
    content = await file.read()
    file_path.write_bytes(content)

    # Save to database
    db_file = ConversationFile(
        conversation_id=conversation_id,
        original_filename=original_name,
        stored_filename=stored_name,
        file_path=str(file_path),
        file_size=len(content),
        file_type=file.content_type or "application/octet-stream",
    )
    db.add(db_file)
    await db.flush()
    await db.refresh(db_file)
    return db_file


@router.post("/upload/message/{message_id}", response_model=MessageFileRead)
async def upload_message_file(
    message_id: int,
    files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload one or more files attached to a specific message."""
    # Verify message exists
    result = await db.execute(select(Message).where(Message.id == message_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Message not found")

    uploaded = []
    for file in files:
        validate_file(file)

        original_name = Path(file.filename or "file").name
        extension = Path(original_name).suffix.lower()
        stored_name = f"{uuid.uuid4().hex}{extension}"
        file_path = app_settings.UPLOAD_DIR / stored_name

        content = await file.read()
        file_path.write_bytes(content)

        db_file = MessageFile(
            message_id=message_id,
            original_filename=original_name,
            stored_filename=stored_name,
            file_path=str(file_path),
            file_size=len(content),
            file_type=file.content_type or "application/octet-stream",
        )
        db.add(db_file)
        uploaded.append(db_file)

    await db.flush()
    for f in uploaded:
        await db.refresh(f)

    return uploaded


@router.get("/{file_id}/conversation", response_model=ConversationFileRead)
async def get_conversation_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get metadata for a conversation-level file."""
    result = await db.execute(select(ConversationFile).where(ConversationFile.id == file_id))
    file = result.scalar_one_or_none()

    if not file:
        raise HTTPException(status_code=404, detail="File not found")

    return file


@router.get("/{file_id}/message", response_model=MessageFileRead)
async def get_message_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get metadata for a message-level file."""
    result = await db.execute(select(MessageFile).where(MessageFile.id == file_id))
    file = result.scalar_one_or_none()

    if not file:
        raise HTTPException(status_code=404, detail="File not found")

    return file


@router.delete("/conversation/{file_id}", status_code=204)
async def delete_conversation_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a conversation-level file."""
    result = await db.execute(select(ConversationFile).where(ConversationFile.id == file_id))
    file = result.scalar_one_or_none()

    if not file:
        raise HTTPException(status_code=404, detail="File not found")

    # Remove physical file
    Path(file.file_path).unlink(missing_ok=True)
    await db.delete(file)
    await db.flush()


@router.delete("/message/{file_id}", status_code=204)
async def delete_message_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a message-level file."""
    result = await db.execute(select(MessageFile).where(MessageFile.id == file_id))
    file = result.scalar_one_or_none()

    if not file:
        raise HTTPException(status_code=404, detail="File not found")

    # Remove physical file
    Path(file.file_path).unlink(missing_ok=True)
    await db.delete(file)
    await db.flush()
