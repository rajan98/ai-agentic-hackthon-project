# BillHawk — Autonomous Medical & Utility Bill Overcharge Detective

**BillHawk** is a real-time multi-agent AI auditor built with **Google ADK**, **Groq**, **FastAPI**, and **Tailwind CSS**. Upload a hospital discharge bill, diagnostic lab invoice, or utility bill (PDF, JPG/PNG/WEBP, or raw text)—or click one of three built-in demo bills—and watch specialized agents audit every line item live over Server-Sent Events (SSE).

---

## Problem Statement

Medical, diagnostic, and utility bills frequently contain hidden costs that ordinary consumers miss:
- **Arithmetic errors** in `Quantity × Unit Price` extensions and subtotals
- **Duplicate charges** for the same lab test or fixed meter rent
- **Phantom / unbundled junk fees** (`Administrative File Handling`, `Digital Convenience Surcharge`, `Priority Report Printing`)
- **Inflated unit prices** well above Indian regulatory & public benchmarks (CGHS, NABL, NPPA, SERC)

BillHawk automates the entire forensic audit—zero mental math hallucinations—and produces an itemized Red/Amber/Green ledger, **Potential Overcharge Savings (₹)**, a **Fairness Score (0–100)**, and a ready-to-send **Dispute & Refund Letter**.

---

## Multi-Agent ADK Architecture

```mermaid
flowchart TD
    U[PDF / Image / Text / Demo Bill] --> OCR["Pre-Step: Document Ingestion & OCR<br/>(pypdf in-memory / Groq qwen/qwen3.8-27b)"]
    OCR --> E["Stage 1: extractor_agent<br/>(Line-item normalization + Pydantic validation)"]
    E --> P
    subgraph P["Stage 2: ADK ParallelAgent (Concurrent Audit)"]
        M["2A: math_auditor_agent<br/>(Deterministic Python math,<br/>duplicates & phantom fees)"]
        B["2B: benchmark_agent<br/>(41 CGHS/NABL/SERC rate cards<br/>+ DuckDuckGo web fallback)"]
    end
    M --> S["Stage 3: strategist_agent<br/>(Tool-free FinalAuditReport synthesis<br/>& formal dispute email)"]
    B --> S
    S --> UI["Live SSE Dashboard<br/>KPIs • Filterable Ledger • Dispute Letter"]
```

### Design Highlights
- **Deterministic Math First:** `math_auditor_agent` never does mental arithmetic; it invokes pure Python verification tools reading directly from ADK `ToolContext.state`.
- **Groq Compatibility:** Tool-calling agents never combine `tools=[...]` with `output_schema=...`. Only the tool-free `strategist_agent` enforces `output_schema=FinalAuditReport`.
- **Free-Tier Rate-Limit Resilient:** Parallel audit branches run across separate Groq model buckets (`openai/gpt-oss-20b` & `openai/gpt-oss-120b`) with exponential backoff on HTTP `429`.
- **Vercel Serverless Ready:** Fully in-memory file processing (`bytes` / `io.BytesIO`), zero disk writes outside `/tmp`, lightweight dependency footprint (<500 MB, no `torch`/`opencv`/`spacy`), and a strict **4 MB** upload limit on both frontend and backend.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Agent Orchestration** | `google-adk` (`SequentialAgent`, `ParallelAgent`, `LlmAgent`, `Runner`, `InMemorySessionService`) |
| **LLM Bridge & Inference** | `litellm` + `groq` SDK (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`) |
| **Backend API** | `fastapi`, `uvicorn`, `pydantic` v2, `python-multipart` (SSE `StreamingResponse`) |
| **Document Parsing** | `pypdf` (digital PDFs) + `Pillow` (in-memory compression for Vision OCR) |
| **Live Web Search** | `ddgs` (DuckDuckGo fallback with 5s timeout) |
| **Frontend UI** | Single-page HTML5 + Tailwind CSS (CDN) + Vanilla ES Modules + Lucide Icons |
| **Deployment** | Vercel Python ASGI Function + CDN static serving (`public/`) |

---

## Local Setup

### 1. Prerequisites
- Python `>=3.12`
- [`uv`](https://docs.astral.sh/uv/) package manager
- A Groq API key (`GROQ_API_KEY`)

### 2. Install & Configure
```bash
git clone <your-repo-url>
cd ai-agentic-hackthon-project
uv sync
cp .env.example .env
```

Set your environment variables in `.env`:
```env
GROQ_API_KEY=gsk_your_real_key_here
GROQ_PRIMARY_MODEL=groq/openai/gpt-oss-120b
GROQ_FALLBACK_MODEL=groq/openai/gpt-oss-20b
GROQ_VISION_MODEL=qwen/qwen3.8-27b
MAX_UPLOAD_MB=4
```

### 3. Run Locally
```bash
uv run uvicorn app.main:app --reload
```
Open **http://127.0.0.1:8000** in your browser.

### 4. Run Unit Tests
```bash
uv run pytest tests/test_math_tools.py tests/test_benchmark_tools.py tests/test_audit_runner.py -v
```

---

## Vercel Deployment

1. Push the repository to GitHub (`.env`, `.venv/`, `tests/` are ignored automatically).
2. Import the repository in **Vercel** (auto-detects FastAPI via `[tool.vercel] entrypoint = "app.main:app"` in `pyproject.toml` and `maxDuration: 300` in `vercel.json`).
3. Add the following **Environment Variables** in Vercel Project Settings:
   - `GROQ_API_KEY`
   - `GROQ_PRIMARY_MODEL` = `groq/openai/gpt-oss-120b`
   - `GROQ_FALLBACK_MODEL` = `groq/openai/gpt-oss-20b`
   - `GROQ_VISION_MODEL` = `qwen/qwen3.8-27b`
   - `MAX_UPLOAD_MB` = `4`
4. Deploy with `vercel deploy --prod` or via Git push.
5. Verify `https://<your-deployment>/api/health` returns `200 OK` with `"groq_configured": true`.

---

## Demo Walkthrough (3 One-Click Bills)

| Sample Bill | Total | Key Intentional Flaws Detected |
| --- | --- | --- |
| **Apex Care Multi-Specialty Hospital** | ₹48,750 | Duplicate CBC (`₹950 × 2`), IV Cannula math error (`4 × ₹450 = ₹2,250` vs `₹1,800`), overpriced PPE kit (`₹6,800` vs `₹1,200`), overpriced MRI Brain (`₹11,500` vs `₹6,500`), phantom `Administrative File Handling Charge` (`₹2,500`) |
| **MetroGrid Power Distribution** | ₹11,420 | Unit calculation error (`620 × ₹8.50 = ₹5,970` vs `₹5,270`), duplicate `Monthly Meter Maintenance Rent` (`₹350 × 2`), compounded late payment surcharge (`₹1,450`), phantom `Digital Convenience & Surcharge` (`₹450`) |
| **PrimeScan Diagnostics** | ₹9,850 | Lipid Profile (`₹2,400` vs `₹850`), Thyroid Profile (`₹2,600` vs `₹900`), HbA1c (`₹1,850` vs `₹650`), phantom `Priority Sample Handling & Report Printing` (`₹800`) |

---

## License

MIT
