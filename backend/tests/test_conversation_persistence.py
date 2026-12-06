"""Conversation save / title / restore behaviour."""

import json

import pytest

from app.services.ai_provider import ai_provider
from app.services.conversation_persistence import make_conversation_title


def test_make_conversation_title_truncates():
    assert make_conversation_title("  Привет   мир  ") == "Привет мир"
    long = "а" * 80
    titled = make_conversation_title(long, max_len=60)
    assert titled.endswith("…")
    assert len(titled) == 60


@pytest.mark.asyncio
async def test_list_conversations_includes_message_count(client, auth_headers, monkeypatch):
    fake_chunks = [
        {"choices": [{"delta": {"content": "Ответ"}}]},
    ]

    class FakeAI:
        async def chat(self, messages, tools=None, stream=False):
            async def gen():
                for chunk in fake_chunks:
                    yield json.dumps(chunk)

            return gen()

    monkeypatch.setattr(ai_provider, "chat", FakeAI().chat)

    created = await client.post(
        "/api/conversations/",
        headers=auth_headers,
        json={"title": "Новый диалог"},
    )
    assert created.status_code == 201
    conv_id = created.json()["id"]

    async with client.stream(
        "POST",
        "/api/chat/send/stream",
        headers=auth_headers,
        json={"role": "user", "conversation_id": conv_id, "content": "Сохрани этот диалог"},
    ) as resp:
        assert resp.status_code == 200
        async for _ in resp.aiter_lines():
            pass

    listed = await client.get("/api/conversations/", headers=auth_headers)
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) >= 1
    item = next(c for c in items if c["id"] == conv_id)
    assert item["title"] == "Сохрани этот диалог"
    assert item["message_count"] >= 2

    history = await client.get(
        f"/api/messages/conversation/{conv_id}",
        headers=auth_headers,
    )
    assert history.status_code == 200
    messages = history.json()
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Сохрани этот диалог"
    assert any(m["role"] == "assistant" and m["content"] for m in messages)


@pytest.mark.asyncio
async def test_user_message_saved_even_if_model_fails(client, auth_headers, monkeypatch):
    from app.services.ai_provider import AIProviderError

    async def boom(*args, **kwargs):
        raise AIProviderError("upstream failure", status_code=502)

    monkeypatch.setattr(ai_provider, "chat", boom)

    created = await client.post(
        "/api/conversations/",
        headers=auth_headers,
        json={"title": "Новый диалог"},
    )
    conv_id = created.json()["id"]

    async with client.stream(
        "POST",
        "/api/chat/send/stream",
        headers=auth_headers,
        json={"role": "user", "conversation_id": conv_id, "content": "Не потеряй меня"},
    ) as resp:
        assert resp.status_code == 200
        async for _ in resp.aiter_lines():
            pass

    history = await client.get(
        f"/api/messages/conversation/{conv_id}",
        headers=auth_headers,
    )
    assert history.status_code == 200
    messages = history.json()
    assert any(m["role"] == "user" and m["content"] == "Не потеряй меня" for m in messages)

    listed = await client.get("/api/conversations/", headers=auth_headers)
    item = next(c for c in listed.json() if c["id"] == conv_id)
    assert item["title"] == "Не потеряй меня"
