"""End-to-end integration tests (Task 5).

The AI provider is mocked (no live ProxyAPI key/network in CI), but everything
else is real: HTTP layer, DB, file upload, tool execution, file generation and
authenticated download. The mock extracts the uploaded file path from the
context exactly as a real model would, so the file-context injection is also
exercised.
"""

import json
import re

import pytest

from app.services.ai_provider import ai_provider


def _extract_file_id(messages: list[dict]) -> str | None:
    for m in messages:
        content = m.get("content") or ""
        if isinstance(content, str):
            match = re.search(r"file_id:\s*([^)]+)\)", content)
            if match:
                return match.group(1).strip()
    return None


class FakeAI:
    """Deterministic stand-in for the AI provider."""

    def __init__(self, plan):
        self.plan = plan
        self.calls = 0
        self.seen_messages = []

    async def chat(self, messages, tools=None, stream=False, **kwargs):
        self.calls += 1
        self.seen_messages.append(messages)
        if self.calls == 1:
            tool_calls = self.plan(messages)
            return {
                "content": None,
                "role": "assistant",
                "finish_reason": "tool_calls",
                "usage": {},
                "tool_calls": tool_calls,
            }
        return {
            "content": "Готово. Результат доступен для скачивания.",
            "role": "assistant",
            "finish_reason": "stop",
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }


async def _create_conversation(client, headers):
    resp = await client.post("/api/conversations/", headers=headers, json={"title": "T"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _upload(client, headers, conv_id, filename, content: bytes, mime: str):
    resp = await client.post(
        f"/api/files/upload/conversation/{conv_id}",
        headers=headers,
        files={"file": (filename, content, mime)},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


async def _run_chat(client, headers, conv_id, text):
    resp = await client.post(
        "/api/chat/send",
        headers=headers,
        json={"role": "user", "conversation_id": conv_id, "content": text},
    )
    return resp


async def _assert_download_works(client, headers, auth_token, download_url):
    assert download_url and download_url.startswith("/uploads/")
    # Works with header auth.
    r1 = await client.get(download_url, headers=headers)
    assert r1.status_code == 200, r1.text
    # Works with query-token link (browser-style).
    r2 = await client.get(f"{download_url}?token={auth_token}")
    assert r2.status_code == 200


@pytest.mark.asyncio
async def test_excel_analyze_then_create(client, auth_headers, auth_token, monkeypatch, sample_xlsx):
    conv_id = await _create_conversation(client, auth_headers)
    with open(sample_xlsx, "rb") as f:
        content = f.read()
    await _upload(
        client, auth_headers, conv_id, "data.xlsx", content,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    def plan(messages):
        path = _extract_file_id(messages)
        assert path, "Model was not told the uploaded file_id"
        return [
            _tool_call("c1", "analyze_excel", {"file_id": path, "analysis_type": "summary"}),
            _tool_call("c2", "create_excel", {
                "filename": "result.xlsx",
                "data": [{"metric": "rows", "value": 4}],
            }),
        ]

    fake = FakeAI(plan)
    monkeypatch.setattr(ai_provider, "chat", fake.chat)

    resp = await _run_chat(client, auth_headers, conv_id, "Проанализируй и создай отчёт")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    results = body["tool_results"]
    assert len(results) == 2
    assert results[0]["success"] is True  # analyze
    assert results[1]["success"] is True  # create
    await _assert_download_works(client, auth_headers, auth_token, results[1]["download_url"])
    # Second AI call received the tool results.
    assert fake.calls == 2


@pytest.mark.asyncio
async def test_pdf_read_then_create(client, auth_headers, auth_token, monkeypatch, sample_pdf):
    conv_id = await _create_conversation(client, auth_headers)
    with open(sample_pdf, "rb") as f:
        content = f.read()
    await _upload(client, auth_headers, conv_id, "doc.pdf", content, "application/pdf")

    def plan(messages):
        path = _extract_file_id(messages)
        return [
            _tool_call("c1", "read_file", {"file_id": path}),
            _tool_call("c2", "create_pdf", {
                "filename": "summary.pdf", "title": "Summary", "content": "ok",
            }),
        ]

    fake = FakeAI(plan)
    monkeypatch.setattr(ai_provider, "chat", fake.chat)

    resp = await _run_chat(client, auth_headers, conv_id, "Прочитай PDF и сделай резюме")
    assert resp.status_code == 200, resp.text
    results = resp.json()["tool_results"]
    assert results[0]["success"] is True
    assert "Hello PDF extraction test" in results[0]["result"]
    assert results[1]["success"] is True
    await _assert_download_works(client, auth_headers, auth_token, results[1]["download_url"])


@pytest.mark.asyncio
async def test_word_read_then_create(client, auth_headers, auth_token, monkeypatch, sample_docx):
    conv_id = await _create_conversation(client, auth_headers)
    with open(sample_docx, "rb") as f:
        content = f.read()
    await _upload(
        client, auth_headers, conv_id, "in.docx", content,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    def plan(messages):
        path = _extract_file_id(messages)
        return [
            _tool_call("c1", "read_file", {"file_id": path}),
            _tool_call("c2", "create_word", {
                "filename": "out.docx", "title": "Report", "paragraphs": ["Body"],
            }),
        ]

    fake = FakeAI(plan)
    monkeypatch.setattr(ai_provider, "chat", fake.chat)

    resp = await _run_chat(client, auth_headers, conv_id, "Прочитай Word и создай новый")
    assert resp.status_code == 200, resp.text
    results = resp.json()["tool_results"]
    assert results[0]["success"] is True
    assert "First paragraph" in results[0]["result"]
    assert results[1]["success"] is True
    await _assert_download_works(client, auth_headers, auth_token, results[1]["download_url"])


@pytest.mark.asyncio
async def test_image_analyze(client, auth_headers, monkeypatch, sample_image):
    conv_id = await _create_conversation(client, auth_headers)
    with open(sample_image, "rb") as f:
        content = f.read()
    await _upload(client, auth_headers, conv_id, "pic.png", content, "image/png")

    def plan(messages):
        path = _extract_file_id(messages)
        return [_tool_call("c1", "analyze_image", {"file_id": path, "prompt": "Что на картинке?"})]

    fake = FakeAI(plan)
    monkeypatch.setattr(ai_provider, "chat", fake.chat)

    resp = await _run_chat(client, auth_headers, conv_id, "Опиши изображение")
    assert resp.status_code == 200, resp.text
    results = resp.json()["tool_results"]
    assert results[0]["success"] is True
    meta = json.loads(results[0]["result"])
    assert meta["metadata"]["width"] == 120

