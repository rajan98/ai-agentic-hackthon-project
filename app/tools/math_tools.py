"""Deterministic Python auditing tools for arithmetic, duplicate, and phantom charges."""

from __future__ import annotations

import difflib
import json
import re
from typing import Any

PHANTOM_FEE_PATTERNS: list[tuple[str, str]] = [
    ("administrative file handling", "Unbundled administrative/file fee rarely justified under hospital billing norms."),
    ("file handling", "Unbundled file handling surcharge; typically included in room/hospital services."),
    ("file charges", "Phantom administrative file charge."),
    ("report handling", "Unbundled report handling fee; reports are included in diagnostic test pricing."),
    ("report printing", "Excessive/phantom report printing surcharge."),
    ("priority sample handling", "Unbundled priority handling surcharge without documented SLA or consent."),
    ("administrative surcharge", "Generic administrative surcharge without itemized service delivery."),
    ("digital convenience", "Unjustified digital convenience surcharge on utility billing."),
    ("convenience fee", "Unbundled convenience surcharge."),
    ("double meter rent", "Duplicate meter rental fee prohibited under standard tariff schedules."),
    ("compounding late fee", "Compounding late fees violate standard simple-interest surcharge norms."),
    ("miscellaneous surcharge", "Vague miscellaneous surcharge lacking itemized justification."),
]


