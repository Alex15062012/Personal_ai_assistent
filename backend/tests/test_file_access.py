"""Tests for file_id based access control (Part C)."""

import json

import pytest

from app.services.spreadsheet_processor import spreadsheet_processor
from app.services.tool_manager import tool_manager


@pytest.mark.asyncio
async def test_valid_file_id_resolves_and_reads(tmp_path):
    path = await spreadsheet_processor.create_excel(
        "data.xlsx", [{"a": 1}, {"a": 2}], output_dir=str(tmp_path)
    )
    registry = {"fid-abc": path}  # stored_filename -> physical path
    out = await tool_manager.execute_tool(
        "analyze_excel", json.dumps({"file_id": "fid-abc"}), file_registry=registry
    )
    data = json.loads(out)
    assert data["success"] is True


@pytest.mark.asyncio
async def test_unknown_file_id_rejected(tmp_path):
    out = await tool_manager.execute_tool(
        "read_file", json.dumps({"file_id": "unknown"}), file_registry={"known": "x"}
    )
    data = json.loads(out)
    assert data["success"] is False


@pytest.mark.asyncio
async def test_path_traversal_as_file_id_rejected():
    # A raw path / traversal string is not a known file_id -> rejected.
    for spoof in ["../../etc/passwd", "/etc/passwd", "C:\\Windows\\win.ini", ".."]:
        out = await tool_manager.execute_tool(
            "read_file", json.dumps({"file_id": spoof}), file_registry={"legit": "p"}
        )
        data = json.loads(out)
        assert data["success"] is False


@pytest.mark.asyncio
async def test_other_conversation_file_not_accessible(tmp_path):
    """A file_id belonging to another conversation is not in this registry."""
    other_path = await spreadsheet_processor.create_excel(
        "other.xlsx", [{"a": 1}], output_dir=str(tmp_path)
    )
    # Current conversation's registry does NOT contain the other file's id.
    my_registry = {"my-file": other_path}  # note: different id than requested
    out = await tool_manager.execute_tool(
        "analyze_excel",
        json.dumps({"file_id": "other-conversation-file"}),
        file_registry=my_registry,
    )
    data = json.loads(out)
    assert data["success"] is False


@pytest.mark.asyncio
async def test_no_registry_denies_file_tools():
    out = await tool_manager.execute_tool(
        "read_file", json.dumps({"file_id": "anything"})
    )
    data = json.loads(out)
    assert data["success"] is False
