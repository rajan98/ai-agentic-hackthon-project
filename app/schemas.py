"""Pydantic v2 schemas for bills, audits, samples, and SSE events."""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


BillType = Literal["medical", "utility", "lab"]
AuditStatus = Literal["FAIR", "WARNING", "OVERCHARGED"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]
SSEEventType = Literal[
    "agent_start",
    "tool_call",
    "tool_result",
    "agent_complete",
    "final_result",
    "error",
]


class LineItem(BaseModel):
    """Single extracted line item from a medical, lab, or utility bill."""

    id: str = Field(..., description="Unique line item identifier, e.g. ITEM-1")
    description: str = Field(..., description="Line item description as printed on the bill")
    category: str = Field(default="general", description="Normalized category, e.g. diagnostic, room, consumable, tariff, fee")
    quantity: float = Field(default=1.0, ge=0, description="Quantity billed")
    unit_price: float = Field(default=0.0, ge=0, description="Unit price in INR")
    billed_amount: float = Field(..., ge=0, description="Total amount billed for this line item in INR")


class ExtractedBill(BaseModel):
    """Structured representation of a raw bill produced by extractor_agent."""

    bill_type: BillType = Field(..., description="Category of bill: medical, utility, or lab")
    vendor_name: str = Field(..., description="Hospital, lab, or utility provider name")
    bill_date: str = Field(default="", description="Invoice date string")
    currency: str = Field(default="INR", description="Currency code (default INR)")
    line_items: list[LineItem] = Field(default_factory=list, description="All extracted line items")
    subtotal: float = Field(default=0.0, ge=0, description="Stated subtotal before tax")
    tax_amount: float = Field(default=0.0, ge=0, description="Stated tax / GST amount")
    grand_total: float = Field(..., ge=0, description="Stated grand total on the bill")


class AuditSummary(BaseModel):
    """High-level KPI summary of the completed bill audit."""

    total_billed: float = Field(..., ge=0)
    estimated_fair_total: float = Field(..., ge=0)
    potential_savings: float = Field(..., ge=0)
    fairness_score: int = Field(..., ge=0, le=100)
    risk_level: RiskLevel
    executive_verdict: str


class AuditedItem(BaseModel):
    """Audit result for a single line item."""

    id: str = Field(default="")
    description: str
    quantity: float = Field(default=1.0, ge=0)
    unit_price: float = Field(default=0.0, ge=0)
    billed_amount: float = Field(..., ge=0)
    fair_estimate: float = Field(..., ge=0)
    overcharge_amount: float = Field(default=0.0)
    status: AuditStatus
    flag_reason: str
    evidence_source: str = Field(default="")


class FinalAuditReport(BaseModel):
    """Structured final output produced by strategist_agent."""

    bill_type: str = Field(default="medical")
    vendor_name: str = Field(default="Unknown Vendor")
    bill_date: str = Field(default="")
    currency: str = Field(default="INR")
    summary: AuditSummary
    audited_items: list[AuditedItem] = Field(default_factory=list)
    dispute_letter: str


class SSEEvent(BaseModel):
    """Server-Sent Event payload streamed from /api/audit/stream."""

    type: SSEEventType
    agent: str
    title: str
    detail: str = ""
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    )
    payload: dict[str, Any] = Field(default_factory=dict)

    def to_sse(self) -> str:
        """Serialize as an SSE data frame."""
        return f"data: {self.model_dump_json()}\n\n"


class SampleBill(BaseModel):
    """Metadata and raw text for a built-in demo bill."""

    id: str
    title: str
    bill_type: BillType
    subtitle: str
    total_display: str
    tags: list[str] = Field(default_factory=list)
    raw_text: str
