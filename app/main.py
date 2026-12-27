"""FastAPI entrypoint for BillHawk (Vercel ASGI compatible)."""

from __future__ import annotations

import os

# Prevent LiteLLM from hanging ~21s fetching model cost map from GitHub on startup
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

from collections.abc import AsyncGenerator
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.services.audit_runner import run_audit_stream
from app.tools.document_tools import load_samples

BASE_DIR = Path(__file__).resolve().parent.parent
PUBLIC_DIR = BASE_DIR / "public"

app = FastAPI(
    title="BillHawk API",
    description="Autonomous multi-agent medical and utility bill overcharge detective.",
    version="0.1.0",
)

# Configure CORS for local dev and Vercel preview/production URLs
allowed_origins: list[str] = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
if settings.VERCEL_URL:
    allowed_origins.append(f"https://{settings.VERCEL_URL}")
if settings.VERCEL_PROJECT_PRODUCTION_URL:
    allowed_origins.append(f"https://{settings.VERCEL_PROJECT_PRODUCTION_URL}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check() -> dict:
    """Return API status, configured models, and whether GROQ_API_KEY is set."""
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "models": {
            "primary": settings.GROQ_PRIMARY_MODEL,
            "fallback": settings.GROQ_FALLBACK_MODEL,
            "vision": settings.GROQ_VISION_MODEL,
        },
        "groq_configured": settings.groq_configured,
        "max_upload_mb": settings.MAX_UPLOAD_MB,
    }


@app.get("/api/samples")
async def list_samples() -> dict:
    """Return metadata and preview text for the 3 built-in demo bills."""
    samples = load_samples()
    return {"samples": samples}


@app.post("/api/audit/stream")
async def audit_stream(
    file: UploadFile | None = File(default=None),
    raw_text: str | None = Form(default=None),
    sample_id: str | None = Form(default=None),
) -> StreamingResponse:
    """Accept a bill upload, pasted text, or sample_id and stream ADK SSE events."""
    file_bytes: bytes | None = None
    filename: str | None = None
    content_type: str | None = None

    if file is not None and file.filename:
        # Read at most max_upload_bytes + 1 to avoid buffering oversized payloads
        file_bytes = await file.read(settings.max_upload_bytes + 1)
        if len(file_bytes) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
            )
        filename = file.filename
        content_type = file.content_type

    has_file = bool(file_bytes)
    has_text = bool(raw_text and raw_text.strip())
    has_sample = bool(sample_id and sample_id.strip())

    if not (has_file or has_text or has_sample):
        raise HTTPException(
            status_code=400,
            detail="Provide a file upload, raw_text, or sample_id to start an audit.",
        )

    async def event_generator() -> AsyncGenerator[str, None]:
        async for event in run_audit_stream(
            file_bytes=file_bytes,
            filename=filename,
            content_type=content_type,
            raw_text=raw_text,
            sample_id=sample_id.strip() if sample_id else None,
        ):
            yield event.to_sse()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# Mount static frontend AFTER all /api/* routes so API routes always take priority
if PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")
