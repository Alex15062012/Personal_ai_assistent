"""End-to-end SSE streaming tests (Part D).

The AI provider is replaced with a streaming fake that emits OpenAI-style
chunks. Everything else (HTTP, SSE framing, agent loop, tool execution, DB)
is real.
"""

import json

import pytest

from app.services.agent_loop import AgentLimits, run_agent_stream
from app.services.ai_provider import AIProvider, AIProviderError, ai_provider


# --- OpenAI-style streaming chunk builders --- #

def c_content(text):
    return {"choices": [{"delta": {"content": text}}]}


def c_tool_start(index, cid, name, args_fragment=""):
    return {"choices": [{"delta": {"tool_calls": [
        {"index": index, "id": cid,
         "function": {"name": name, "arguments": args_fragment}}
    ]}}]}


def c_tool_args(index, fragment):
    return {"choices": [{"delta": {"tool_calls": [
        {"index": index, "function": {"arguments": fragment}}
    ]}}]}


class StreamingFakeAI:
    def __init__(self, scripts, raise_first=False):
        self.scripts = scripts
        self.calls = 0
        self.raise_first = raise_first

    async def chat(self, messages, tools=None, stream=False):
        idx = min(self.calls, len(self.scripts) - 1)
        self.calls += 1
        if self.raise_first and self.calls == 1:
            raise AIProviderError("upstream failure", status_code=502)
        script = self.scripts[idx]

        async def gen():
            for chunk in script:
                yield json.dumps(chunk)

        return gen()


async def _collect_sse(client, headers, conv_id, text):
    events = []
    done = False
    async with client.stream(
        "POST", "/api/chat/send/stream", headers=headers,
        json={"role": "user", "conversation_id": conv_id, "content": text},
    ) as resp:
        assert resp.status_code == 200
        async for line in resp.aiter_lines():
            if not line.startswith("data: "):
                continue
            payload = line[len("data: "):]
            if payload == "[DONE]":
                done = True
                continue
            events.append(json.loads(payload))
    return events, done


async def _new_conv(client, headers):
    r = await client.post("/api/conversations/", headers=headers, json={"title": "S"})
    assert r.status_code == 201
    return r.json()["id"]


def _text(events):
    return "".join(e["content"] for e in events if "content" in e)


# --- Tests --- #

@pytest.mark.asyncio
async def test_stream_plain(client, auth_headers, monkeypatch):
    fake = StreamingFakeAI([[c_content("Hello "), c_content("world")]])
    monkeypatch.setattr(ai_provider, "chat", fake.chat)
    conv = await _new_conv(client, auth_headers)
    events, done = await _collect_sse(client, auth_headers, conv, "hi")
    assert done is True
    assert _text(events) == "Hello world"
    assert any(e.get("done") for e in events)
    assert not any("tool_calls" in e for e in events)


@pytest.mark.asyncio
async def test_stream_single_tool(client, auth_headers, monkeypatch):
    fake = StreamingFakeAI([
        [  # round 0: one tool call, arguments split across chunks
            c_tool_start(0, "c1", "create_excel", '{"filename": "s.xlsx",'),
            c_tool_args(0, ' "data": [{"a": 1}]}'),
        ],
        [c_content("Готово")],  # round 1: final text
    ])
    monkeypatch.setattr(ai_provider, "chat", fake.chat)
    conv = await _new_conv(client, auth_headers)
    events, done = await _collect_sse(client, auth_headers, conv, "make excel")
    assert done is True
    tool_calls_ev = [e for e in events if "tool_calls" in e]
    tool_results_ev = [e for e in events if "tool_results" in e]
    assert len(tool_calls_ev) == 1
    assert tool_results_ev[0]["tool_results"][0]["success"] is True
    assert tool_results_ev[0]["tool_results"][0]["download_url"] == "/uploads/s.xlsx"
    assert "Готово" in _text(events)


@pytest.mark.asyncio
async def test_stream_multiple_tools_one_round(client, auth_headers, monkeypatch):
    fake = StreamingFakeAI([
        [
            c_tool_start(0, "c1", "create_excel", '{"filename": "a.xlsx", "data": [{"x": 1}]}'),
            c_tool_start(1, "c2", "create_word",
                         '{"filename": "b.docx", "title": "T", "paragraphs": ["p"]}'),
        ],
        [c_content("Два файла созданы")],
    ])
    monkeypatch.setattr(ai_provider, "chat", fake.chat)
    conv = await _new_conv(client, auth_headers)
    events, done = await _collect_sse(client, auth_headers, conv, "make two")
    results = [e for e in events if "tool_results" in e][0]["tool_results"]
    assert len(results) == 2
    assert all(r["success"] for r in results)


@pytest.mark.asyncio
async def test_stream_multiple_rounds(client, auth_headers, monkeypatch):
    fake = StreamingFakeAI([
        [c_tool_start(0, "c1", "create_excel", '{"filename": "r1.xlsx", "data": [{"x": 1}]}')],
        [c_tool_start(0, "c2", "create_word",
                      '{"filename": "r2.docx", "title": "T", "paragraphs": ["p"]}')],
        [c_content("Финал")],
    ])
    monkeypatch.setattr(ai_provider, "chat", fake.chat)
    conv = await _new_conv(client, auth_headers)
    events, done = await _collect_sse(client, auth_headers, conv, "multi round")
    rounds = [e["round"] for e in events if "tool_results" in e]
    assert rounds == [0, 1]
    assert "Финал" in _text(events)
    assert fake.calls == 3


@pytest.mark.asyncio
async def test_stream_error_mid_stream(client, auth_headers, monkeypatch):
    fake = StreamingFakeAI([[c_content("never")]], raise_first=True)
    monkeypatch.setattr(ai_provider, "chat", fake.chat)
    conv = await _new_conv(client, auth_headers)
    events, done = await _collect_sse(client, auth_headers, conv, "boom")
    assert done is True  # stream still terminates cleanly with [DONE]
    assert any("error" in e for e in events)


@pytest.mark.asyncio
async def test_stream_cancellation_clean_teardown(monkeypatch):
    """Consumer stops early; the agent generator closes without leaking."""
    fake = StreamingFakeAI([[c_content("a"), c_content("b"), c_content("c")]])

    async def runner(calls, reg):
        return []

    gen = run_agent_stream(
        [{"role": "user", "content": "x"}], tools=[], ai=fake,
        tool_runner=runner, limits=AgentLimits(),
    )
    first = await gen.__anext__()
    assert first["type"] == "content"
    # Simulate client disconnect / stop generation.
    await gen.aclose()  # must not raise
