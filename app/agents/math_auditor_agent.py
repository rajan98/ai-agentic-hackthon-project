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


def run_math_and_anomaly_audit(scope: str, tool_context: ToolContext) -> dict[str, Any]:
    """Run deterministic line-item arithmetic, duplicate detection, and phantom-fee checks.

    Args:
        scope: Audit scope, pass "all" to run arithmetic, duplicate, and phantom-fee checks.
        tool_context: ADK ToolContext used to read extracted_bill from session state.

    Returns:
        Combined deterministic math and anomaly audit findings.
    """
    try:
        bill = _get_extracted_bill(tool_context)
        items_json = json.dumps(bill.get("line_items", []))
        arithmetic = verify_line_item_arithmetic(
            line_items_json=items_json,
            stated_subtotal=float(bill.get("subtotal", 0.0) or 0.0),
            stated_tax=float(bill.get("tax_amount", 0.0) or 0.0),
            stated_grand_total=float(bill.get("grand_total", 0.0) or 0.0),
        )
        anomalies = detect_duplicate_and_phantom_charges(line_items_json=items_json)
        return {
            "scope": scope or "all",
            "arithmetic": arithmetic,
            "anomalies": anomalies,
        }
    except Exception as exc:
        return {"has_errors": False, "error": str(exc)}


math_auditor_agent = LlmAgent(
    name="math_auditor_agent",
    model=LiteLlm(model=settings.GROQ_FALLBACK_MODEL),
    description="Runs deterministic Python arithmetic, duplicate detection, and phantom fee checks on the extracted bill.",
    instruction=(
        "You are BillHawk's Math & Anomaly Auditor.\n"
        "CRITICAL RULES:\n"
        "1. NEVER do mental arithmetic.\n"
        "2. Immediately call `run_math_and_anomaly_audit` with `scope=\"all\"`.\n"
        "3. After receiving the tool output, return ONLY a compact valid JSON object summarizing:\n"
        "   - arithmetic_errors: exact line_item_errors plus subtotal/grand_total differences\n"
        "   - duplicate_charges: exact duplicate clusters found\n"
        "   - phantom_charges: exact phantom/unbundled fees found\n"
        "   - total_arithmetic_discrepancy: number\n"
        "   - total_duplicate_overcharge: number\n"
        "   - total_phantom_overcharge: number\n"
        "No markdown fences, no extra prose."
    ),
    tools=[run_math_and_anomaly_audit],
    output_key="math_audit_report",
)