def _normalize_text(text: str) -> str:
    """Lowercase, strip punctuation, and collapse whitespace for matching."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_line_items(line_items_json: str) -> list[dict[str, Any]]:
    """Parse JSON string of line items into a list of dicts."""
    if isinstance(line_items_json, list):
        return line_items_json
    parsed = json.loads(line_items_json)
    if isinstance(parsed, dict) and "line_items" in parsed:
        parsed = parsed["line_items"]
    if not isinstance(parsed, list):
        raise ValueError("line_items_json must decode to a JSON array of line items.")
    return parsed


def verify_line_item_arithmetic(
    line_items_json: str,
    stated_subtotal: float,
    stated_tax: float,
    stated_grand_total: float,
) -> dict[str, Any]:
    """Deterministically verify line-item multiplication, subtotal, tax, and grand total.

    Args:
        line_items_json: JSON array of line items, each with id, description,
            quantity, unit_price, and billed_amount.
        stated_subtotal: Subtotal printed on the bill.
        stated_tax: Tax / GST printed on the bill.
        stated_grand_total: Grand total printed on the bill.

    Returns:
        Dictionary detailing exact rupee discrepancies per line item and totals.
    """
    try:
        items = _parse_line_items(line_items_json)
    except Exception as exc:
        return {
            "has_errors": False,
            "error": f"Failed to parse line_items_json: {exc}",
            "line_item_errors": [],
        }

    line_item_errors: list[dict[str, Any]] = []
    computed_subtotal = 0.0
    total_line_diff = 0.0

    for idx, item in enumerate(items, start=1):
        item_id = str(item.get("id", f"ITEM-{idx}"))
        description = str(item.get("description", "Unknown Item"))
        qty = float(item.get("quantity", 1.0) or 0.0)
        unit_price = float(item.get("unit_price", 0.0) or 0.0)
        billed = float(item.get("billed_amount", 0.0) or 0.0)

        computed_subtotal += billed
        expected = round(qty * unit_price, 2)
        diff = round(billed - expected, 2)

        if abs(diff) > 0.01:
            line_item_errors.append(
                {
                    "id": item_id,
                    "description": description,
                    "quantity": qty,
                    "unit_price": unit_price,
                    "expected": expected,
                    "billed": round(billed, 2),
                    "difference": diff,
                }
            )
            if diff > 0:
                total_line_diff += diff

    computed_subtotal = round(computed_subtotal, 2)
    stated_subtotal = round(float(stated_subtotal or 0.0), 2)
    stated_tax = round(float(stated_tax or 0.0), 2)
    stated_grand_total = round(float(stated_grand_total or 0.0), 2)

    subtotal_diff = round(stated_subtotal - computed_subtotal, 2)
    computed_grand_total = round(stated_subtotal + stated_tax, 2)
    grand_total_diff = round(stated_grand_total - computed_grand_total, 2)

    has_subtotal_error = abs(subtotal_diff) > 0.01
    has_grand_total_error = abs(grand_total_diff) > 0.01
    has_errors = bool(line_item_errors or has_subtotal_error or has_grand_total_error)

    total_discrepancy = round(
        total_line_diff
        + (subtotal_diff if subtotal_diff > 0.01 else 0.0)
        + (grand_total_diff if grand_total_diff > 0.01 else 0.0),
        2,
    )

    return {
        "has_errors": has_errors,
        "line_item_errors": line_item_errors,
        "computed_subtotal": computed_subtotal,
        "stated_subtotal": stated_subtotal,
        "subtotal_difference": subtotal_diff,
        "stated_tax": stated_tax,
        "computed_grand_total": computed_grand_total,
        "stated_grand_total": stated_grand_total,
        "grand_total_difference": grand_total_diff,
        "total_arithmetic_discrepancy": total_discrepancy,
    }


def detect_duplicate_and_phantom_charges(line_items_json: str) -> dict[str, Any]:
    """Detect duplicate/near-duplicate line items and common phantom/unbundled fees.

    Args:
        line_items_json: JSON array of line items with id, description, billed_amount.

    Returns:
        Dictionary containing duplicate charge clusters, phantom fees, and totals.
    """
    try:
        items = _parse_line_items(line_items_json)
    except Exception as exc:
        return {
            "has_flags": False,
            "error": f"Failed to parse line_items_json: {exc}",
            "duplicate_charges": [],
            "phantom_charges": [],
        }

    normalized = [
        {
            "id": str(item.get("id", f"ITEM-{idx}")),
            "description": str(item.get("description", "")),
            "norm": _normalize_text(str(item.get("description", ""))),
            "billed": round(float(item.get("billed_amount", 0.0) or 0.0), 2),
        }
        for idx, item in enumerate(items, start=1)
    ]

    # Duplicate detection via SequenceMatcher >= 0.85
    visited: set[int] = set()
    duplicate_charges: list[dict[str, Any]] = []
    total_duplicate_overcharge = 0.0

    for i in range(len(normalized)):
        if i in visited or not normalized[i]["norm"]:
            continue
        group = [i]
        max_sim = 0.0
        for j in range(i + 1, len(normalized)):
            if j in visited or not normalized[j]["norm"]:
                continue
            sim = difflib.SequenceMatcher(
                None, normalized[i]["norm"], normalized[j]["norm"]
            ).ratio()
            if sim >= 0.85:
                group.append(j)
                visited.add(j)
                max_sim = max(max_sim, sim)

        if len(group) > 1:
            visited.add(i)
            group_amounts = [normalized[k]["billed"] for k in group]
            # Keep the lowest single charge as potentially valid; flag the rest as excess
            excess = round(sum(group_amounts) - min(group_amounts), 2)
            total_duplicate_overcharge += excess
            duplicate_charges.append(
                {
                    "ids": [normalized[k]["id"] for k in group],
                    "description": normalized[i]["description"],
                    "similarity": round(max_sim, 3),
                    "count": len(group),
                    "billed_amounts": group_amounts,
                    "excess_amount": excess,
                }
            )

    # Phantom / unbundled junk fee detection
    phantom_charges: list[dict[str, Any]] = []
    total_phantom_overcharge = 0.0

    for entry in normalized:
        norm_desc = entry["norm"]
        for pattern, reason in PHANTOM_FEE_PATTERNS:
            if pattern in norm_desc:
                phantom_charges.append(
                    {
                        "id": entry["id"],
                        "description": entry["description"],
                        "billed_amount": entry["billed"],
                        "matched_pattern": pattern,
                        "reason": reason,
                    }
                )
                total_phantom_overcharge += entry["billed"]
                break

    total_duplicate_overcharge = round(total_duplicate_overcharge, 2)
    total_phantom_overcharge = round(total_phantom_overcharge, 2)

    return {
        "has_flags": bool(duplicate_charges or phantom_charges),
        "duplicate_charges": duplicate_charges,
        "phantom_charges": phantom_charges,
        "total_duplicate_overcharge": total_duplicate_overcharge,
        "total_phantom_overcharge": total_phantom_overcharge,
    }
