"""Tests for tool-calling orchestration (Task 4)."""

import json
from pathlib import Path

import pytest

from app.config import settings as app_settings
from app.services.tool_manager import ToolCallError, tool_manager


# --- JSON argument parsing --- #

def test_parse_valid_json():
    args = tool_manager._parse_arguments('{"file_path": "a.xlsx"}', "analyze_excel")
    assert args == {"file_path": "a.xlsx"}


def test_parse_markdown_wrapped_json():
    raw = '```json\n{"filename": "r.xlsx"}\n```'
    args = tool_manager._parse_arguments(raw, "create_excel")
    assert args["filename"] == "r.xlsx"


def test_parse_empty_arguments():
    assert tool_manager._parse_arguments("", "x") == {}


def test_parse_invalid_json_raises_retryable():
    with pytest.raises(ToolCallError) as exc:
        tool_manager._parse_arguments("not json at all", "create_excel")
    assert exc.value.retryable is True


# --- Registry exposes all documented tools --- #

def test_registry_contains_expected_tools():
    names = {t["function"]["name"] for t in tool_manager.get_tools()}
    assert {
        "analyze_excel", "create_excel", "create_word", "create_pdf",
        "analyze_document", "execute_python", "read_file", "analyze_image",
    } <= names


def test_sanitize_filename_blocks_traversal():
    assert tool_manager._sanitize_filename("../../etc/passwd") == "passwd"
    assert "/" not in tool_manager._sanitize_filename("a/b/c.xlsx")


# --- File generation produces real files + working download URLs --- #

@pytest.mark.asyncio
async def test_create_excel_tool(monkeypatch, tmp_path):
    out = await tool_manager.execute_tool(
        "create_excel",
        json.dumps({"filename": "report.xlsx", "data": [{"a": 1}, {"a": 2}]}),
    )
    data = json.loads(out)
    assert data["success"] is True
    assert data["download_url"] == "/uploads/report.xlsx"
    assert Path(data["file_path"]).exists()
    # Download URL must point at the real file location.
    assert Path(app_settings.UPLOAD_DIR / "report.xlsx").exists()


@pytest.mark.asyncio
async def test_create_word_tool():
    out = await tool_manager.execute_tool(
        "create_word",
        json.dumps({"filename": "doc.docx", "title": "T", "paragraphs": ["p1"]}),
    )
    data = json.loads(out)
    assert data["success"] is True
    assert data["download_url"] == "/uploads/doc.docx"
    assert Path(data["file_path"]).exists()


@pytest.mark.asyncio
async def test_create_pdf_tool_download_url_matches_location():
    out = await tool_manager.execute_tool(
        "create_pdf",
        json.dumps({"filename": "r.pdf", "title": "T", "content": "line1\nline2"}),
    )
    data = json.loads(out)
    assert data["success"] is True
    assert data["download_url"] == "/uploads/r.pdf"
    # The regression we fixed: file must actually live where the URL points.
    assert Path(data["file_path"]).exists()
    assert Path(app_settings.UPLOAD_DIR / "r.pdf").exists()


# --- Error handling --- #

@pytest.mark.asyncio
async def test_unknown_tool_returns_error():
    out = await tool_manager.execute_tool("nope", "{}")
    data = json.loads(out)
    assert data["success"] is False
    assert "Неизвестный" in data["error"]


@pytest.mark.asyncio
async def test_unknown_file_id_denied():
    # Unknown file_id (empty registry) -> access denied, structured error.
    out = await tool_manager.execute_tool(
        "analyze_excel", json.dumps({"file_id": "does-not-exist"}), file_registry={}
    )
    data = json.loads(out)
    assert data["success"] is False
    assert "не найден" in data["error"] or "доступ" in data["error"]


# --- Multiple tool calls (batch) --- #

@pytest.mark.asyncio
async def test_execute_multiple_tools_nested_format():
    calls = [
        {
            "id": "call_1",
            "function": {
                "name": "create_excel",
                "arguments": json.dumps({"filename": "m1.xlsx", "data": [{"x": 1}]}),
            },
        },
        {
            "id": "call_2",
            "function": {
                "name": "create_word",
                "arguments": json.dumps(
                    {"filename": "m2.docx", "title": "T", "paragraphs": ["p"]}
                ),
            },
        },
    ]
    results = await tool_manager.execute_multiple_tools(calls)
    assert len(results) == 2
    assert all(r.success for r in results)
    assert results[0].download_url == "/uploads/m1.xlsx"
    assert results[1].download_url == "/uploads/m2.docx"


@pytest.mark.asyncio
async def test_execute_multiple_tools_flat_streaming_format():
    """Streaming produces flat {id,name,arguments}; must still execute."""
    calls = [
        {
            "id": "call_1",
            "name": "create_excel",
            "arguments": json.dumps({"filename": "flat.xlsx", "data": [{"x": 1}]}),
        }
    ]
    results = await tool_manager.execute_multiple_tools(calls)
    assert len(results) == 1
    assert results[0].success is True
    assert results[0].tool_name == "create_excel"


@pytest.mark.asyncio
async def test_execute_multiple_tools_partial_failure():
    calls = [
        {
            "id": "ok",
            "function": {
                "name": "create_excel",
                "arguments": json.dumps({"filename": "ok.xlsx", "data": [{"x": 1}]}),
            },
        },
        {
            "id": "bad",
            "function": {"name": "create_excel", "arguments": "broken json"},
        },
    ]
    results = await tool_manager.execute_multiple_tools(calls)
    assert results[0].success is True
    assert results[1].success is False
