"""FastAPI endpoint & SSE streaming smoke tests (zero Groq API tokens)."""

import io
import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.schemas import SSEEvent

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "models" in data
    assert "primary" in data["models"]
    assert "vision" in data["models"]
    assert isinstance(data["groq_configured"], bool)


def test_samples_endpoint():
    resp = client.get("/api/samples")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["samples"]) == 3
    ids = {s["id"] for s in data["samples"]}
    assert ids == {"hospital_discharge", "electricity_utility", "diagnostic_lab"}


def test_audit_stream_rejects_oversized_file():
    oversized = io.BytesIO(b"x" * (settings.max_upload_bytes + 1024))
    resp = client.post(
        "/api/audit/stream",
        files={"file": ("huge_bill.pdf", oversized, "application/pdf")},
    )
    assert resp.status_code == 413
    assert "4 MB" in resp.json()["detail"]


def test_audit_stream_rejects_empty_request():
    resp = client.post("/api/audit/stream")
    assert resp.status_code == 400


def test_audit_stream_emits_valid_sse_frames():
    async def fake_stream(**kwargs):
        yield SSEEvent(
            type="agent_start",
            agent="extractor_agent",
            title="Clause & Line-Item Extractor",
            detail="Running extractor_agent...",
        )
        yield SSEEvent(
            type="final_result",
            agent="strategist_agent",
            title="Audit Report Ready",
            detail="Potential savings: ₹15,000",
            payload={
                "summary": {
                    "total_billed": 48750,
                    "estimated_fair_total": 33750,
                    "potential_savings": 15000,
                    "fairness_score": 52,
                    "risk_level": "HIGH",
                    "executive_verdict": "Significant overcharges detected.",
                },
                "audited_items": [],
                "dispute_letter": "Dear Billing Desk...",
            },
        )

    with patch("app.main.run_audit_stream", side_effect=fake_stream):
        resp = client.post("/api/audit/stream", data={"sample_id": "hospital_discharge"})

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    frames = [line[6:] for line in resp.text.splitlines() if line.startswith("data: ")]
    assert len(frames) == 2
    first = json.loads(frames[0])
    last = json.loads(frames[1])
    assert first["type"] == "agent_start"
    assert last["type"] == "final_result"
    assert last["payload"]["summary"]["potential_savings"] == 15000


def test_static_root_serves_html():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "BillHawk" in resp.text
