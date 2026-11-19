"""Multi-round agent loop for OpenAI-compatible Tool Calling.

The loop drives an iterative model<->tools conversation:

1. Call the model with the running message list + tool definitions.
2. If the model returns no tool calls -> that is the final answer, stop.
3. Otherwise append the assistant tool-call message, execute the requested
   tools, append a ``role=tool`` result for *every* tool_call_id, and iterate.

Safety controls (all configurable, model-agnostic):
- ``max_rounds``       — cap on model<->tools iterations.
- ``max_tool_calls``   — cap on total tool executions per request.
- ``timeout``          — wall-clock budget for the whole loop.
- ``token_budget``     — cumulative token budget (exact in non-stream,
                         estimated in streaming where usage is not emitted).
- ``max_repeat``       — identical (tool + args) calls allowed before skipping
                         (protects against loops of repeated calls).

Nothing here is tied to a specific model: it relies only on the OpenAI-style
``tool_calls`` / ``role=tool`` protocol exposed via ProxyAPI.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

from app.config import settings as app_settings

logger = logging.getLogger(__name__)

# A tool runner executes a batch of (nested-format) tool calls and returns
# ToolCallResult-like objects (duck-typed: .tool_call_id/.tool_name/.success/
# .content/.error/.file_path/.download_url).
ToolRunner = Callable[[list[dict], Optional[dict]], Awaitable[list]]


@dataclass
class AgentLimits:
    max_rounds: int = 5
    max_tool_calls: int = 12
    timeout: float = 120.0
    token_budget: int = 60000
    max_repeat: int = 2

    @classmethod
    def from_settings(cls) -> "AgentLimits":
        return cls(
            max_rounds=app_settings.AGENT_MAX_ROUNDS,
            max_tool_calls=app_settings.AGENT_MAX_TOOL_CALLS,
            timeout=float(app_settings.AGENT_TIMEOUT),
            token_budget=app_settings.AGENT_TOKEN_BUDGET,
            max_repeat=app_settings.AGENT_MAX_REPEAT,
        )


@dataclass
class AgentResult:
    content: str = ""
    stop_reason: str = "final"  # final|max_rounds|max_tool_calls|timeout|token_budget|error
    rounds: int = 0
    total_tokens: int = 0
    tool_history: list[dict] = field(default_factory=list)

    @property
    def tool_results_flat(self) -> list[dict]:
        out: list[dict] = []
        for rnd in self.tool_history:
            out.extend(rnd.get("tool_results", []))
        return out


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _norm_args(raw: Any) -> str:
    """Normalize tool arguments for repeat detection."""
    if raw is None:
        return ""
    if isinstance(raw, str):
        try:
            return json.dumps(json.loads(raw), sort_keys=True, ensure_ascii=False)
        except Exception:
            return raw.strip()
    try:
        return json.dumps(raw, sort_keys=True, ensure_ascii=False)
    except Exception:
        return str(raw)


def _assistant_tool_msg(content: Optional[str], nested_calls: list[dict]) -> dict:
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [
            {
                "id": tc.get("id"),
                "type": "function",
                "function": {
                    "name": tc["function"]["name"],
                    "arguments": tc["function"].get("arguments", ""),
                },
            }
            for tc in nested_calls
        ],
    }


def _flatten(nested_calls: list[dict]) -> list[dict]:
    return [
        {
            "id": tc.get("id"),
            "name": tc["function"]["name"],
            "arguments": tc["function"].get("arguments", ""),
        }
        for tc in nested_calls
    ]


def _result_dict(r) -> dict:
    return {
        "tool_call_id": r.tool_call_id,
        "name": r.tool_name,
        "success": r.success,
        "result": r.content,
        "error": r.error,
        "file_path": r.file_path,
        "download_url": r.download_url,
    }


def _classify(
    nested_calls: list[dict],
    signatures: dict[str, int],
    tool_calls_used: int,
    limits: AgentLimits,
) -> tuple[list[dict], dict[str, str], int]:
    """Split calls into allowed vs skipped (with reason), update counters."""
    allowed: list[dict] = []
    skip_reason: dict[str, str] = {}
    for tc in nested_calls:
        tcid = tc.get("id")
        name = tc["function"]["name"]
        sig = name + "|" + _norm_args(tc["function"].get("arguments"))
        signatures[sig] = signatures.get(sig, 0) + 1
        if signatures[sig] > limits.max_repeat:
            skip_reason[tcid] = "Повторный идентичный вызов инструмента пропущен"
        elif tool_calls_used >= limits.max_tool_calls:
            skip_reason[tcid] = "Достигнут лимит количества вызовов инструментов"
        else:
            allowed.append(tc)
            tool_calls_used += 1
    return allowed, skip_reason, tool_calls_used


def _assemble_round(
    nested_calls: list[dict],
    results: list,
    skip_reason: dict[str, str],
) -> tuple[list[dict], list[dict]]:
    """Build (round_results, tool_messages). Every tool_call_id gets a reply."""
    by_id = {r.tool_call_id: r for r in results}
    round_results: list[dict] = []
    tool_messages: list[dict] = []
    for tc in nested_calls:
        tcid = tc.get("id")
        name = tc["function"]["name"]
        if tcid in by_id:
            r = by_id[tcid]
            content = r.content or json.dumps(
                {"success": r.success, "error": r.error}, ensure_ascii=False
            )
            round_results.append(_result_dict(r))
        else:
            reason = skip_reason.get(tcid, "Вызов пропущен")
            content = json.dumps({"success": False, "error": reason}, ensure_ascii=False)
            round_results.append({
                "tool_call_id": tcid, "name": name, "success": False,
                "result": content, "error": reason,
                "file_path": None, "download_url": None,
            })
        tool_messages.append({"role": "tool", "tool_call_id": tcid, "content": content})
    return round_results, tool_messages


def _estimate_tokens(messages: list[dict]) -> int:
    chars = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            chars += len(c)
        elif isinstance(c, list):
            chars += sum(len(str(p)) for p in c)
    return chars // 4


def _accumulate_stream_tool_calls(delta: dict, buf: dict[int, dict]) -> None:
    for tc in delta.get("tool_calls") or []:
        idx = tc.get("index", 0)
        slot = buf.setdefault(idx, {"id": None, "name": "", "arguments": ""})
        if tc.get("id"):
            slot["id"] = tc["id"]
        func = tc.get("function") or {}
        if func.get("name"):
            slot["name"] = func["name"]
        if func.get("arguments"):
            slot["arguments"] += func["arguments"]


def _buf_to_nested(buf: dict[int, dict]) -> list[dict]:
    return [
        {
            "id": buf[i]["id"],
            "type": "function",
            "function": {"name": buf[i]["name"], "arguments": buf[i]["arguments"]},
        }
        for i in sorted(buf)
        if buf[i]["name"]
    ]


# --------------------------------------------------------------------------- #
#  Non-streaming loop
# --------------------------------------------------------------------------- #

async def run_agent(
    messages: list[dict],
    tools: Optional[list[dict]],
    *,
    ai,
    tool_runner: ToolRunner,
    limits: Optional[AgentLimits] = None,
    file_registry: Optional[dict[str, str]] = None,
) -> AgentResult:
    """Run the multi-round loop and return the final answer (non-streaming)."""
    limits = limits or AgentLimits.from_settings()
    convo = list(messages)
    history: list[dict] = []
    signatures: dict[str, int] = {}
    total_tokens = 0
    tool_calls_used = 0
    start = asyncio.get_event_loop().time()
    stop_reason = "final"

    for rnd in range(limits.max_rounds):
        if asyncio.get_event_loop().time() - start > limits.timeout:
            stop_reason = "timeout"
            break

        resp = await ai.chat(messages=convo, tools=tools, stream=False)
        total_tokens += (resp.get("usage") or {}).get("total_tokens") or 0
        tcs_flat = resp.get("tool_calls") or []
        content = resp.get("content")

        if not tcs_flat:
            return AgentResult(
                content=content or "", stop_reason="final",
                rounds=len(history), total_tokens=total_tokens, tool_history=history,
            )

        nested = _to_nested(tcs_flat)
        convo.append(_assistant_tool_msg(content, nested))
        allowed, skip_reason, tool_calls_used = _classify(
            nested, signatures, tool_calls_used, limits
        )
        results = await tool_runner(allowed, file_registry) if allowed else []
        round_results, tool_messages = _assemble_round(nested, results, skip_reason)
        convo.extend(tool_messages)
        history.append({
            "round": rnd, "tool_calls": _flatten(nested), "tool_results": round_results,
        })

        if total_tokens > limits.token_budget:
            stop_reason = "token_budget"
            break
        if tool_calls_used >= limits.max_tool_calls:
            stop_reason = "max_tool_calls"
            break
    else:
        stop_reason = "max_rounds"

    # Loop stopped on a limit — request a final answer without tools.
    final_content = ""
    try:
        final = await ai.chat(messages=convo, tools=None, stream=False)
        total_tokens += (final.get("usage") or {}).get("total_tokens") or 0
        final_content = final.get("content") or ""
    except Exception as e:  # pragma: no cover - defensive
        logger.error(f"Agent final call failed: {e}")
        final_content = "Не удалось сформировать финальный ответ после лимита раундов."

    return AgentResult(
        content=final_content, stop_reason=stop_reason, rounds=len(history),
        total_tokens=total_tokens, tool_history=history,
    )


def _to_nested(tcs: list[dict]) -> list[dict]:
    """Normalize provider tool_calls (already nested) into our nested shape."""
    nested = []
    for tc in tcs:
        func = tc.get("function") or {}
        nested.append({
            "id": tc.get("id"),
            "type": "function",
            "function": {
                "name": func.get("name") or tc.get("name", ""),
                "arguments": func.get("arguments") if func.get("arguments") is not None
                else tc.get("arguments", ""),
            },
        })
    return nested


# --------------------------------------------------------------------------- #
#  Streaming loop (yields event dicts)
# --------------------------------------------------------------------------- #

async def run_agent_stream(
    messages: list[dict],
    tools: Optional[list[dict]],
    *,
    ai,
    tool_runner: ToolRunner,
    limits: Optional[AgentLimits] = None,
    file_registry: Optional[dict[str, str]] = None,
) -> AsyncIterator[dict]:
    """Run the loop and yield events.

    Event types: ``content`` {delta}, ``tool_calls`` {round, tool_calls},
    ``tool_results`` {round, tool_results}, ``final`` {content, stop_reason,
    rounds, tool_history}, ``error`` {error}.
    """
    limits = limits or AgentLimits.from_settings()
    convo = list(messages)
    history: list[dict] = []
    signatures: dict[str, int] = {}
    tool_calls_used = 0
    start = asyncio.get_event_loop().time()
    stop_reason = "max_rounds"

    try:
        for rnd in range(limits.max_rounds):
            if asyncio.get_event_loop().time() - start > limits.timeout:
                stop_reason = "timeout"
                break

            stream = await ai.chat(messages=convo, tools=tools, stream=True)
            parts: list[str] = []
            buf: dict[int, dict] = {}
            async for chunk in stream:
                try:
                    data = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                choices = data.get("choices") or [{}]
                delta = choices[0].get("delta") or {}
                if delta.get("content"):
                    parts.append(delta["content"])
                    yield {"type": "content", "delta": delta["content"]}
                if delta.get("tool_calls"):
                    _accumulate_stream_tool_calls(delta, buf)

            content = "".join(parts)
            nested = _buf_to_nested(buf)

            if not nested:
                yield {
                    "type": "final", "content": content, "stop_reason": "final",
                    "rounds": len(history), "tool_history": history,
                }
                return

            yield {"type": "tool_calls", "round": rnd, "tool_calls": _flatten(nested)}
            convo.append(_assistant_tool_msg(content, nested))
            allowed, skip_reason, tool_calls_used = _classify(
                nested, signatures, tool_calls_used, limits
            )
            results = await tool_runner(allowed, file_registry) if allowed else []
            round_results, tool_messages = _assemble_round(nested, results, skip_reason)
            convo.extend(tool_messages)
            history.append({
                "round": rnd, "tool_calls": _flatten(nested),
                "tool_results": round_results,
            })
            yield {"type": "tool_results", "round": rnd, "tool_results": round_results}

            if _estimate_tokens(convo) > limits.token_budget:
                stop_reason = "token_budget"
                break
            if tool_calls_used >= limits.max_tool_calls:
                stop_reason = "max_tool_calls"
                break

        # Limit reached — stream a final answer without tools.
        final_parts: list[str] = []
        stream = await ai.chat(messages=convo, tools=None, stream=True)
        async for chunk in stream:
            try:
                data = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            delta = (data.get("choices") or [{}])[0].get("delta") or {}
            if delta.get("content"):
                final_parts.append(delta["content"])
                yield {"type": "content", "delta": delta["content"]}

        yield {
            "type": "final", "content": "".join(final_parts),
            "stop_reason": stop_reason, "rounds": len(history),
            "tool_history": history,
        }

    except asyncio.CancelledError:
        # Client disconnected / generation stopped — propagate cleanly.
        logger.info("Agent stream cancelled by client.")
        raise
    except Exception as e:
        logger.error(f"Agent stream error: {e}", exc_info=True)
        yield {"type": "error", "error": str(e)}
