"""Benchmark rate-card lookup and live web search fallback tools."""

from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from typing import Any

from app.config import DATA_DIR


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


@lru_cache
def load_benchmarks() -> list[dict[str, Any]]:
    """Load curated Indian medical and utility rate cards into memory (read-only)."""
    benchmarks_path = DATA_DIR / "benchmarks.json"
    with benchmarks_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _match_score(query_norm: str, entry: dict[str, Any]) -> float:
    """Compute similarity score between normalized item description and benchmark entry."""
    if not query_norm:
        return 0.0

    candidates = [entry.get("name", "")] + list(entry.get("aliases", []))
    best = 0.0
    query_tokens = set(query_norm.split())

    for cand in candidates:
        cand_norm = _normalize_text(cand)
        if not cand_norm:
            continue
        if query_norm == cand_norm:
            return 1.0
        # Substring boost for clear matches like "cbc test" -> "cbc"
        if len(cand_norm) >= 3 and re.search(rf"\b{re.escape(cand_norm)}\b", query_norm):
            ratio = 0.90
        elif len(query_norm) >= 4 and query_norm in cand_norm:
            ratio = 0.85
        else:
            ratio = difflib.SequenceMatcher(None, query_norm, cand_norm).ratio()
            cand_tokens = set(cand_norm.split())
            if cand_tokens and query_tokens:
                overlap = len(query_tokens & cand_tokens) / max(len(cand_tokens), 1)
                ratio = max(ratio, overlap * 0.82)

        if ratio > best:
            best = ratio

    return best


def _find_best_benchmark(
    description: str,
    bill_type: str,
    benchmarks: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, float]:
    """Find the best matching benchmark entry prioritizing matching bill_type."""
    query_norm = _normalize_text(description)
    bill_type_norm = (bill_type or "").lower()

    best_entry: dict[str, Any] | None = None
    best_score = 0.0

    for entry in benchmarks:
        entry_type = str(entry.get("bill_type", "")).lower()
        # Allow cross-matching between medical and lab; avoid crossing utility <-> medical
        if bill_type_norm == "utility" and entry_type != "utility":
            continue
        if bill_type_norm in {"medical", "lab"} and entry_type == "utility":
            continue

        score = _match_score(query_norm, entry)
        # Small preference for exact bill_type match
        if entry_type == bill_type_norm:
            score += 0.03

        if score > best_score:
            best_score = score
            best_entry = entry

    if best_score < 0.65:
        return None, 0.0
    return best_entry, min(round(best_score, 3), 1.0)


def _normalize_input_items(item_descriptions_json: str) -> list[dict[str, Any]]:
    """Accept either a JSON list of strings or a JSON list of item dicts."""
    if isinstance(item_descriptions_json, list):
        raw_items = item_descriptions_json
    else:
        raw_items = json.loads(item_descriptions_json)
        if isinstance(raw_items, dict) and "line_items" in raw_items:
            raw_items = raw_items["line_items"]

    if not isinstance(raw_items, list):
        raise ValueError("item_descriptions_json must decode to a JSON array.")

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items, start=1):
        if isinstance(item, str):
            normalized.append({"id": f"ITEM-{idx}", "description": item})
        elif isinstance(item, dict):
            normalized.append(
                {
                    "id": str(item.get("id", f"ITEM-{idx}")),
                    "description": str(item.get("description", item.get("name", ""))),
                    "quantity": float(item.get("quantity", 1.0) or 1.0),
                    "unit_price": (
                        float(item["unit_price"])
                        if item.get("unit_price") is not None
                        else None
                    ),
                    "billed_amount": (
                        float(item["billed_amount"])
                        if item.get("billed_amount") is not None
                        else None
                    ),
                }
            )
    return normalized


