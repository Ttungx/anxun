from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from ..llm_client import ChatResult  # noqa: F401  (re-exported for callers/tests)
from .intent_router import IntentConfig, IntentRouter
from .result import AgentResult
from .shadow_eval import shadow_agentic_enabled, shadow_eval_run
from .shadow_ledger import record_shadow_eval
from .tool_registry import ToolRegistry

logger = logging.getLogger("central-agent.runner")


class CentralAgentRunner:
    """The agent loop: LLM ↔ tool cycling with budget, max_iter, degradation.

    Single entry point `run(intent, payload, case_id=...)`. The LLM is driven by
    native function calling (see ExternalLLMClient.chat). Each turn either ends
    (no tool_calls -> finalize), executes the requested tools (subject to the
    intent whitelist and the fetch_edge_context budget), or hits max_iter and
    finalizes in degraded mode.
    """

    def __init__(
        self,
        *,
        llm_client: Any,
        tool_registry: ToolRegistry,
        intent_router: IntentRouter | None = None,
        store: Any,
        deps: Any = None,
        session_store: Any = None,
    ) -> None:
        self.llm_client = llm_client
        self.tool_registry = tool_registry
        self._intent_router = intent_router or IntentRouter()
        self.store = store
        # Aggregated tool dependencies (store + edge_client). Tools get this via
        # _tool_deps; falls back to the store when no aggregate is wired.
        self._deps = deps
        self._session_store = session_store

    async def run(
        self, intent: str, payload: dict[str, Any], *, case_id: str | None = None
    ) -> AgentResult:
        config = self._intent_router.route(intent)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": config.system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]

        trace: list[dict[str, Any]] = []
        budget = config.context_budget
        iterations = 0
        last_content = ""
        # Track the last completed LLM turn so provider metadata (model /
        # provider_response_id) can be surfaced through AgentResult.
        last_model: str | None = None
        last_provider_response_id: str | None = None
        schemas = self.tool_registry.schemas_for(config.allowed_tools)
        session = self._open_session(intent=intent, case_id=case_id, budget=budget)

        try:
            for iteration in range(config.max_iter):
                iterations = iteration + 1
                resp = await self.llm_client.chat(messages=messages, tools=schemas)
                last_model = resp.model
                last_provider_response_id = resp.provider_response_id

                if not resp.tool_calls:
                    last_content = resp.content or ""
                    trace.append({"step": iterations, "thought": last_content})
                    result = self._finalize(
                        intent, last_content, config, trace, budget, iterations,
                        degraded=False, model=last_model,
                        provider_response_id=last_provider_response_id,
                    )
                    self._checkpoint_session(
                        session,
                        status="terminated",
                        reason="completed",
                        budget_remaining=budget,
                        model_ref=last_model,
                        checkpoint={
                            "iterations": iterations,
                            "degraded": False,
                            "trace_steps": len(trace),
                            # Recovery rebuilds execution state only; never
                            # auto-replay write tools from this checkpoint.
                            "write_tools_executed": _count_write_tools(trace),
                        },
                    )
                    return await self._attach_shadow_eval(
                        result,
                        case_id=case_id,
                        trace=trace,
                        terminal_category="completed",
                        allowed_tools=config.allowed_tools,
                    )

                messages.append(
                    resp.raw_message
                    if resp.raw_message
                    else {"role": "assistant", "content": resp.content}
                )
                for call in resp.tool_calls:
                    tool_result = await self._execute_tool(
                        call, config, budget, case_id, intent, iteration, trace
                    )
                    if call.function.name == "fetch_edge_context":
                        budget = tool_result.get("_budget_after", budget)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": json.dumps(tool_result, ensure_ascii=False),
                    })
                self._checkpoint_session(
                    session,
                    status="checkpointed",
                    reason="iteration",
                    budget_remaining=budget,
                    model_ref=last_model,
                    checkpoint={
                        "iterations": iterations,
                        "degraded": False,
                        "trace_steps": len(trace),
                        "write_tools_executed": _count_write_tools(trace),
                    },
                )

            # max_iter exhausted: finalize with whatever content we have, degraded.
            result = self._finalize(
                intent, last_content, config, trace, budget, iterations,
                degraded=True, model=last_model,
                provider_response_id=last_provider_response_id,
            )
            self._checkpoint_session(
                session,
                status="terminated",
                reason="max_iter",
                budget_remaining=budget,
                model_ref=last_model,
                checkpoint={
                    "iterations": iterations,
                    "degraded": True,
                    "trace_steps": len(trace),
                    "write_tools_executed": _count_write_tools(trace),
                },
            )
            return await self._attach_shadow_eval(
                result,
                case_id=case_id,
                trace=trace,
                terminal_category="degraded",
                allowed_tools=config.allowed_tools,
            )
        except Exception:
            self._checkpoint_session(
                session,
                status="terminated",
                reason="error",
                budget_remaining=budget,
                model_ref=last_model,
                checkpoint={
                    "iterations": iterations,
                    "degraded": True,
                    "trace_steps": len(trace),
                    "write_tools_executed": _count_write_tools(trace),
                },
            )
            raise

    async def _attach_shadow_eval(
        self,
        result: AgentResult,
        *,
        case_id: str | None,
        trace: list[dict[str, Any]],
        terminal_category: str,
        allowed_tools: set[str] | list[str] | frozenset[str],
    ) -> AgentResult:
        if not shadow_agentic_enabled() or not case_id:
            return result
        result.shadow_eval = await asyncio.to_thread(
            shadow_eval_run,
            self.store,
            case_id,
            intent=result.intent,
            trace=trace,
            terminal_category=terminal_category,
            allowed_tools=allowed_tools,
        )
        if result.shadow_eval is not None:
            await asyncio.to_thread(
                record_shadow_eval,
                self.store,
                case_id,
                result.shadow_eval,
            )
        return result

    def _open_session(
        self,
        *,
        intent: str,
        case_id: str | None,
        budget: int,
    ) -> Any | None:
        if self._session_store is None or not case_id:
            return None
        try:
            from ..domain import domain_feature_enabled

            if not domain_feature_enabled("SESSION", "true"):
                return None
            return self._session_store.create(
                case_id=case_id,
                intent=intent,
                budget_total=budget,
                runtime_ref="central-agent-runner",
            )
        except Exception:
            logger.debug("investigation session create failed", exc_info=True)
            return None

    def _checkpoint_session(
        self,
        session: Any | None,
        *,
        status: str,
        reason: str,
        budget_remaining: int,
        model_ref: str | None,
        checkpoint: dict[str, Any],
    ) -> None:
        if session is None or self._session_store is None:
            return
        try:
            if status == "terminated":
                self._session_store.terminate(
                    session.session_id,
                    reason=reason,
                    checkpoint=checkpoint,
                )
            else:
                self._session_store.checkpoint(
                    session.session_id,
                    checkpoint=checkpoint,
                    budget_remaining=budget_remaining,
                    model_ref=model_ref,
                    status=status,
                )
        except Exception:
            logger.debug("investigation session checkpoint failed", exc_info=True)

    async def _execute_tool(
        self, call, config: IntentConfig, budget: int, case_id, intent, iteration, trace
    ) -> dict[str, Any]:
        tool_name = call.function.name
        arguments: dict[str, Any]
        try:
            arguments = json.loads(call.function.arguments or "{}")
        except (TypeError, ValueError):
            arguments = {}
        if tool_name not in config.allowed_tools:
            result: dict[str, Any] = {"error": "tool_not_allowed", "intent": intent}
        elif tool_name == "fetch_edge_context":
            if budget <= 0:
                result = {"error": "context_budget_exhausted", "limit": config.context_budget}
            else:
                tool = self.tool_registry.get(tool_name, deps=self._tool_deps(intent))
                try:
                    result = await tool.execute(arguments)
                except Exception as exc:  # noqa: BLE001 — surface to LLM, don't crash
                    result = {
                        "error": "tool_execution_failed",
                        "tool": tool_name,
                        "message": str(exc),
                    }
                budget -= 1
                result["_budget_after"] = budget
        else:
            tool = self.tool_registry.get(tool_name, deps=self._tool_deps(intent))
            try:
                result = await tool.execute(arguments)
            except Exception as exc:  # noqa: BLE001 — surface to the LLM, don't crash the loop
                result = {
                    "error": "tool_execution_failed",
                    "tool": tool_name,
                    "message": str(exc),
                }

        # Record the call arguments too, so post-loop adapters (e.g. the
        # adjudication adapter extracting resolve_case's final_label/confidence)
        # can read what the LLM decided without re-parsing the raw arguments.
        trace.append({
            "step": iteration + 1,
            "tool": tool_name,
            "arguments": arguments,
            "finding": result,
        })
        self._audit(case_id, intent, iteration, tool_name, call.function.arguments, result, budget)
        return result

    def _tool_deps(self, intent: str) -> Any:
        # adjudicate needs write capability; the deps aggregate exposes both
        # store and edge_client to whichever tool asks. Falls back to the store.
        return self._deps if self._deps is not None else self.store

    def _finalize(
        self, intent, content, config, trace, budget_remaining, iterations, *,
        degraded, model=None, provider_response_id=None,
    ) -> AgentResult:
        return AgentResult(
            intent=intent,
            decision=None,
            final_label=None,
            confidence=None,
            reason=content,
            reasoning_trace=trace,
            analysis={},
            context_budget_used=config.context_budget - budget_remaining,
            iterations=iterations,
            degraded=degraded,
            model=model,
            provider_response_id=provider_response_id,
        )

    def _audit(self, case_id, intent, iteration, tool_name, arguments, result, budget) -> None:
        if not case_id:
            return
        try:
            self.store.append_timeline_entry(
                case_id,
                "tool_executed",
                {
                    "tool_name": tool_name,
                    "arguments": arguments,
                    "result_summary": str(result)[:500],
                    "intent": intent,
                    "iteration": iteration,
                    "budget_remaining": budget,
                },
            )
        except Exception:
            logger.debug("timeline audit failed for tool %s", tool_name, exc_info=True)


def _count_write_tools(trace: list[dict[str, Any]]) -> int:
    write_tools = {"resolve_case", "record_correction", "dispatch_edge_action"}
    return sum(1 for entry in trace if isinstance(entry, dict) and entry.get("tool") in write_tools)
