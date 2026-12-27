"""Agent 2A (Parallel Branch): Deterministic math, duplicate, and phantom-fee auditor."""

from __future__ import annotations

import json
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools import ToolContext

from app.config import settings
from app.tools.math_tools import (
    detect_duplicate_and_phantom_charges,
    verify_line_item_arithmetic,
)


def _get_extracted_bill(tool_context: ToolContext) -> dict[str, Any]:
    """Read and parse extracted_bill from ADK session state."""
    from app.services.audit_runner import extract_json_block

    raw = tool_context.state.get("extracted_bill")
    if raw is None:
        raise ValueError("extracted_bill is missing from session state.")
    return extract_json_block(raw)


def verify_bill_arithmetic_tool(tool_context: ToolContext) -> dict[str, Any]:
    """Run deterministic line-item arithmetic, subtotal, tax, and grand total verification on the extracted bill."""
    try:
        bill = _get_extracted_bill(tool_context)
        return verify_line_item_arithmetic(
            line_items_json=json.dumps(bill.get("line_items", [])),
            stated_subtotal=float(bill.get("subtotal", 0.0) or 0.0),
            stated_tax=float(bill.get("tax_amount", 0.0) or 0.0),
            stated_grand_total=float(bill.get("grand_total", 0.0) or 0.0),
        )
    except Exception as exc:
        return {"has_errors": False, "error": str(exc), "line_item_errors": []}


def detect_duplicates_and_phantoms_tool(tool_context: ToolContext) -> dict[str, Any]:
    """Detect duplicate line items and phantom/unbundled fees on the extracted bill."""
    try:
        bill = _get_extracted_bill(tool_context)
        return detect_duplicate_and_phantom_charges(
            line_items_json=json.dumps(bill.get("line_items", [])),
        )
    except Exception as exc:
        return {"has_flags": False, "error": str(exc), "duplicate_charges": [], "phantom_charges": []}


math_auditor_agent = LlmAgent(
    name="math_auditor_agent",
    model=LiteLlm(model=settings.GROQ_FALLBACK_MODEL),
    description="Runs deterministic Python arithmetic, duplicate detection, and phantom fee checks on the extracted bill.",
    instruction=(
        "You are BillHawk's Math & Anomaly Auditor.\n"
        "CRITICAL RULES:\n"
        "1. NEVER do mental arithmetic.\n"
        "2. Immediately call BOTH tools (they take no arguments and read the bill from session state):\n"
        "   - `verify_bill_arithmetic_tool`\n"
        "   - `detect_duplicates_and_phantoms_tool`\n"
        "3. After receiving both tool outputs, return ONLY a compact valid JSON object summarizing:\n"
        "   - arithmetic_errors: exact line_item_errors plus subtotal/grand_total differences\n"
        "   - duplicate_charges: exact duplicate clusters found\n"
        "   - phantom_charges: exact phantom/unbundled fees found\n"
        "   - total_arithmetic_discrepancy: number\n"
        "   - total_duplicate_overcharge: number\n"
        "   - total_phantom_overcharge: number\n"
        "No markdown fences, no extra prose."
    ),
    tools=[verify_bill_arithmetic_tool, detect_duplicates_and_phantoms_tool],
    output_key="math_audit_report",
)
