"""
Tests for the Tableau TWB extractor.

Uses tableau_workbooks/extractor_test.twb for parsing tests.
"""

from pathlib import Path

import pytest

from app import (
    extract_twb_bytes,
    load_lookup_table,
    parse_datasources_and_fields,
)

SAMPLE_TWB = Path(__file__).resolve().parent.parent / "tableau_workbooks" / "extractor_test.twb"


def test_sample_twb_exists():
    assert SAMPLE_TWB.exists(), f"Sample workbook missing: {SAMPLE_TWB}"


def test_extract_twb_bytes_twb():
    """Plain .twb is returned as-is."""
    raw = b"<?xml version='1.0'?><workbook/>"
    name, out = extract_twb_bytes("foo.twb", raw)
    assert name == "foo.twb"
    assert out == raw


def test_load_lookup_table_returns_rules():
    """load_lookup_table returns list of rules with term, xpath, allowed_attributes, output_columns."""
    rules = load_lookup_table()
    assert isinstance(rules, list)
    assert len(rules) >= 1
    for r in rules:
        assert "term" in r and "xpath" in r
        assert "allowed_attributes" in r and isinstance(r["allowed_attributes"], list)
        assert "output_columns" in r and isinstance(r["output_columns"], list)


def test_parse_datasources_and_fields_sample():
    """Sample workbook yields datasource and field rows with expected columns."""
    twb_bytes = SAMPLE_TWB.read_bytes()
    rows = parse_datasources_and_fields(twb_bytes, upload_id="1")
    assert isinstance(rows, list)
    for row in rows:
        assert row.keys() >= {"upload_id", "datasource_caption", "field_name", "datatype"}
        assert row["upload_id"] == "1"
    # Should have at least one datasource (e.g. Sample - Superstore) and multiple fields
    captions = {r["datasource_caption"] for r in rows if r["datasource_caption"]}
    assert len(captions) >= 1
    names = [r["field_name"] for r in rows if r["field_name"]]
    assert len(names) >= 1
