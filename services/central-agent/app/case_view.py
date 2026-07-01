"""Case view bundle 组装 — LLM 裁决的最小决策包。

对应设计文档 §8 与实现计划 Task 3。

case view 是"召回后的最小决策包"：LLM 不吃全库历史，只吃
``CaseViewBundle``。它决定裁决质量与成本，因此必须：

- 以 deterministic 规则构建（相同 store 状态 → 相同 bundle，除时间戳）。
- 输入规模受控：recent_timeline / recalled_evidence / related_cases 均 top-K。
- 不堆叠全量 events：current_event 只取 primary event 的结构化块。
- recalled_evidence 只保留跨案件证据（当前案件自身证据已由 timeline /
  correlation_summary 体现），避免重复进入 LLM 上下文。
- 丢弃 raw pcap/payload（红线：端云不传原始报文）。

独立成模块（而非放进 main.py）是为了让 main.py 的 review 路径与
batch_adjudicator 的后台裁决路径共用同一组装逻辑，且不引入循环导入。
"""
from __future__ import annotations

import os
from typing import Any

from .memory_schema import (
    CASE_VIEW_BUNDLE_VERSION,
    CaseViewBundle,
    extract_memory_fingerprint,
)
from .retrieval import (
    extract_behavior_signature,
    recall_and_decide,
)


# case view 输入规模上限（可由环境变量覆盖）。
CASE_VIEW_TIMELINE_LIMIT = int(os.getenv("CENTRAL_AGENT_CASE_VIEW_TIMELINE_LIMIT", "20"))
CASE_VIEW_RECALL_TOP_K = int(os.getenv("CENTRAL_AGENT_CASE_VIEW_RECALL_TOP_K", "10"))
CASE_VIEW_RELATED_CASES_LIMIT = int(os.getenv("CENTRAL_AGENT_CASE_VIEW_RELATED_CASES_LIMIT", "5"))

# timeline payload 中单个字符串的最大长度，防止长上下文堆叠。
_MAX_TIMELINE_STRING = 500


def _compact_value(value: Any, *, str_limit: int = _MAX_TIMELINE_STRING) -> Any:
    """递归压缩 timeline payload：截断长字符串、限制列表/字典深度。"""
    if isinstance(value, str):
        return value[:str_limit]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_compact_value(item, str_limit=str_limit) for item in value[:8]]
    if isinstance(value, dict):
        return {
            str(key): _compact_value(item, str_limit=str_limit)
            for key, item in list(value.items())[:12]
        }
    return str(value)[:str_limit]


def _compact_case_header(case: dict[str, Any]) -> dict[str, Any]:
    """从 case 行抽取裁决所需的核心头部字段（deterministic）。"""
    return {
        "case_id": case.get("case_id", ""),
        "primary_event_id": case.get("primary_event_id", ""),
        "status": case.get("status", ""),
        "priority": case.get("priority", ""),
        "edge_ids": list(case.get("edge_ids") or []),
        "opened_at": case.get("opened_at", ""),
        "updated_at": case.get("updated_at", ""),
        "final_label": case.get("final_label"),
        "final_confidence": case.get("final_confidence"),
    }


def _compact_current_event(event_payload: dict[str, Any]) -> dict[str, Any]:
    """从 primary event payload 抽取裁决所需的紧凑结构化块。

    只保留 identity/flow_summary/edge_assessment/lightweight_evidence/retrieval_handle，
    丢弃 raw pcap/payload（红线：端云不传原始报文）。
    """
    if not isinstance(event_payload, dict):
        return {}
    compact: dict[str, Any] = {}
    for key in (
        "identity",
        "flow_summary",
        "edge_assessment",
        "lightweight_evidence",
        "retrieval_handle",
    ):
        if key in event_payload:
            value = event_payload[key]
            compact[key] = value if isinstance(value, dict) else {}
    return compact


def _compact_timeline_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """压缩单条 timeline 条目，避免长字符串堆叠进 LLM 上下文。"""
    if not isinstance(entry, dict):
        return {}
    payload = entry.get("payload")
    return {
        "entry_type": entry.get("entry_type", ""),
        "agent_role": entry.get("agent_role"),
        "runtime": entry.get("runtime"),
        "created_at": entry.get("created_at", ""),
        "payload": _compact_value(payload) if payload is not None else {},
    }


