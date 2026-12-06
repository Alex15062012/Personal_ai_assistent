"""Chat endpoint — handles AI chat with streaming and tool calling."""

import asyncio
import contextlib
import json
import logging
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as app_settings
from app.database import async_session_factory, get_db
from app.models.conversation import Conversation
from app.models.file import ConversationFile
from app.models.message import Message
from app.schemas.message import MessageCreate, MessageRead
from app.services.agent_loop import run_agent, run_agent_stream
from app.services.ai_provider import AIProviderError, ai_provider
from app.services.context_manager import context_manager
from app.services.conversation_branch import collect_memory_chain, memory_system_prompt
from app.services.conversation_persistence import touch_conversation
from app.services.tool_manager import ToolCallError, tool_manager

logger = logging.getLogger(__name__)

router = APIRouter()

SYSTEM_PROMPT = """Ты — универсальный AI-ассистент. Ты помогаешь пользователю решать разнообразные задачи:
- Анализировать документы, таблицы и изображения
- Выполнять вычисления и обработку данных
- Писать и редактировать тексты
- Отвечать на вопросы по загруженным файлам
- Генерировать новые документы и таблицы

Правила:
1. Отделяй подтверждённые факты от предположений
2. Если задача требует анализа файлов, сначала изучи их содержимое
3. Если недостаточно информации, задай уточняющий вопрос
4. Не выдумывай данные, значения или результаты
5. Используй инструменты (tools) когда это уместно
6. Отвечай на языке пользователя
7. Если в системном контексте есть память предыдущих веток — опирайся на неё
8. Если система просит предложить новую ветку — сделай это коротко в конце ответа"""


