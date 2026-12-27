"""Agent 2B (Parallel Branch): Indian benchmark rate-card & web search auditor."""

from __future__ import annotations

import json
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools import ToolContext

from app.config import settings
from app.tools.benchmark_tools import lookup_benchmark_rates, search_public_rate_card


def _get_extracted_bill(tool_context: ToolContext) -> dict[str, Any]:
    """Read and parse extracted_bill from ADK session state."""
    from app.services.audit_runner import extract_json_block

    raw = tool_context.state.get("extracted_bill")
    if raw is None:
        raise ValueError("extracted_bill is missing from session state.")
    return extract_json_block(raw)


def lookup_bill_benchmarks_tool(bill_type: str, tool_context: ToolContext) -> dict[str, Any]:
    """Compare all line items in the extracted bill against curated Indian CGHS/NABL/SERC benchmark rates.

    Args:
        bill_type: Category of bill ("medical", "lab", or "utility").
        tool_context: ADK ToolContext used to read extracted_bill from session state.

    Returns:
        Matched benchmark items (with overcharge_pct and excess_amount) and unmatched items.
    """
    try:
        bill = _get_extracted_bill(tool_context)
        resolved_type = (bill_type or str(bill.get("bill_type", "medical"))).strip()
        return lookup_benchmark_rates(
            bill_type=resolved_type,
            item_descriptions_json=json.dumps(bill.get("line_items", [])),
        )
    except Exception as exc:
        return {"error": str(exc), "matched_items": [], "unmatched_items": []}


benchmark_agent = LlmAgent(
    name="benchmark_agent",
    model=LiteLlm(model=settings.GROQ_PRIMARY_MODEL),
    description="Compares billed unit prices against curated Indian CGHS/NABL/SERC benchmark rates with optional web search fallback.",
    instruction=(
        "You are BillHawk's Benchmark Rate Scout.\n"
        "INSTRUCTIONS:\n"
        "1. Immediately call `lookup_bill_benchmarks_tool` with `bill_type` (one of \"medical\", \"lab\", \"utility\").\n"
        "2. Only if there are high-value unmatched items that are NOT obvious phantom fees, you may call `search_public_rate_card(item_name, bill_type)` "
        "at most 1 time.\n"
        "3. After tool calls finish, return ONLY a compact valid JSON object containing:\n"
        "   - matched_items: list of matched benchmarks with id, benchmark_min, benchmark_max, unit, source_reference, is_overcharged, overcharge_pct, excess_amount, rule_note\n"
        "   - unmatched_items: remaining unmatched items\n"
        "   - web_search_findings: list of any search_public_rate_card results (empty list if not called)\n"
        "No markdown fences, no extra prose."
    ),
    tools=[lookup_bill_benchmarks_tool, search_public_rate_card],
    output_key="benchmark_report",
)