def _build_related_cases(
    recalled: list[Any],
    *,
    limit: int,
) -> list[dict[str, Any]]:
    """从跨案件 recalled_evidence 派生 related_cases 摘要（top-K，按首次出现顺序）。"""
    seen: dict[str, dict[str, Any]] = {}
    for ev in recalled:
        case_id = getattr(ev, "case_id", None)
        if not isinstance(case_id, str) or not case_id or case_id in seen:
            continue
        seen[case_id] = {
            "case_id": case_id,
            "recall_reason": getattr(ev, "recall_reason", ""),
            "recall_priority": getattr(ev, "recall_priority", 0),
            "signal_summary": dict(getattr(ev, "signal_summary", {}) or {}),
            "confidence": getattr(ev, "confidence", 0.0),
        }
        if len(seen) >= limit:
            break
    return list(seen.values())


def build_case_view_bundle(
    store: Any,
    case_id: str,
    *,
    timeline_limit: int = CASE_VIEW_TIMELINE_LIMIT,
    recall_top_k: int = CASE_VIEW_RECALL_TOP_K,
    related_cases_limit: int = CASE_VIEW_RELATED_CASES_LIMIT,
    exclude_event_id: str | None = None,
) -> CaseViewBundle:
    """组装裁决输入的 CaseViewBundle。

    流程（deterministic）：
    1. 取 case + events，定位 primary event。
    2. case_header / current_event 取结构化紧凑块。
    3. correlation_summary 来自 store。
    4. recent_timeline 取 top-K 并压缩。
    5. 以 primary event 指纹做 recall_and_decide（降级安全）。
    6. recalled_evidence 过滤掉当前案件（只留跨案件证据）。
    7. related_cases 由跨案件证据派生（top-K）。

    异常处理：case 不存在或无事件时抛 ValueError；召回失败由
    recall_and_decide 内部降级，bundle 仍可构建（retrieval_meta 标记 degraded）。
    """
    case = store.get_case(case_id)
    if not case:
        raise ValueError(f"case `{case_id}` does not exist")

    events = store.list_case_events(case_id)
    if not events:
        raise ValueError(f"case `{case_id}` has no events to assemble case view")

    primary_event_id = case.get("primary_event_id")
    primary_event = next(
        (event for event in events if event.get("event_id") == primary_event_id),
        events[0],
    )
    event_payload = primary_event.get("event") if isinstance(primary_event, dict) else {}
    if not isinstance(event_payload, dict):
        event_payload = {}

    case_header = _compact_case_header(case)
    current_event = _compact_current_event(event_payload)
    correlation_summary = store.build_correlation_summary(case_id)
    if not isinstance(correlation_summary, dict):
        correlation_summary = {}

    raw_timeline = store.list_case_timeline(case_id, limit=timeline_limit)
    if not isinstance(raw_timeline, list):
        raw_timeline = []
    recent_timeline = [
        _compact_timeline_entry(entry) for entry in raw_timeline[:timeline_limit]
    ]

    # 召回历史证据（recall_and_decide 内部降级安全）。
    fingerprint = extract_memory_fingerprint(
        event_id=primary_event.get("event_id", ""),
        edge_id=primary_event.get("edge_id", ""),
        flow_id=primary_event.get("flow_id", ""),
        session_id=primary_event.get("session_id", ""),
        event_payload=event_payload,
    )
    behavior_signature = extract_behavior_signature(event_payload)
    exclude_id = exclude_event_id or primary_event.get("event_id")
    _decision, recalled, retrieval_meta = recall_and_decide(
        store,
        fingerprint,
        top_k=recall_top_k,
        behavior_signature=behavior_signature or None,
        exclude_event_id=exclude_id,
    )

    # recalled_evidence 只保留跨案件证据：当前案件自身证据已由 timeline /
    # correlation_summary 体现，重复进入 LLM 上下文会造成堆叠。
    cross_case_evidence = [
        ev for ev in recalled if getattr(ev, "case_id", None) != case_id
    ]
    related_cases = _build_related_cases(
        cross_case_evidence, limit=related_cases_limit
    )

    return CaseViewBundle(
        case_id=case_id,
        case_header=case_header,
        current_event=current_event,
        correlation_summary=correlation_summary,
        recent_timeline=recent_timeline,
        recalled_evidence=cross_case_evidence,
        related_cases=related_cases,
        retrieval_meta=retrieval_meta if isinstance(retrieval_meta, dict) else {},
        bundle_version=CASE_VIEW_BUNDLE_VERSION,
    )
