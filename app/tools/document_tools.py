"""In-memory document ingestion: PDF text extraction and Groq Vision OCR."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from groq import Groq
from PIL import Image
from pypdf import PdfReader

from app.config import DATA_DIR, settings

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def load_samples() -> list[dict]:
    """Load the 3 built-in demo bills from app/data/samples.json."""
    samples_path = DATA_DIR / "samples.json"
    with samples_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def get_sample_by_id(sample_id: str) -> dict | None:
    """Return a single sample bill dict by id, or None if not found."""
    for sample in load_samples():
        if sample.get("id") == sample_id:
            return sample
    return None


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from a digital PDF entirely in memory using pypdf."""
    reader = PdfReader(io.BytesIO(file_bytes))
    chunks: list[str] = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text.strip():
            chunks.append(page_text.strip())

    combined = "\n\n".join(chunks).strip()
    if len(combined) < 50:
        raise ValueError(
            "This PDF appears to be scanned or contains fewer than 50 characters of selectable text. "
            "Please upload a clear JPG/PNG/WEBP photo or paste the bill text instead."
        )
    return combined


def compress_image_if_needed(
    image_bytes: bytes,
    filename: str = "bill.jpg",
    max_bytes: int = 1_500_000,
) -> tuple[bytes, str]:
    """Resize and JPEG-compress images larger than max_bytes entirely in memory."""
    ext = Path(filename).suffix.lower()
    mime_type = IMAGE_MIME_MAP.get(ext, "image/jpeg")

    if len(image_bytes) <= max_bytes:
        return image_bytes, mime_type

    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb_img = img.convert("RGB")
        rgb_img.thumbnail((1800, 1800), Image.Resampling.LANCZOS)

        output = io.BytesIO()
        quality = 85
        rgb_img.save(output, format="JPEG", quality=quality, optimize=True)
        while output.tell() > max_bytes and quality > 50:
            quality -= 10
            output = io.BytesIO()
            rgb_img.save(output, format="JPEG", quality=quality, optimize=True)

        return output.getvalue(), "image/jpeg"


def extract_text_from_image_groq(image_bytes: bytes, filename: str = "bill.jpg") -> str:
    """Transcribe a bill image into structured raw text using Groq Vision OCR."""
    if not settings.groq_configured:
        raise ValueError(
            "GROQ_API_KEY is not configured. Set it in your .env file or Vercel Environment Variables."
        )

    processed_bytes, mime_type = compress_image_if_needed(image_bytes, filename=filename)
    b64_image = base64.b64encode(processed_bytes).decode("utf-8")

    client = Groq(api_key=settings.GROQ_API_KEY)
    completion = client.chat.completions.create(
        model=settings.GROQ_VISION_MODEL,
        temperature=0.0,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "Transcribe this medical, diagnostic lab, or utility bill accurately into plain text. "
                            "Preserve the vendor name, bill date, currency, every line item row with description, "
                            "quantity, unit price, and billed amount, plus subtotal, taxes, and grand total. "
                            "Do not invent numbers or summarize; output only the transcribed bill text."
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64_image}"},
                    },
                ],
            }
        ],
    )

    content = (completion.choices[0].message.content or "").strip()
    if not content:
        raise ValueError("Vision OCR returned empty text for the uploaded image.")
    return content


def ingest_bill_input(
    file_bytes: bytes | None = None,
    filename: str | None = None,
    content_type: str | None = None,
    raw_text: str | None = None,
    sample_id: str | None = None,
) -> tuple[str, str]:
    """Validate and convert any supported bill input into (bill_text, source_label)."""
    if sample_id:
        sample = get_sample_by_id(sample_id)
        if not sample:
            raise ValueError(f"Unknown sample_id: '{sample_id}'.")
        return sample["raw_text"], f"Sample: {sample['title']}"

    if file_bytes is not None and len(file_bytes) > 0:
        if len(file_bytes) > settings.max_upload_bytes:
            raise ValueError(
                f"Uploaded file exceeds the {settings.MAX_UPLOAD_MB} MB limit "
                f"({len(file_bytes) / (1024 * 1024):.2f} MB received)."
            )

        safe_name = filename or "uploaded_bill"
        ext = Path(safe_name).suffix.lower()
        ctype = (content_type or "").lower()

        if ext == ".pdf" or "pdf" in ctype:
            return extract_text_from_pdf(file_bytes), f"PDF Extraction: {safe_name}"

        if ext in ALLOWED_IMAGE_EXTENSIONS or ctype.startswith("image/"):
            return (
                extract_text_from_image_groq(file_bytes, filename=safe_name),
                f"Groq Vision OCR ({settings.GROQ_VISION_MODEL}): {safe_name}",
            )

        if ext in {".txt", ".csv"} or ctype.startswith("text/"):
            return file_bytes.decode("utf-8", errors="replace").strip(), f"Text File: {safe_name}"

        raise ValueError(
            f"Unsupported file type '{safe_name}'. Upload a PDF, PNG, JPG, WEBP, or TXT file."
        )

    if raw_text and raw_text.strip():
        return raw_text.strip(), "Pasted Bill Text"

    raise ValueError("Please provide a file upload, pasted bill text, or select a sample bill.")
