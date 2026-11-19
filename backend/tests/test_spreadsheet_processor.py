"""Tests for Excel/CSV processing."""

from pathlib import Path

import pytest

from app.services.spreadsheet_processor import spreadsheet_processor


@pytest.mark.asyncio
async def test_read_excel(sample_xlsx):
    result = await spreadsheet_processor.read_file(sample_xlsx)
    assert "sheets" in result
    sheet = next(iter(result["sheets"].values()))
    assert sheet["rows"] == 4
    assert "product" in sheet["column_names"]


@pytest.mark.asyncio
async def test_analyze_duplicates(sample_xlsx):
    result = await spreadsheet_processor.analyze(sample_xlsx, "duplicates")
    # Row ("A", 10, 1.5) appears twice.
    assert result["duplicate_count"] >= 2


@pytest.mark.asyncio
async def test_analyze_summary(sample_xlsx):
    result = await spreadsheet_processor.analyze(sample_xlsx, "summary")
    assert result["rows"] == 4
    assert "qty" in result["numeric_columns"]


@pytest.mark.asyncio
async def test_create_excel(tmp_path):
    data = [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
    out = await spreadsheet_processor.create_excel(
        "out.xlsx", data, output_dir=str(tmp_path)
    )
    assert Path(out).exists()
    # Round-trip.
    rt = await spreadsheet_processor.read_file(out)
    sheet = next(iter(rt["sheets"].values()))
    assert sheet["rows"] == 2
