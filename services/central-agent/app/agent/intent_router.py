from __future__ import annotations

import os
from dataclasses import dataclass


# Read-only perception tools — available to every intent.
READ_ONLY_TOOLS = {
    "get_flow_intel",
    "get_correlation",
    "fetch_edge_context",
    "search_threat_history",
    "get_edge_posture",
}
# Write tools — adjudication only.
WRITE_TOOLS = {"dispatch_edge_action", "resolve_case", "record_correction"}

DEFAULT_MAX_ITER = 8
DEFAULT_CONTEXT_BUDGET = 3


@dataclass(frozen=True)
class IntentConfig:
    intent: str
    system_prompt: str
    allowed_tools: frozenset[str]
    max_iter: int
    context_budget: int


class IntentRouter:
    """Maps an intent to its system prompt, tool whitelist, and loop limits.

    Limits are read from env on each call so tests/operators can override them
    without re-instantiating. Defaults: max_iter=8, context_budget=3.
    """

    def route(self, intent: str) -> IntentConfig:
        max_iter = int(os.getenv("CENTRAL_AGENT_MAX_ITERATIONS", str(DEFAULT_MAX_ITER)))
        budget = int(os.getenv("CENTRAL_AGENT_CONTEXT_BUDGET", str(DEFAULT_CONTEXT_BUDGET)))
        allowed_read = frozenset(READ_ONLY_TOOLS)

        if intent == "adjudicate":
            return IntentConfig(
                intent=intent,
                system_prompt=self._adjudicate_prompt(),
                allowed_tools=frozenset(READ_ONLY_TOOLS | WRITE_TOOLS),
                max_iter=max_iter,
                context_budget=budget,
            )
        if intent == "investigate":
            return IntentConfig(
                intent=intent,
                system_prompt=self._investigate_prompt(),
                allowed_tools=allowed_read,
                max_iter=max_iter,
                context_budget=budget,
            )
        if intent == "advise":
            return IntentConfig(
                intent=intent,
                system_prompt=self._advise_prompt(),
                allowed_tools=allowed_read,
                max_iter=max_iter,
                context_budget=budget,
            )
        raise ValueError(f"Unknown intent: {intent}")

    def _adjudicate_prompt(self) -> str:
        return (
            "You are the Tanwei central adjudicator for anomaly traffic detection. "
            "Edge has ALREADY classified this traffic and produced a verdict. "
            "Your job is to confirm, correct, or deepen that verdict — NOT to re-judge "
            "from scratch. You only see structured intelligence (five-tuples, feature "
            "vectors, tokens, edge labels); you NEVER see raw packets or payloads. "
            "Use tools to gather context efficiently: start with get_flow_intel, check "
            "cross-edge correlation and threat history. fetch_edge_context is "
            "bandwidth-costly — use sparingly within budget. When ready, call "
            "resolve_case with your final label/confidence/reason. If central's label "
            "differs from edge, also call record_correction with your reasoning trace. "
            "Prefer to confirm the edge verdict when evidence supports it."
        )

    def _investigate_prompt(self) -> str:
        return (
            "You are the Tanwei central investigator. Analyze across multiple edges and "
            "across time. Your edge over any single edge: cross-case, cross-time "
            "correlation. Use search_threat_history and get_correlation to find "
            "campaign-level patterns. You only see structured intelligence. Produce a "
            "structured analysis."
        )

    def _advise_prompt(self) -> str:
        return (
            "You are the Tanwei central situational advisor. Answer the administrator's "
            "question based on the current network posture. Use read-only tools to "
            "gather facts. Be concise and cite which edges/cases your answer draws on."
        )
