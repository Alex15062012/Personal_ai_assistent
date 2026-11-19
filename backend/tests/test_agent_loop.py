"""Tests for the multi-round agent loop (Part B)."""

import json
from dataclasses import dataclass
from typing import Optional

import pytest

from app.services.agent_loop import AgentLimits, run_agent


# --- Fakes --- #

@dataclass
class FakeResult:
    tool_call_id: str
    tool_name: str
    success: bool = True
    content: str = '{"success": true}'
    error: Optional[str] = None
    file_path: Optional[str] = None
    download_url: Optional[str] = None


class RunnerSpy:
    def __init__(self):
        self.total_executed = 0
        self.batches = 0

    async def __call__(self, tool_calls, registry):
        self.batches += 1
        self.total_executed += len(tool_calls)
        return [
            FakeResult(tool_call_id=tc["id"], tool_name=tc["function"]["name"])
            for tc in tool_calls
        ]


class ScriptedAI:
    """Returns pre-scripted non-stream responses per call."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = 0

    async def chat(self, messages, tools=None, stream=False):
        idx = min(self.calls, len(self.responses) - 1)
        self.calls += 1
        return self.responses[idx]


def tc(cid, name, args):
    return {"id": cid, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def resp(content=None, tool_calls=None, tokens=0):
    return {"content": content, "tool_calls": tool_calls or [],
            "usage": {"total_tokens": tokens}}


# --- Tests --- #

@pytest.mark.asyncio
async def test_no_tools_final_immediately():
    ai = ScriptedAI([resp(content="Just an answer")])
    runner = RunnerSpy()
    result = await run_agent([{"role": "user", "content": "hi"}], tools=[], ai=ai,
                             tool_runner=runner)
    assert result.content == "Just an answer"
    assert result.stop_reason == "final"
    assert result.rounds == 0
    assert runner.total_executed == 0
    assert ai.calls == 1


@pytest.mark.asyncio
async def test_single_round():
    ai = ScriptedAI([
        resp(tool_calls=[tc("c1", "create_excel", {"filename": "a.xlsx"})], tokens=10),
        resp(content="Done", tokens=5),
    ])
    runner = RunnerSpy()
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner)
    assert result.stop_reason == "final"
    assert result.rounds == 1
    assert result.content == "Done"
    assert runner.total_executed == 1
    assert result.total_tokens == 15


@pytest.mark.asyncio
async def test_multi_round_final():
    ai = ScriptedAI([
        resp(tool_calls=[tc("c1", "read_file", {"file_id": "f1"})]),
        resp(tool_calls=[tc("c2", "create_excel", {"filename": "r.xlsx"})]),
        resp(content="All done"),
    ])
    runner = RunnerSpy()
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner)
    assert result.rounds == 2
    assert result.stop_reason == "final"
    assert result.content == "All done"
    assert len(result.tool_history) == 2
    assert runner.total_executed == 2
    assert ai.calls == 3


@pytest.mark.asyncio
async def test_max_rounds_cap():
    # Model never stops calling tools.
    always = resp(content="working", tool_calls=[tc("c", "create_excel", {"filename": "x"})])
    ai = ScriptedAI([always])
    runner = RunnerSpy()
    limits = AgentLimits(max_rounds=3, max_tool_calls=99, timeout=60,
                         token_budget=10**9, max_repeat=99)
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner, limits=limits)
    assert result.stop_reason == "max_rounds"
    assert result.rounds == 3
    assert runner.total_executed == 3  # one per round


@pytest.mark.asyncio
async def test_max_tool_calls_cap():
    five = resp(tool_calls=[tc(f"c{i}", "create_excel", {"filename": f"{i}"}) for i in range(5)])
    ai = ScriptedAI([five])
    runner = RunnerSpy()
    limits = AgentLimits(max_rounds=10, max_tool_calls=12, timeout=60,
                         token_budget=10**9, max_repeat=99)
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner, limits=limits)
    assert result.stop_reason == "max_tool_calls"
    assert runner.total_executed == 12  # exactly capped


@pytest.mark.asyncio
async def test_repeat_guard_skips_identical_calls():
    # Identical (name+args) call every round; ids differ.
    def same_round(n):
        return resp(tool_calls=[tc(f"id{n}", "read_file", {"file_id": "same"})])
    ai = ScriptedAI([same_round(0), same_round(1), same_round(2), same_round(3),
                     resp(content="end")])
    runner = RunnerSpy()
    limits = AgentLimits(max_rounds=4, max_tool_calls=99, timeout=60,
                         token_budget=10**9, max_repeat=2)
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner, limits=limits)
    # Only the first 2 identical calls execute; the rest are skipped.
    assert runner.total_executed == 2
    skipped_errors = [
        r["error"] for rnd in result.tool_history for r in rnd["tool_results"]
        if not r["success"]
    ]
    assert any("Повтор" in (e or "") for e in skipped_errors)


@pytest.mark.asyncio
async def test_timeout_stops_loop():
    ai = ScriptedAI([
        resp(tool_calls=[tc("c", "create_excel", {"filename": "x"})]),
        resp(content="late"),
    ])
    runner = RunnerSpy()
    limits = AgentLimits(max_rounds=5, max_tool_calls=99, timeout=-1,
                         token_budget=10**9, max_repeat=99)
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner, limits=limits)
    assert result.stop_reason == "timeout"
    assert result.rounds == 0


@pytest.mark.asyncio
async def test_token_budget_stops_loop():
    ai = ScriptedAI([
        resp(tool_calls=[tc("c", "create_excel", {"filename": "x"})], tokens=100000),
        resp(content="after"),
    ])
    runner = RunnerSpy()
    limits = AgentLimits(max_rounds=5, max_tool_calls=99, timeout=60,
                         token_budget=60000, max_repeat=99)
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner, limits=limits)
    assert result.stop_reason == "token_budget"


@pytest.mark.asyncio
async def test_every_tool_call_gets_a_reply():
    """OpenAI requires a tool reply per tool_call_id even when skipped."""
    ai = ScriptedAI([
        resp(tool_calls=[tc("a", "create_excel", {"filename": "1"}),
                         tc("b", "create_excel", {"filename": "2"})]),
        resp(content="ok"),
    ])
    runner = RunnerSpy()
    result = await run_agent([{"role": "user", "content": "x"}], tools=[], ai=ai,
                             tool_runner=runner)
    ids = {r["tool_call_id"] for r in result.tool_history[0]["tool_results"]}
    assert ids == {"a", "b"}