@router.post("/send")
async def send_message(
    data: MessageCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Send a message and receive a complete AI response (non-streaming).
    """
    return await _process_message(data, db, stream=False)


@router.post("/send/stream")
async def send_message_stream(
    data: MessageCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Send a message and receive a streamed AI response.
    """
    return await _process_message_stream(data, db)


async def _process_message(data: MessageCreate, db: AsyncSession, stream: bool) -> dict:
    """Process a chat message and return the AI response."""
    # Verify conversation exists
    result = await db.execute(
        select(Conversation).where(Conversation.id == data.conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Save user message and keep the dialogue findable in the sidebar.
    user_message = Message(
        conversation_id=data.conversation_id,
        role="user",
        content=data.content,
    )
    db.add(user_message)
    touch_conversation(conversation, data.content)
    await db.flush()
    await db.refresh(user_message)

    # Get conversation history
    history_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == data.conversation_id)
        .order_by(Message.created_at.asc())
    )
    history = history_result.scalars().all()

    # Build messages for AI (including available uploaded files)
    files = await _load_conversation_files(data.conversation_id, db)
    messages = await _build_ai_messages(history, files, conversation, db)
    file_registry = _build_file_registry(files)

    tools = _safe_get_tools()

    async def _tool_runner(tool_calls, registry):
        return await tool_manager.execute_multiple_tools(tool_calls, registry)

    # Run the multi-round agent loop.
    try:
        result = await run_agent(
            messages,
            tools,
            ai=ai_provider,
            tool_runner=_tool_runner,
            file_registry=file_registry,
        )
    except AIProviderError as e:
        raise HTTPException(status_code=500, detail=e.message)

    tool_calls_all = [c for rnd in result.tool_history for c in rnd["tool_calls"]]
    tool_results_all = result.tool_results_flat

    assistant_message = Message(
        conversation_id=data.conversation_id,
        role="assistant",
        content=result.content,
        tool_calls=json.dumps(tool_calls_all, ensure_ascii=False) if tool_calls_all else None,
        tool_responses=json.dumps(tool_results_all, ensure_ascii=False) if tool_results_all else None,
        total_tokens=result.total_tokens or None,
    )
    db.add(assistant_message)
    touch_conversation(conversation)
    await db.flush()
    await db.refresh(assistant_message)

    message_count = len(history) + 1  # history already includes the new user turn
    return {
        "message": assistant_message,
        "tool_calls": tool_calls_all,
        "tool_results": tool_results_all,
        "rounds": result.rounds,
        "stop_reason": result.stop_reason,
        "usage": {"total_tokens": result.total_tokens},
        "suggest_branch": message_count >= app_settings.CONVERSATION_BRANCH_THRESHOLD,
        "message_count": message_count,
        "branch_title": conversation.title,
    }


async def _process_message_stream(data: MessageCreate, db: AsyncSession):
    """Process a chat message with streaming response."""
    # Verify conversation exists
    result = await db.execute(
        select(Conversation).where(Conversation.id == data.conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Save the user turn before streaming starts, so a failed/aborted
    # model call still leaves the dialogue in history.
    user_message = Message(
        conversation_id=data.conversation_id,
        role="user",
        content=data.content,
    )
    db.add(user_message)
    touch_conversation(conversation, data.content)
    await db.flush()
    await db.refresh(user_message)
    await db.commit()

    # Get conversation history
    history_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == data.conversation_id)
        .order_by(Message.created_at.asc())
    )
    history = history_result.scalars().all()

    # Build messages for AI (including available uploaded files)
    files = await _load_conversation_files(data.conversation_id, db)
    messages = await _build_ai_messages(history, files, conversation, db)
    file_registry = _build_file_registry(files)
    tools = _safe_get_tools()
    history_count = len(history)
    suggest_branch = history_count >= app_settings.CONVERSATION_BRANCH_THRESHOLD

    async def _tool_runner(tool_calls, registry):
        return await tool_manager.execute_multiple_tools(tool_calls, registry)

    conversation_id = data.conversation_id

    async def _persist(parts, calls, results) -> None:
        """Save assistant output in a fresh session (stream outlives request DB)."""
        if not parts and not calls:
            return
        async with async_session_factory() as session:
            session.add(
                Message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content="".join(parts),
                    tool_calls=json.dumps(calls, ensure_ascii=False) if calls else None,
                    tool_responses=json.dumps(results, ensure_ascii=False) if results else None,
                )
            )
            conv = await session.get(Conversation, conversation_id)
            if conv is not None:
                touch_conversation(conv)
            await session.commit()

    async def generate():
        full_parts: list[str] = []
        tool_calls_all: list[dict] = []
        tool_results_all: list[dict] = []
        stop_reason = "final"
        rounds = 0
        try:
            async for event in run_agent_stream(
                messages,
                tools,
                ai=ai_provider,
                tool_runner=_tool_runner,
                file_registry=file_registry,
            ):
                etype = event.get("type")
                if etype == "content":
                    full_parts.append(event["delta"])
                    yield f"data: {json.dumps({'content': event['delta']}, ensure_ascii=False)}\n\n"
                elif etype == "tool_calls":
                    tool_calls_all.extend(event["tool_calls"])
                    yield f"data: {json.dumps({'tool_calls': event['tool_calls'], 'round': event['round']}, ensure_ascii=False)}\n\n"
                elif etype == "tool_results":
                    tool_results_all.extend(event["tool_results"])
                    yield f"data: {json.dumps({'tool_results': event['tool_results'], 'round': event['round']}, ensure_ascii=False)}\n\n"
                elif etype == "final":
                    stop_reason = event.get("stop_reason", "final")
                    rounds = event.get("rounds", 0)
                    yield f"data: {json.dumps({'done': True, 'stop_reason': stop_reason, 'rounds': rounds, 'suggest_branch': suggest_branch, 'message_count': history_count, 'branch_title': conversation.title}, ensure_ascii=False)}\n\n"
                elif etype == "error":
                    yield f"data: {json.dumps({'error': event['error']}, ensure_ascii=False)}\n\n"

            await _persist(full_parts, tool_calls_all, tool_results_all)
            yield "data: [DONE]\n\n"

        except (asyncio.CancelledError, GeneratorExit):
            # Client stopped the response (abort). Keep the partial answer.
            logger.info("Stream cancelled by client; saving partial response.")
            with contextlib.suppress(Exception):
                await _persist(full_parts, tool_calls_all, tool_results_all)
            raise
        except AIProviderError as e:
            yield f"data: {json.dumps({'error': e.message}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def _build_ai_messages(
    history: list[Message],
    files: list[ConversationFile] | None,
    conversation: Conversation,
    db: AsyncSession,
) -> list[dict]:
    """Build messages list for AI from conversation history.

    Uploaded files are advertised to the model by opaque ``file_id`` (never raw
    server paths) so it can call tools like ``read_file``/``analyze_excel``.
    The backend resolves each file_id to a path with access control.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    memory_blocks = await collect_memory_chain(db, conversation)
    memory_prompt = memory_system_prompt(memory_blocks)
    if memory_prompt:
        messages.append({"role": "system", "content": memory_prompt})

    if files:
        listing = "\n".join(
            f"- {f.original_filename} (тип: {f.file_type}, file_id: {f.stored_filename})"
            for f in files
        )
        messages.append({
            "role": "system",
            "content": (
                "Доступные загруженные файлы. Для вызова инструментов передавай "
                f"указанный file_id (не путь):\n{listing}"
            ),
        })

    threshold = app_settings.CONVERSATION_BRANCH_THRESHOLD
    if len(history) >= max(threshold - 2, 1):
        messages.append({
            "role": "system",
            "content": (
                f"В этом диалоге уже {len(history)} сообщений "
                f"(порог новой ветки — {threshold}). "
                f"В конце ответа кратко предложи открыть новую ветку "
                f"с названием «{conversation.title}»: память о беседе "
                "будет перенесена автоматически."
            ),
        })

    for msg in history:
        if msg.role in ("user", "assistant"):
            messages.append({
                "role": msg.role,
                "content": msg.content or "",
            })

    return messages


async def _load_conversation_files(
    conversation_id: int, db: AsyncSession
) -> list[ConversationFile]:
    """Load files attached to a conversation."""
    result = await db.execute(
        select(ConversationFile)
        .where(ConversationFile.conversation_id == conversation_id)
        .order_by(ConversationFile.created_at.asc())
    )
    return list(result.scalars().all())


def _build_file_registry(files: list[ConversationFile]) -> dict[str, str]:
    """Map opaque file_id (stored_filename) -> physical path for this chat.

    Only files belonging to the current conversation are included, so the
    model can never resolve a file_id outside its own scope.
    """
    return {f.stored_filename: f.file_path for f in files}


def _safe_get_tools():
    try:
        return tool_manager.get_tools()
    except Exception as e:  # pragma: no cover - defensive
        logger.warning(f"Failed to load tools: {e}")
        return None


