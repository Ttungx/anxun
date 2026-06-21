from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from .edge_client import EdgeClient
from .llm_client import ExternalLLMClient
from .models import utc_now_iso
from .storage import ReportStore

LOW_SIGNAL_LABELS = {"unknown", "other", "uncertain", "unclassified"}
TRACK_ENTITY_CONFIDENCE_THRESHOLD = 0.9

# Imports deferred to avoid a circular import (runner -> ... -> review_loop is
# not a cycle, but agent.runner imports from agent.* only; keeping this lazy
# lets ReviewLoop accept a runner without importing it at module load).
_AGENT_RESULT_TYPE = "AgentResult"


def build_correction_record(
    case: dict[str, Any],
    primary_event: dict[str, Any],
    analysis: dict[str, Any],
) -> dict[str, Any]:
    event_payload = primary_event.get("event", {})
    edge_assessment = event_payload.get("edge_assessment", {})
    identity = event_payload.get("identity", {})
    return {
        "record_id": str(uuid4()),
        "case_id": case["case_id"],
        "event_id": primary_event["event_id"],
        "edge_id": primary_event["edge_id"],
        "flow_id": primary_event.get("flow_id") or identity.get("flow_id") or "unknown-flow",
        "edge_label": edge_assessment.get("edge_label", "Unknown"),
        "edge_confidence": edge_assessment.get("edge_confidence"),
        "central_label": analysis["final_label"],
        "central_confidence": analysis["confidence"],
        "correction_reason": analysis["reason"],
        "initial_evidence_summary": event_payload.get("lightweight_evidence", {}),
        "retrieved_context_summary": analysis.get("retrieved_context_summary", {}),
        "model_versions": analysis.get("model_versions", {}),
        "review_status": "confirmed",
        "created_at": utc_now_iso(),
    }


