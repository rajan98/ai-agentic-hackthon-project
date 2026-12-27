"""ADK Runner wrapper translating live agent events into SSE frames."""

from __future__ import annotations

import asyncio
import json
import os
import re
import uuid

# Prevent LiteLLM from fetching remote model cost map on every cold start
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
from collections.abc import AsyncGenerator
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.config import settings
from app.schemas import FinalAuditReport, SSEEvent
from app.tools.document_tools import ingest_bill_input

APP_NAME = "billhawk"

AGENT_LABELS: dict[str, str] = {
    "document_ocr": "Document Ingestion & OCR",
    "extractor_agent": "Clause & Line-Item Extractor",
    "math_auditor_agent": "Math & Duplicate Auditor",
    "benchmark_agent": "Benchmark Rate Scout",
    "strategist_agent": "Audit Strategist & Dispute Writer",
}

TOOL_LABELS: dict[str, str] = {
    "validate_extracted_bill_schema": "Validating extracted bill JSON schema",
    "verify_line_item_arithmetic": "Running deterministic arithmetic verification",
    "verify_bill_arithmetic_tool": "Running deterministic arithmetic verification",
    "run_math_and_anomaly_audit": "Running math, duplicate & phantom-fee audit",
    "detect_duplicate_and_phantom_charges": "Scanning for duplicate & phantom fees",
    "detect_duplicates_and_phantoms_tool": "Scanning for duplicate & phantom fees",
    "lookup_benchmark_rates": "Checking CGHS, NABL & utility benchmark rates",
    "lookup_bill_benchmarks_tool": "Checking CGHS, NABL & utility benchmark rates",
    "search_public_rate_card": "Searching public Indian rate cards online",
}


def extract_json_block(text: Any) -> dict[str, Any]:
    """Extract and parse the outermost JSON object from text or return dict as-is."""
    if isinstance(text, dict):
        return text
    if not isinstance(text, str):
        raise ValueError(f"Expected JSON string or dict, got {type(text).__name__}")

    cleaned = text.strip()
    # Strip markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Fallback: locate outermost {...} block
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidate = cleaned[start : end + 1]
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Could not extract a valid JSON object from agent output.")


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "429" in msg
        or "rate_limit" in msg
        or "rate limit" in msg
        or "tokens per minute" in msg
        or "failed to parse tool call arguments" in msg
    )


def _preview(obj: Any, max_len: int = 180) -> str:
    try:
        text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    except Exception:
        text = str(obj)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


async def _ensure_groq_env() -> None:
    """Ensure LiteLLM sees GROQ_API_KEY in os.environ."""
    if settings.groq_configured and not os.environ.get("GROQ_API_KEY"):
        os.environ["GROQ_API_KEY"] = settings.GROQ_API_KEY