def lookup_benchmark_rates(bill_type: str, item_descriptions_json: str) -> dict[str, Any]:
    """Compare bill items against curated Indian medical (CGHS/NABL) and utility benchmarks.

    Args:
        bill_type: Type of bill ("medical", "lab", or "utility").
        item_descriptions_json: JSON array of description strings OR line-item dicts
            containing id, description, quantity, unit_price, and billed_amount.

    Returns:
        Dictionary with matched_items (including min/max/overcharge_pct) and unmatched_items.
    """
    try:
        items = _normalize_input_items(item_descriptions_json)
    except Exception as exc:
        return {
            "error": f"Failed to parse item_descriptions_json: {exc}",
            "matched_items": [],
            "unmatched_items": [],
        }

    benchmarks = load_benchmarks()
    matched_items: list[dict[str, Any]] = []
    unmatched_items: list[dict[str, Any]] = []

    for item in items:
        desc = item["description"]
        entry, confidence = _find_best_benchmark(desc, bill_type, benchmarks)
        if not entry:
            unmatched_items.append(
                {
                    "id": item["id"],
                    "description": desc,
                    "billed_amount": item.get("billed_amount"),
                }
            )
            continue

        b_min = float(entry["min_inr"])
        b_max = float(entry["max_inr"])
        unit = str(entry.get("unit", ""))
        source = str(entry.get("source", "Curated Indian Benchmark"))

        unit_price = item.get("unit_price")
        billed_amount = item.get("billed_amount")
        qty = float(item.get("quantity", 1.0) or 1.0)

        # Handle special non-rupee or MRP-only rules cleanly
        is_mrp_rule = "mrp" in unit.lower() and b_max == 0
        is_percent_rule = "%" in unit

        overcharge_pct = 0.0
        excess_amount = 0.0
        is_overcharged = False

        if not is_mrp_rule and not is_percent_rule and b_max > 0:
            observed_unit = unit_price
            if observed_unit is None and billed_amount is not None and qty > 0:
                observed_unit = billed_amount / qty
            if observed_unit is not None and observed_unit > b_max:
                is_overcharged = True
                overcharge_pct = round(((observed_unit - b_max) / b_max) * 100, 1)
                excess_amount = round((observed_unit - b_max) * qty, 2)

        matched_items.append(
            {
                "id": item["id"],
                "description": desc,
                "matched_benchmark_name": entry["name"],
                "match_confidence": confidence,
                "benchmark_min": b_min,
                "benchmark_max": b_max,
                "unit": unit,
                "source_reference": source,
                "observed_unit_price": unit_price,
                "billed_amount": billed_amount,
                "is_overcharged": is_overcharged,
                "overcharge_pct": overcharge_pct,
                "excess_amount": excess_amount,
                "rule_note": (
                    "Pharmacy items must be billed at MRP with 0% markup."
                    if is_mrp_rule
                    else (
                        "Capped at 1.25%-1.5% simple monthly surcharge on overdue principal (non-compounding)."
                        if is_percent_rule
                        else ""
                    )
                ),
            }
        )

    return {
        "bill_type": bill_type,
        "matched_count": len(matched_items),
        "unmatched_count": len(unmatched_items),
        "matched_items": matched_items,
        "unmatched_items": unmatched_items,
    }


def search_public_rate_card(item_name: str, bill_type: str) -> dict[str, Any]:
    """Search DuckDuckGo for public Indian rate cards for an unlisted bill item.

    Designed for high-value unmatched items only (max 3 calls per audit).
    Always returns a safe dictionary even when offline or throttled.
    """
    btype = (bill_type or "medical").lower()
    if btype == "utility":
        query = f"standard electricity tariff {item_name} India"
    else:
        query = f"CGHS rate {item_name} India"

    try:
        from ddgs import DDGS

        with DDGS(timeout=5) as ddgs:
            raw_results = list(ddgs.text(query, max_results=3))

        cleaned = [
            {
                "title": str(r.get("title", ""))[:80],
                "snippet": str(r.get("body", ""))[:120],
                "url": str(r.get("href", "")),
            }
            for r in raw_results[:2]
        ]
        return {
            "status": "ok",
            "item_name": item_name,
            "query": query,
            "results": cleaned,
            "note": "" if cleaned else "No public rate-card snippets found.",
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "item_name": item_name,
            "query": query,
            "results": [],
            "note": f"Web search fallback unavailable: {exc}",
        }
