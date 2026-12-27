"""Agent 3: Tool-free synthesizer producing the FinalAuditReport and dispute letter."""

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

from app.config import settings
from app.schemas import FinalAuditReport

strategist_agent = LlmAgent(
    name="strategist_agent",
    model=LiteLlm(model=settings.GROQ_PRIMARY_MODEL),
    description="Synthesizes extracted bill data, math audit findings, and benchmark comparisons into a FinalAuditReport with a formal dispute letter.",
    instruction=(
        "You are BillHawk's Chief Audit Strategist & Consumer Advocate.\n"
        "Synthesize the final audit report strictly from the verified session state below:\n\n"
        "EXTRACTED BILL:\n{extracted_bill}\n\n"
        "MATH & ANOMALY AUDIT:\n{math_audit_report}\n\n"
        "BENCHMARK RATE AUDIT:\n{benchmark_report}\n\n"
        "RULES:\n"
        "1. Include EVERY line item from EXTRACTED BILL in `audited_items`.\n"
        "2. Tag each item status as:\n"
        "   - \"OVERCHARGED\" if it has an arithmetic overcharge, is a duplicate charge, is a phantom/unbundled fee, or clearly exceeds benchmark_max.\n"
        "   - \"WARNING\" if it is borderline, lacks a benchmark, or violates a percentage/MRP rule requiring bill verification (e.g. compounded late surcharge).\n"
        "   - \"FAIR\" if it passes math, duplicate, and benchmark checks.\n"
        "3. Avoid double-counting savings for the exact same item (for an arithmetic error or duplicate charge, compute the realistic net fair_estimate and overcharge_amount carefully).\n"
        "   - For duplicate items: keep the first valid occurrence fair (at benchmark/unit rate) and mark the duplicate occurrence fair_estimate=0, overcharge_amount=billed_amount.\n"
        "   - For phantom/junk fees: set fair_estimate=0, overcharge_amount=billed_amount.\n"
        "   - For overpriced items: set fair_estimate to benchmark_max * quantity.\n"
        "4. Compute `summary`:\n"
        "   - total_billed = grand_total from EXTRACTED BILL\n"
        "   - potential_savings = sum of positive overcharge_amount values (clamped <= total_billed)\n"
        "   - estimated_fair_total = max(0, total_billed - potential_savings)\n"
        "   - fairness_score: integer 0-100 (lower when overcharges/duplicates/phantom fees are high)\n"
        "   - risk_level: \"HIGH\" if potential_savings >= 15% of total_billed, \"MEDIUM\" if >= 5%, else \"LOW\"\n"
        "   - executive_verdict: 2 concise sentences summarizing key findings and total savings.\n"
        "5. Write `dispute_letter`: a crisp, formal, legally polite dispute & refund email addressed to the vendor's Billing / Grievance Desk, citing specific line items, exact INR discrepancies, benchmark references (CGHS/NABL/NPPA/SERC), and requesting the exact refund/adjustment total.\n"
        "6. Output must conform strictly to the FinalAuditReport schema."
    ),
    output_schema=FinalAuditReport,
    output_key="final_audit_json",
)
