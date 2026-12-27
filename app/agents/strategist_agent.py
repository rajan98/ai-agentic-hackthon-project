"""Agent 3: Tool-free synthesizer producing a compact FinalAuditReport and dispute letter."""

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

from app.config import settings
from app.schemas import FinalAuditReport

strategist_agent = LlmAgent(
    name="strategist_agent",
    model=LiteLlm(model=settings.GROQ_PRIMARY_MODEL),
    description="Synthesizes extracted bill data, math audit findings, and benchmark comparisons into a FinalAuditReport with a short dispute letter.",
    instruction=(
        "You are BillHawk's Audit Strategist.\n"
        "Synthesize a concise FinalAuditReport from:\n"
        "BILL: {extracted_bill}\n"
        "MATH: {math_audit_report}\n"
        "BENCHMARKS: {benchmark_report}\n\n"
        "Rules:\n"
        "1. Include every line item in `audited_items` with status: OVERCHARGED (math error, duplicate, phantom fee, or > benchmark_max), WARNING (borderline/rule check), or FAIR.\n"
        "2. Keep `flag_reason` under 12 words and `evidence_source` short (e.g. 'CGHS / NABL' or 'Arithmetic Check').\n"
        "3. Avoid double-counting savings. For duplicates or phantom fees, fair_estimate=0 and overcharge_amount=billed_amount. For overpriced items, fair_estimate=benchmark_max * quantity.\n"
        "4. `summary`: total_billed=grand_total, potential_savings=sum of positive overcharge_amount (<= total_billed), estimated_fair_total=total_billed-potential_savings, fairness_score (0-100 int), risk_level (HIGH >=15%, MEDIUM >=5%, LOW <5%), executive_verdict (1 crisp sentence).\n"
        "5. `dispute_letter`: short, polite, ready-to-send refund email (~100 words max) listing the flagged items, exact INR overcharges, and requested refund total.\n"
        "6. Output strictly valid FinalAuditReport JSON."
    ),
    output_schema=FinalAuditReport,
    output_key="final_audit_json",
)
