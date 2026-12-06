"""Branch a long conversation and carry memory into the new chat."""

from __future__ import annotations

from typing import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings as app_settings
from app.models.conversation import Conversation
from app.models.message import Message
from app.services.conversation_persistence import touch_conversation


def build_memory_summary(
    title: str,
    messages: Sequence[Message],
    previous_summary: str | None = None,
    *,
    max_user: int = 8,
    max_assistant: int = 4,
    clip: int = 220,
) -> str:
    """Build an extractive memory block without calling an external LLM."""
    user_bits: list[str] = []
    assistant_bits: list[str] = []
    for msg in messages:
        text = " ".join((msg.content or "").split())
        if not text:
            continue
        clipped = text if len(text) <= clip else text[: clip - 1].rstrip() + "…"
        if msg.role == "user" and len(user_bits) < max_user:
            user_bits.append(f"- {clipped}")
        elif msg.role == "assistant" and len(assistant_bits) < max_assistant:
            assistant_bits.append(f"- {clipped}")

    parts = [f"Память диалога «{title}»."]
    if previous_summary and previous_summary.strip():
        parts.append("Ранее сохранённая память:")
        parts.append(previous_summary.strip())
    if user_bits:
        parts.append("Ключевые реплики пользователя:")
        parts.extend(user_bits)
    if assistant_bits:
        parts.append("Ключевые ответы ассистента:")
        parts.extend(assistant_bits[-max_assistant:])
    if len(parts) == 1:
        parts.append("Содержательных сообщений для переноса не найдено.")
    return "\n".join(parts)


async def collect_memory_chain(
    db: AsyncSession,
    conversation: Conversation,
    *,
    depth: int | None = None,
) -> list[str]:
    """Walk parent links and collect context summaries, oldest first."""
    limit = depth if depth is not None else app_settings.CONVERSATION_MEMORY_DEPTH
    chain: list[str] = []
    current = conversation
    seen: set[int] = set()
    for _ in range(max(limit, 0)):
        if current.id in seen:
            break
        seen.add(current.id)
        if current.context_summary and current.context_summary.strip():
            chain.append(current.context_summary.strip())
        if not current.parent_id:
            break
        parent = await db.get(Conversation, current.parent_id)
        if parent is None:
            break
        current = parent
    chain.reverse()
    return chain


def memory_system_prompt(summaries: Iterable[str]) -> str | None:
    blocks = [s.strip() for s in summaries if s and s.strip()]
    if not blocks:
        return None
    joined = "\n\n---\n\n".join(blocks)
    return (
        "Память предыдущих веток этого диалога. Используй её, чтобы продолжать "
        "беседу без потери сути. Не выдумывай детали, которых нет в памяти.\n\n"
        f"{joined}"
    )


async def create_branch(
    db: AsyncSession,
    source: Conversation,
    *,
    title: str | None = None,
) -> Conversation:
    """Create a child conversation that inherits memory from ``source``."""
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == source.id)
        .order_by(Message.created_at.asc())
    )
    messages = list(result.scalars().all())
    summary = build_memory_summary(
        source.title,
        messages,
        previous_summary=source.context_summary,
    )
    branch_title = (title or source.title or "Новый диалог").strip() or "Новый диалог"
    branch = Conversation(
        title=branch_title,
        parent_id=source.id,
        context_summary=summary,
    )
    db.add(branch)
    touch_conversation(branch)
    await db.flush()
    await db.refresh(branch)

    welcome = (
        f"Продолжаем диалог «{branch_title}». "
        "Я сохранил суть предыдущей беседы и готов продолжить с того места, где остановились."
    )
    db.add(
        Message(
            conversation_id=branch.id,
            role="assistant",
            content=welcome,
        )
    )
    await db.flush()
    return branch


async def load_conversation_with_messages(
    db: AsyncSession, conversation_id: int
) -> Conversation | None:
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages))
    )
    return result.scalar_one_or_none()
