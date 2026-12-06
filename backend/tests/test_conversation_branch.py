"""Conversation branching and memory carry-over."""

import pytest

from app.services.conversation_branch import build_memory_summary, memory_system_prompt
from app.models.message import Message


def test_build_memory_summary_includes_user_turns():
    messages = [
        Message(role="user", content="Нужен отчёт по продажам"),
        Message(role="assistant", content="Могу собрать таблицу."),
        Message(role="user", content="Возьми данные за март"),
    ]
    summary = build_memory_summary("Продажи", messages, previous_summary="Старый контекст")
    assert "Продажи" in summary
    assert "отчёт по продажам" in summary
    assert "Старый контекст" in summary
    prompt = memory_system_prompt([summary])
    assert prompt is not None
    assert "Память предыдущих веток" in prompt


@pytest.mark.asyncio
async def test_branch_keeps_title_and_memory(client, auth_headers):
    created = await client.post(
        "/api/conversations/",
        headers=auth_headers,
        json={"title": "План отпуска"},
    )
    assert created.status_code == 201
    conv_id = created.json()["id"]

    for text in ["Хочу в Сочи", "На две недели", "Бюджет 100 тысяч"]:
        msg = await client.post(
            "/api/messages/",
            headers=auth_headers,
            json={"conversation_id": conv_id, "role": "user", "content": text},
        )
        assert msg.status_code == 201

    branched = await client.post(
        f"/api/conversations/{conv_id}/branch",
        headers=auth_headers,
        json={},
    )
    assert branched.status_code == 201
    body = branched.json()
    assert body["title"] == "План отпуска"
    assert body["parent_id"] == conv_id
    assert body["context_summary"]
    assert "Сочи" in body["context_summary"]

    history = await client.get(
        f"/api/messages/conversation/{body['id']}",
        headers=auth_headers,
    )
    assert history.status_code == 200
    messages = history.json()
    assert messages
    assert messages[0]["role"] == "assistant"
    assert "Продолжаем диалог" in (messages[0]["content"] or "")


@pytest.mark.asyncio
async def test_list_marks_branch_suggested(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        "app.api.conversations.app_settings.CONVERSATION_BRANCH_THRESHOLD",
        3,
    )
    created = await client.post(
        "/api/conversations/",
        headers=auth_headers,
        json={"title": "Длинный чат"},
    )
    conv_id = created.json()["id"]
    for i in range(3):
        await client.post(
            "/api/messages/",
            headers=auth_headers,
            json={"conversation_id": conv_id, "role": "user", "content": f"msg {i}"},
        )

    listed = await client.get("/api/conversations/", headers=auth_headers)
    item = next(c for c in listed.json() if c["id"] == conv_id)
    assert item["message_count"] == 3
    assert item["branch_suggested"] is True
