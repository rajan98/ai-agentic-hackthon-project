"""Unit tests for deterministic arithmetic, duplicate, and phantom-charge tools."""

import json

from app.tools.math_tools import (
    detect_duplicate_and_phantom_charges,
    verify_line_item_arithmetic,
)


def test_hospital_discharge_math_and_anomalies():
    items = [
        {"id": "ITEM-1", "description": "Semi-Private Room Charges", "quantity": 2, "unit_price": 4500, "billed_amount": 9000},
        {"id": "ITEM-2", "description": "Complete Blood Count (CBC) Test", "quantity": 1, "unit_price": 950, "billed_amount": 950},
        {"id": "ITEM-3", "description": "Complete Blood Count (CBC) Test", "quantity": 1, "unit_price": 950, "billed_amount": 950},
        {"id": "ITEM-4", "description": "IV Cannula & Infusion Set", "quantity": 4, "unit_price": 450, "billed_amount": 2250},
        {"id": "ITEM-5", "description": "Administrative File Handling Charge", "quantity": 1, "unit_price": 2500, "billed_amount": 2500},
    ]
    items_json = json.dumps(items)

    math_res = verify_line_item_arithmetic(items_json, 15650, 0, 15650)
    assert math_res["has_errors"] is True
    assert len(math_res["line_item_errors"]) == 1
    assert math_res["line_item_errors"][0]["id"] == "ITEM-4"
    assert math_res["line_item_errors"][0]["expected"] == 1800.0
    assert math_res["line_item_errors"][0]["difference"] == 450.0

    anom_res = detect_duplicate_and_phantom_charges(items_json)
    assert anom_res["has_flags"] is True
    assert len(anom_res["duplicate_charges"]) == 1
    assert anom_res["duplicate_charges"][0]["excess_amount"] == 950.0
    assert len(anom_res["phantom_charges"]) == 1
    assert anom_res["phantom_charges"][0]["id"] == "ITEM-5"
    assert anom_res["total_phantom_overcharge"] == 2500.0


def test_electricity_utility_math_and_anomalies():
    items = [
        {"id": "U-1", "description": "Energy Consumption Charges (620 kWh)", "quantity": 620, "unit_price": 8.50, "billed_amount": 5970},
        {"id": "U-2", "description": "Monthly Meter Maintenance Rent", "quantity": 1, "unit_price": 350, "billed_amount": 350},
        {"id": "U-3", "description": "Monthly Meter Maintenance Rent", "quantity": 1, "unit_price": 350, "billed_amount": 350},
        {"id": "U-4", "description": "Digital Convenience & Surcharge", "quantity": 1, "unit_price": 450, "billed_amount": 450},
    ]
    items_json = json.dumps(items)

    math_res = verify_line_item_arithmetic(items_json, 7120, 0, 7120)
    assert math_res["has_errors"] is True
    assert math_res["line_item_errors"][0]["id"] == "U-1"
    assert math_res["line_item_errors"][0]["expected"] == 5270.0
    assert math_res["line_item_errors"][0]["difference"] == 700.0

    anom_res = detect_duplicate_and_phantom_charges(items_json)
    assert len(anom_res["duplicate_charges"]) == 1
    assert anom_res["total_duplicate_overcharge"] == 350.0
    assert len(anom_res["phantom_charges"]) == 1
    assert anom_res["phantom_charges"][0]["id"] == "U-4"
    assert anom_res["total_phantom_overcharge"] == 450.0


def test_diagnostic_lab_phantom_charge():
    items = [
        {"id": "L-1", "description": "Lipid Profile", "quantity": 1, "unit_price": 2400, "billed_amount": 2400},
        {"id": "L-2", "description": "Priority Sample Handling & Report Printing", "quantity": 1, "unit_price": 800, "billed_amount": 800},
    ]
    anom_res = detect_duplicate_and_phantom_charges(json.dumps(items))
    assert anom_res["has_flags"] is True
    assert len(anom_res["phantom_charges"]) == 1
    assert anom_res["phantom_charges"][0]["id"] == "L-2"
    assert anom_res["total_phantom_overcharge"] == 800.0


def test_subtotal_and_grand_total_mismatch():
    items = [
        {"id": "C-1", "description": "Consultation", "quantity": 1, "unit_price": 800, "billed_amount": 800},
    ]
    res = verify_line_item_arithmetic(json.dumps(items), 1000, 100, 1200)
    assert res["has_errors"] is True
    assert res["subtotal_difference"] == 200.0
    assert res["grand_total_difference"] == 100.0


def test_clean_bill_passes_with_zero_flags():
    items = [
        {"id": "OK-1", "description": "Doctor Consultation", "quantity": 1, "unit_price": 800, "billed_amount": 800},
        {"id": "OK-2", "description": "Chest X-Ray", "quantity": 1, "unit_price": 450, "billed_amount": 450},
    ]
    items_json = json.dumps(items)
    math_res = verify_line_item_arithmetic(items_json, 1250, 0, 1250)
    anom_res = detect_duplicate_and_phantom_charges(items_json)

    assert math_res["has_errors"] is False
    assert math_res["total_arithmetic_discrepancy"] == 0.0
    assert anom_res["has_flags"] is False
