"""Agent 1: Bill extraction and line-item schema validation."""

from __future__ import annotations

import json
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools import ToolContext

from app.config import settings
from app.schemas import ExtractedBill


def validate_extracted_bill_schema(bill_json: str, tool_context: ToolContext) -> dict[str, Any]:
    """Validate an extracted bill JSON string against ExtractedBill and persist it to session state.

    Args:
        bill_json: JSON string matching ExtractedBill fields.
        tool_context: ADK ToolContext used to save validated bill JSON without wasting tokens repeating it.

    Returns:
        Dict indicating valid=True with normalized counts, or valid=False with error details.
    """
    try:
        data = json.loads(bill_json) if isinstance(bill_json, str) else bill_json
        bill = ExtractedBill.model_validate(data)
        # Save canonical validated JSON directly into session state
        tool_context.state["extracted_bill"] = bill.model_dump_json()
        return {
            "valid": True,
            "bill_type": bill.bill_type,
            "vendor_name": bill.vendor_name,
            "line_item_count": len(bill.line_items),
            "grand_total": bill.grand_total,
        }
    except Exception as exc:
        return {
            "valid": False,
            "error": str(exc),
        }


extractor_agent = LlmAgent(
    name="extractor_agent",
    model=LiteLlm(model=settings.GROQ_FALLBACK_MODEL),
    description="Extracts and normalizes vendor details, line items, quantities, unit prices, taxes, and totals from raw bill text.",
    instruction=(
        "You are BillHawk's Document & Clause Extractor.\n"
        "Parse the raw bill text into a single valid JSON object with these exact keys:\n"
        "- bill_type: \"medical\" | \"utility\" | \"lab\"\n"
        "- vendor_name: string\n"
        "- bill_date: string\n"
        "- currency: \"INR\"\n"
        "- line_items: array of objects with id (e.g. \"ITEM-1\"), description, category, quantity, unit_price, billed_amount\n"
        "- subtotal (number), tax_amount (number), grand_total (number)\n\n"
        "Rules:\n"
        "1. Preserve every single line item including duplicates and suspicious fees.\n"
        "2. Do NOT fix arithmetic mismatches; keep the EXACT printed billed_amount.\n"
        "3. Call `validate_extracted_bill_schema(bill_json)` with your JSON string. If valid=false, fix and call again.\n"
        "4. Once valid=true, reply ONLY with `{\"status\": \"extracted_and_validated\"}` (do NOT repeat the full JSON)."
    ),
    tools=[validate_extracted_bill_schema],
)