class ReviewLoop:
    def __init__(
        self,
        *,
        store: ReportStore,
        llm_client: ExternalLLMClient,
        edge_client: EdgeClient,
        runtime_name: str = "legacy",
        runner: Any = None,
    ) -> None:
        self.store = store
        self.llm_client = llm_client
        self.edge_client = edge_client
        self.runtime_name = runtime_name or "legacy"
        # When a CentralAgentRunner is injected, Branch C (final adjudication)
        # delegates to it instead of a single-shot llm_client.analyze call.
        # When None (e.g. some unit tests), review_case falls back to analyze.
        self.runner = runner

    async def review_case(self, case_id: str) -> dict[str, Any]:
        case = self.store.get_case(case_id)
        if not case:
            raise HTTPException(
                status_code=404,
                detail={
                    "error_code": "CASE_NOT_FOUND",
                    "message": f"Case `{case_id}` does not exist.",
                },
            )

        events = self.store.list_case_events(case_id)
        if not events:
            raise HTTPException(
                status_code=404,
                detail={
                    "error_code": "CASE_EVENTS_NOT_FOUND",
                    "message": f"Case `{case_id}` has no events to review.",
                },
            )

        correlation = self.store.build_correlation_summary(case_id)
        primary_event = events[0]
        event_payload = primary_event.get("event", {})
        edge_assessment = event_payload.get("edge_assessment", {})
        retrieval_handle = event_payload.get("retrieval_handle", {})

        edge_label = str(edge_assessment.get("edge_label", "Unknown"))
        available_levels = self._normalize_levels(retrieval_handle.get("available_levels", []))
        evidence_id = retrieval_handle.get("evidence_id")
        retrieval_ready = isinstance(evidence_id, str) and bool(evidence_id.strip()) and bool(available_levels)
        context_already_pending = False
        if retrieval_ready:
            context_already_pending = self._context_request_is_pending(
                case_id=case_id,
                event_id=primary_event["event_id"],
                evidence_id=evidence_id.strip(),
            )

        if (
            retrieval_ready
            and not context_already_pending
            and self._should_request_context(
                edge_label=edge_label,
                event_payload=event_payload,
            )
        ):
            context = await self._request_more_context(
                case_id=case_id,
                primary_event=primary_event,
                evidence_id=evidence_id.strip(),
                available_levels=available_levels,
                reason="edge_signal_low",
            )
            await self._dispatch_edge_action(
                case_id=case_id,
                primary_event=primary_event,
                action_type="increase_observation",
                payload={},
            )
            return {
                "case_id": case_id,
                "decision": "request_more_context",
                "context": context,
            }

        # Branch C: final adjudication. When a CentralAgentRunner is wired
        # (production), the LLM is driven through the tool-calling agent loop
        # (adjudicate intent) and we extract its verdict from the loop result.
        # The old "requires_more_context" branch (Branch B) is gone: under the
        # Runner, "I need more context" is expressed by the LLM choosing to call
        # fetch_edge_context, not by a separate flag.
        if self.runner is not None:
            analysis = await self._adjudicate_with_runner(
                case_id=case_id,
                case=case,
                events=events,
                correlation=correlation,
                edge_label=edge_label,
                edge_confidence=edge_assessment.get("edge_confidence"),
            )
        else:
            llm_result = await self.llm_client.analyze(
                scope="case",
                question="Review this case, confirm or correct the edge label, and summarize impact.",
                intel_bundle={
                    "case": case,
                    "events": [event.get("event", {}) for event in events],
                    "correlation": correlation,
                },
            )
            analysis = self._normalize_case_analysis(
                llm_result=llm_result,
                edge_label=edge_label,
                edge_confidence=edge_assessment.get("edge_confidence"),
                correlation=correlation,
            )

        self.store.resolve_case(
            case_id,
            final_label=analysis["final_label"],
            final_confidence=analysis["confidence"],
            resolution_reason=analysis["reason"],
        )
        decision = "confirm" if analysis["final_label"] == edge_label else "correct"
        review_context = self._build_review_context(correlation)
        self._append_timeline(
            case_id=case_id,
            entry_type="case_reviewed",
            payload={
                "decision": decision,
                "final_label": analysis["final_label"],
                "final_confidence": analysis["confidence"],
                "resolution_reason": analysis["reason"],
                **review_context,
            },
            agent_role="review",
        )

        if decision == "correct" and not self._runner_recorded_correction(analysis):
            self.store.insert_correction(build_correction_record(case, primary_event, analysis))

        tracking_entity = self._tracking_entity(primary_event)
        if (
            analysis["confidence"] >= TRACK_ENTITY_CONFIDENCE_THRESHOLD
            and tracking_entity
            and bool(retrieval_handle.get("supports_followup_tracking"))
        ):
            await self._dispatch_edge_action(
                case_id=case_id,
                primary_event=primary_event,
                action_type="track_entity",
                payload={"entity": tracking_entity},
            )

        return {
            "case_id": case_id,
            "decision": decision,
            "final_label": analysis["final_label"],
            "final_confidence": analysis["confidence"],
            "reason": analysis["reason"],
            "context": review_context,
        }

    async def _adjudicate_with_runner(
        self,
        *,
        case_id: str,
        case: dict[str, Any],
        events: list[dict[str, Any]],
        correlation: dict[str, Any],
        edge_label: str,
        edge_confidence: Any,
    ) -> dict[str, Any]:
        """Run the adjudicate intent and normalize its verdict into the legacy
        analysis dict shape (`final_label`, `confidence`, `reason`, plus the
        optional context/model fields `_normalize_case_analysis` produced).

        Preferred path: the LLM calls `resolve_case` as its final step, so we
        read final_label/confidence/reason from that tool call in the trace.
        Fallback: parse the LLM's final content as JSON; if that fails too,
        degrade to confirming the edge label.
        """
        payload = {
            "case_id": case_id,
            "case": case,
            "events": [event.get("event", {}) for event in events],
            "correlation": correlation,
        }
        result = await self.runner.run("adjudicate", payload, case_id=case_id)
        return self._extract_adjudication(
            result=result,
            edge_label=edge_label,
            edge_confidence=edge_confidence,
            correlation=correlation,
        )

    def _extract_adjudication(
        self,
        *,
        result: Any,
        edge_label: str,
        edge_confidence: Any,
        correlation: dict[str, Any],
    ) -> dict[str, Any]:
        # Prefer a resolve_case tool call recorded in the reasoning trace.
        raw_label: Any = None
        raw_confidence: Any = None
        raw_reason: Any = None
        trace = getattr(result, "reasoning_trace", []) or []
        for entry in trace:
            if not isinstance(entry, dict) or entry.get("tool") != "resolve_case":
                continue
            arguments = entry.get("arguments")
            if not isinstance(arguments, dict):
                continue
            raw_label = arguments.get("final_label", raw_label)
            raw_confidence = arguments.get("confidence", raw_confidence)
            raw_reason = arguments.get("reason", raw_reason)

        # Fallback: parse the LLM's final content (result.reason) as JSON.
        if raw_label is None or raw_reason is None:
            parsed = self._parse_adjudication_content(getattr(result, "reason", "") or "")
            if isinstance(parsed, dict):
                raw_label = raw_label or parsed.get("final_label")
                raw_confidence = raw_confidence if raw_confidence is not None else parsed.get("confidence")
                raw_reason = raw_reason or parsed.get("reason")

        # Synthesize an llm_result-shaped dict and reuse the legacy normalizer
        # so confidence clamp / label / reason fallback semantics are identical.
        llm_result = {
            "analysis": {
                "final_label": raw_label if isinstance(raw_label, str) else "",
                "confidence": raw_confidence if isinstance(raw_confidence, (int, float)) else edge_confidence,
                "reason": raw_reason if isinstance(raw_reason, str) else "",
            },
            "model": getattr(result, "model", None),
        }
        analysis = self._normalize_case_analysis(
            llm_result=llm_result,
            edge_label=edge_label,
            edge_confidence=edge_confidence,
            correlation=correlation,
        )
        analysis["reasoning_trace"] = trace
        return analysis

    def _parse_adjudication_content(self, content: str) -> dict[str, Any] | None:
        import json

        from .llm_client import ExternalLLMClient  # local to avoid import cycle

        stripped = ExternalLLMClient._strip_json_fence(content)
        try:
            parsed = json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            return None
        return parsed if isinstance(parsed, dict) else None

    def _runner_recorded_correction(self, analysis: dict[str, Any]) -> bool:
        trace = analysis.get("reasoning_trace")
        if not isinstance(trace, list):
            return False
        for entry in trace:
            if not isinstance(entry, dict) or entry.get("tool") != "record_correction":
                continue
            finding = entry.get("finding")
            if isinstance(finding, dict) and "error" not in finding:
                return True
        return False

    def _build_review_context(self, correlation: dict[str, Any]) -> dict[str, Any]:
        edge_ids = sorted(
            str(edge_id) for edge_id in correlation.get("edge_ids", []) if str(edge_id).strip()
        )
        signal_rows = correlation.get("cross_edge_signals", []) or []
        highlights = [
            {
                "signal_type": item["signal_type"],
                "signal_value": item["signal_value"],
                "edge_ids": item["edge_ids"],
            }
            for item in signal_rows[:3]
            if isinstance(item, dict)
        ]
        review_scope = "cross_edge" if len(edge_ids) >= 2 or bool(highlights) else "single_edge"
        return {
            "review_scope": review_scope,
            "correlated_edge_ids": edge_ids,
            "signal_count": int(correlation.get("cross_edge_signal_count", 0)),
            "top_signals": highlights,
        }

    async def _request_more_context(
        self,
        *,
        case_id: str,
        primary_event: dict[str, Any],
        evidence_id: str,
        available_levels: list[str],
        reason: str,
    ) -> dict[str, Any]:
        level = available_levels[0]
        context = await self.edge_client.request_context(
            edge_id=primary_event["edge_id"],
            event_id=primary_event["event_id"],
            evidence_id=evidence_id,
            level=level,
        )
        self._append_timeline(
            case_id=case_id,
            entry_type="context_requested",
            payload={
                "reason": reason,
                "edge_id": primary_event["edge_id"],
                "event_id": primary_event["event_id"],
                "evidence_id": evidence_id,
                "level": level,
                "response": context,
            },
            agent_role="review",
        )
        return context

    async def _dispatch_edge_action(
        self,
        *,
        case_id: str,
        primary_event: dict[str, Any],
        action_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        response = await self.edge_client.dispatch_action(
            edge_id=primary_event["edge_id"],
            action_type=action_type,
            case_id=case_id,
            event_id=primary_event["event_id"],
            payload=payload,
        )
        self._append_timeline(
            case_id=case_id,
            entry_type="edge_action_dispatched",
            payload={
                "action_type": action_type,
                "edge_id": primary_event["edge_id"],
                "event_id": primary_event["event_id"],
                "response": response,
            },
            agent_role="action",
        )
        self._record_action_dispatch(
            case_id=case_id,
            primary_event=primary_event,
            action_type=action_type,
            payload=payload,
            response=response,
        )
        return response

    def _append_timeline(
        self,
        *,
        case_id: str,
        entry_type: str,
        payload: dict[str, Any],
        agent_role: str,
    ) -> None:
        append = self.store.append_timeline_entry
        try:
            append(
                case_id,
                entry_type,
                payload,
                agent_role=agent_role,
                runtime=self.runtime_name,
            )
        except TypeError:
            # FakeStore implementations in tests may not accept the metadata kwargs;
            # fall back to the legacy signature so they keep working.
            append(case_id, entry_type, payload)

    def _record_action_dispatch(
        self,
        *,
        case_id: str,
        primary_event: dict[str, Any],
        action_type: str,
        payload: dict[str, Any],
        response: dict[str, Any],
    ) -> None:
        recorder = getattr(self.store, "record_action_dispatch", None)
        if not callable(recorder):
            return
        try:
            recorder(
                case_id=case_id,
                edge_id=primary_event.get("edge_id", ""),
                event_id=primary_event.get("event_id"),
                action_type=action_type,
                payload=payload or {},
                response=response,
                runtime=self.runtime_name,
            )
        except Exception:
            # Recording failures must never mask the action dispatch itself.
            pass

    def _should_request_context(
        self,
        *,
        edge_label: str,
        event_payload: dict[str, Any],
    ) -> bool:
        if edge_label.strip().lower() in LOW_SIGNAL_LABELS:
            return True
        lightweight = event_payload.get("lightweight_evidence", {})
        return self._is_evidence_thin(lightweight)

    def _context_request_is_pending(
        self,
        *,
        case_id: str,
        event_id: str,
        evidence_id: str,
    ) -> bool:
        store_check = getattr(self.store, "has_pending_context_request", None)
        if callable(store_check):
            try:
                return bool(
                    store_check(
                        case_id,
                        event_id=event_id,
                        evidence_id=evidence_id,
                    )
                )
            except Exception:
                return False

        timeline_provider = getattr(self.store, "list_case_timeline", None)
        if not callable(timeline_provider):
            return False

        try:
            timeline = timeline_provider(case_id, limit=200)
        except TypeError:
            timeline = timeline_provider(case_id)
        except Exception:
            return False
        if not isinstance(timeline, list):
            return False

        latest_matching_request_index: int | None = None
        for index, entry in enumerate(timeline):
            if not isinstance(entry, dict):
                continue
            if entry.get("entry_type") != "context_requested":
                continue
            payload = entry.get("payload")
            if not isinstance(payload, dict):
                continue
            if payload.get("event_id") == event_id and payload.get("evidence_id") == evidence_id:
                latest_matching_request_index = index

        if latest_matching_request_index is None:
            return False

        # Stop repeated requests until something new is ingested/attached for the case.
        for entry in timeline[latest_matching_request_index + 1 :]:
            if not isinstance(entry, dict):
                continue
            entry_type = entry.get("entry_type")
            if entry_type in {"event_ingested", "context_received", "context_attached"}:
                return False
        return True

    def _is_evidence_thin(self, lightweight_evidence: Any) -> bool:
        if not isinstance(lightweight_evidence, dict):
            return True
        if not lightweight_evidence:
            return True
        signal_count = 0
        for value in lightweight_evidence.values():
            if isinstance(value, (list, tuple, set)):
                signal_count += len(value)
            elif isinstance(value, dict):
                signal_count += len(value)
            elif value not in (None, "", False):
                signal_count += 1
        return signal_count < 2

    def _tracking_entity(self, primary_event: dict[str, Any]) -> str | None:
        flow_summary = primary_event.get("event", {}).get("flow_summary", {})
        if not isinstance(flow_summary, dict):
            return None
        for key in ("dst_ip", "src_ip", "dst_host", "src_host"):
            value = flow_summary.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def _normalize_levels(self, value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        levels: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                levels.append(item.strip())
        return levels

    def _normalize_case_analysis(
        self,
        *,
        llm_result: dict[str, Any],
        edge_label: str,
        edge_confidence: Any,
        correlation: dict[str, Any],
    ) -> dict[str, Any]:
        analysis = llm_result.get("analysis", {})
        if not isinstance(analysis, dict):
            analysis = {}

        confidence = analysis.get("confidence", edge_confidence)
        if isinstance(confidence, int):
            confidence = float(confidence)
        if not isinstance(confidence, float):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))

        final_label = analysis.get("final_label")
        if not isinstance(final_label, str) or not final_label.strip():
            final_label = edge_label
        else:
            final_label = final_label.strip()

        reason = analysis.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            reason = str(analysis.get("summary", "")).strip() or "Case reviewed with available evidence."

        normalized = {
            "final_label": final_label,
            "confidence": confidence,
            "reason": reason,
            "retrieved_context_summary": analysis.get("retrieved_context_summary", {}),
            "model_versions": analysis.get("model_versions", {}),
            "requires_more_context": bool(analysis.get("requires_more_context", False)),
        }
        if not isinstance(normalized["retrieved_context_summary"], dict):
            normalized["retrieved_context_summary"] = {}
        if not normalized["retrieved_context_summary"] and correlation:
            normalized["retrieved_context_summary"] = correlation
        if not isinstance(normalized["model_versions"], dict):
            normalized["model_versions"] = {}
        model = llm_result.get("model")
        if isinstance(model, str) and model.strip():
            normalized["model_versions"] = {
                **normalized["model_versions"],
                "central": model.strip(),
            }
        return normalized
