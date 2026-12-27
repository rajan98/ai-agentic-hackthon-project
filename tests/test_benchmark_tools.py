"""Unit tests for benchmark rate-card lookup and web search fallback."""

import json

from app.tools.benchmark_tools import (
    load_benchmarks,
    lookup_benchmark_rates,
    search_public_rate_card,
)


def test_benchmarks_count_minimum():
    benchmarks = load_benchmarks()
    assert len(benchmarks) >= 35


def test_medical_overcharges_detected():
    items = [
        {"id": "M-1", "description": "PPE & Disposable Consumables Kit", "quantity": 1, "unit_price": 6800, "billed_amount": 6800},
        {"id": "M-2", "description": "MRI Brain Plain", "quantity": 1, "unit_price": 11500, "billed_amount": 11500},
        {"id": "M-3", "description": "Chest X-Ray PA View", "quantity": 1, "unit_price": 500, "billed_amount": 500},
        {"id": "M-4", "description": "Rare Robotic Exoskeleton Rental", "quantity": 1, "unit_price": 15000, "billed_amount": 15000},
    ]
    res = lookup_benchmark_rates("medical", json.dumps(items))
    matched_by_id = {m["id"]: m for m in res["matched_items"]}

    assert matched_by_id["M-1"]["benchmark_max"] == 1200
    assert matched_by_id["M-1"]["is_overcharged"] is True
    assert matched_by_id["M-1"]["excess_amount"] == 5600.0

    assert matched_by_id["M-2"]["benchmark_max"] == 6500
    assert matched_by_id["M-2"]["is_overcharged"] is True
    assert matched_by_id["M-2"]["excess_amount"] == 5000.0

    assert matched_by_id["M-3"]["benchmark_max"] == 600
    assert matched_by_id["M-3"]["is_overcharged"] is False

    assert any(u["id"] == "M-4" for u in res["unmatched_items"])


def test_diagnostic_lab_overcharges_detected():
    items = [
        {"id": "L-1", "description": "Lipid Profile", "quantity": 1, "unit_price": 2400, "billed_amount": 2400},
        {"id": "L-2", "description": "Thyroid Profile (T3, T4, TSH)", "quantity": 1, "unit_price": 2600, "billed_amount": 2600},
        {"id": "L-3", "description": "HbA1c (Glycated Hemoglobin)", "quantity": 1, "unit_price": 1850, "billed_amount": 1850},
        {"id": "L-4", "description": "Complete Blood Count (CBC)", "quantity": 1, "unit_price": 400, "billed_amount": 400},
    ]
    res = lookup_benchmark_rates("lab", json.dumps(items))
    matched_by_id = {m["id"]: m for m in res["matched_items"]}

    assert matched_by_id["L-1"]["is_overcharged"] is True
    assert matched_by_id["L-1"]["benchmark_max"] == 850
    assert matched_by_id["L-2"]["is_overcharged"] is True
    assert matched_by_id["L-2"]["benchmark_max"] == 900
    assert matched_by_id["L-3"]["is_overcharged"] is True
    assert matched_by_id["L-3"]["benchmark_max"] == 650
    assert matched_by_id["L-4"]["is_overcharged"] is False


def test_utility_meter_rent_and_late_surcharge():
    items = [
        {"id": "U-1", "description": "Monthly Meter Maintenance Rent", "quantity": 1, "unit_price": 350, "billed_amount": 350},
        {"id": "U-2", "description": "Late Payment Surcharge (Compounded)", "quantity": 1, "unit_price": 1450, "billed_amount": 1450},
    ]
    res = lookup_benchmark_rates("utility", json.dumps(items))
    matched_by_id = {m["id"]: m for m in res["matched_items"]}

    assert matched_by_id["U-1"]["benchmark_max"] == 150
    assert matched_by_id["U-1"]["is_overcharged"] is True
    assert "Late Payment Surcharge" in matched_by_id["U-2"]["matched_benchmark_name"]
    assert "%" in matched_by_id["U-2"]["unit"]


def test_pharmacy_mrp_rule_not_falsely_overcharged():
    items = [
        {"id": "P-1", "description": "Pharmacy Medicines (MRP)", "quantity": 1, "unit_price": 4200, "billed_amount": 4200},
    ]
    res = lookup_benchmark_rates("medical", json.dumps(items))
    assert res["matched_items"][0]["is_overcharged"] is False
    assert "MRP" in res["matched_items"][0]["rule_note"]


def test_search_public_rate_card_handles_offline_gracefully():
    res = search_public_rate_card("Robotic Exoskeleton Rental", "medical")
    assert isinstance(res, dict)
    assert res["status"] in {"ok", "unavailable"}
    assert "results" in res
