"""Unit tests for audit_runner helpers (zero API calls)."""

import json

import pytest

from app.agents.extractor_agent import validate_extracted_bill_schema
from app.services.audit_runner import extract_json_block


class _DummyToolContext:
    def __init__(self):
        self.state = {}


def test_extract_json_block_plain_and_fenced():
    assert extract_json_block('{"a": 1, "b": "ok"}') == {"a": 1, "b": "ok"}
    assert extract_json_block('```json\n{"a": 2}\n```') == {"a": 2}
    assert extract_json_block('Here is result:\n{"x": 10}\nThanks!') == {"x": 10}


def test_extract_json_block_invalid_raises():
    with pytest.raises(ValueError):
        extract_json_block("no json here at all")


def test_validate_extracted_bill_schema_saves_to_state():
    ctx = _DummyToolContext()
    payload = {
        "bill_type": "lab",
        "vendor_name": "PrimeScan Diagnostics",
        "bill_date": "2026-12-22",
        "currency": "INR",
        "line_items": [
            {
                "id": "ITEM-1",
                "description": "Lipid Profile",
                "category": "diagnostic",
                "quantity": 1,
                "unit_price": 2400,
                "billed_amount": 2400,
            }
        ],
        "subtotal": 2400,
        "tax_amount": 0,
        "grand_total": 2400,
    }
    res = validate_extracted_bill_schema(json.dumps(payload), ctx)
    assert res["valid"] is True
    assert res["line_item_count"] == 1
    assert "extracted_bill" in ctx.state
    saved = json.loads(ctx.state["extracted_bill"])
    assert saved["vendor_name"] == "PrimeScan Diagnostics"


def test_validate_extracted_bill_schema_rejects_bad_input():
    ctx = _DummyToolContext()
    res = validate_extracted_bill_schema('{"bill_type": "invalid"}', ctx)
    assert res["valid"] is False
    assert "error" in res