async def run_audit_stream(
    file_bytes: bytes | None = None,
    filename: str | None = None,
    content_type: str | None = None,
    raw_text: str | None = None,
    sample_id: str | None = None,
) -> AsyncGenerator[SSEEvent, None]:
    """Run the full BillHawk pipeline and yield structured SSEEvent objects."""
    # Step 0: Document ingestion / OCR
    yield SSEEvent(
        type="agent_start",
        agent="document_ocr",
        title="Document Ingestion & OCR",
        detail="Preparing bill text for multi-agent audit...",
    )
    try:
        bill_text, source_label = await asyncio.to_thread(
            ingest_bill_input,
            file_bytes=file_bytes,
            filename=filename,
            content_type=content_type,
            raw_text=raw_text,
            sample_id=sample_id,
        )
    except Exception as exc:
        yield SSEEvent(
            type="error",
            agent="document_ocr",
            title="Document Ingestion Failed",
            detail=str(exc),
        )
        return

    yield SSEEvent(
        type="agent_complete",
        agent="document_ocr",
        title=f"Ingested: {source_label}",
        detail=f"Extracted {len(bill_text):,} characters cleanly.",
        payload={"source": source_label, "char_count": len(bill_text)},
    )

    if not settings.groq_configured:
        yield SSEEvent(
            type="error",
            agent="billhawk_pipeline",
            title="Missing GROQ_API_KEY",
            detail="GROQ_API_KEY is not configured in the environment.",
        )
        return

    await _ensure_groq_env()

    # Import pipeline lazily so env vars are ready
    from app.agents.pipeline import root_agent

    # Never restart the entire pipeline from Stage 1 on HTTP 429 — that burns 3x quota!
    max_retries = 0
    for attempt in range(max_retries + 1):
        session_service = InMemorySessionService()
        user_id = "billhawk_user"
        session_id = f"audit_{uuid.uuid4().hex[:12]}"

        await session_service.create_session(
            app_name=APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )

        runner = Runner(
            agent=root_agent,
            app_name=APP_NAME,
            session_service=session_service,
        )

        user_content = types.Content(
            role="user",
            parts=[types.Part(text=f"Audit the following bill:\n\n{bill_text}")],
        )

        started_agents: set[str] = set()
        completed_agents: set[str] = set()

        try:
            async for event in runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=user_content,
            ):
                author = getattr(event, "author", "") or ""
                if author in AGENT_LABELS and author not in started_agents:
                    started_agents.add(author)
                    yield SSEEvent(
                        type="agent_start",
                        agent=author,
                        title=AGENT_LABELS[author],
                        detail=f"Running {author}...",
                    )

                content = getattr(event, "content", None)
                parts = getattr(content, "parts", None) or []

                for part in parts:
                    fn_call = getattr(part, "function_call", None)
                    if fn_call is not None:
                        fn_name = getattr(fn_call, "name", "tool")
                        fn_args = getattr(fn_call, "args", {}) or {}
                        yield SSEEvent(
                            type="tool_call",
                            agent=author or "agent",
                            title=TOOL_LABELS.get(fn_name, f"Calling {fn_name}"),
                            detail=_preview(fn_args),
                            payload={"tool_name": fn_name},
                        )

                    fn_resp = getattr(part, "function_response", None)
                    if fn_resp is not None:
                        fn_name = getattr(fn_resp, "name", "tool")
                        resp_data = getattr(fn_resp, "response", {}) or {}
                        yield SSEEvent(
                            type="tool_result",
                            agent=author or "agent",
                            title=f"Completed {fn_name}",
                            detail=_preview(resp_data),
                            payload={"tool_name": fn_name},
                        )

                is_final = event.is_final_response() if hasattr(event, "is_final_response") else False
                if is_final and author in AGENT_LABELS and author not in completed_agents:
                    completed_agents.add(author)
                    yield SSEEvent(
                        type="agent_complete",
                        agent=author,
                        title=f"{AGENT_LABELS[author]} Complete",
                        detail=f"Finished {author}.",
                    )

            # Ensure all started agents are marked complete
            for agent_name in started_agents - completed_agents:
                yield SSEEvent(
                    type="agent_complete",
                    agent=agent_name,
                    title=f"{AGENT_LABELS[agent_name]} Complete",
                    detail=f"Finished {agent_name}.",
                )

            session = await session_service.get_session(
                app_name=APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            state = getattr(session, "state", {}) if session else {}
            raw_final = state.get("final_audit_json")
            if raw_final is None:
                raise ValueError("Pipeline finished without producing final_audit_json in session state.")

            report_dict = extract_json_block(raw_final)
            report = FinalAuditReport.model_validate(report_dict)

            yield SSEEvent(
                type="final_result",
                agent="strategist_agent",
                title="Audit Report Ready",
                detail=(
                    f"Potential savings: ₹{report.summary.potential_savings:,.0f} "
                    f"| Fairness Score: {report.summary.fairness_score}/100"
                ),
                payload=report.model_dump(),
            )
            return

        except Exception as exc:
            if _is_rate_limit_error(exc) and attempt < max_retries:
                backoff = 8 * (attempt + 1)
                yield SSEEvent(
                    type="agent_start",
                    agent="billhawk_pipeline",
                    title="Groq Rate Limit — Retrying",
                    detail=f"HTTP 429 received; backing off {backoff}s (attempt {attempt + 1}/{max_retries})...",
                )
                await asyncio.sleep(backoff)
                continue

            yield SSEEvent(
                type="error",
                agent="billhawk_pipeline",
                title="Audit Pipeline Error",
                detail=str(exc),
            )
            return
