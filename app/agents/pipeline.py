"""Root Google ADK pipeline combining SequentialAgent and ParallelAgent."""

from google.adk.agents import ParallelAgent, SequentialAgent

from app.agents.benchmark_agent import benchmark_agent
from app.agents.extractor_agent import extractor_agent
from app.agents.math_auditor_agent import math_auditor_agent
from app.agents.strategist_agent import strategist_agent

parallel_audit_squad = ParallelAgent(
    name="parallel_audit_squad",
    sub_agents=[math_auditor_agent, benchmark_agent],
    description="Runs deterministic math/duplicate checks and benchmark rate checks concurrently.",
)

root_agent = SequentialAgent(
    name="billhawk_pipeline",
    sub_agents=[
        extractor_agent,
        parallel_audit_squad,
        strategist_agent,
    ],
    description="End-to-end BillHawk multi-agent medical and utility bill auditing pipeline.",
)
