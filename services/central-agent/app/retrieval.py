"""Central 关联检索与案件归属决策。

对应设计文档 §7（关联与检索策略）与 §9（可靠性要求）。

核心流程：
1. ``recall_candidates`` — 从新事件的 MemoryFingerprint 出发，按优先级召回历史候选。
   - 优先级 1（强规则）：session_id / host_id / asset_id / user_id / src_ip / dst_ip / domain / ioc
   - 优先级 2（行为）：edge_label + protocol + dst_port
2. ``decide_assignment`` — 基于召回结果做出 attach / link / merge / isolate 决策。
   默认偏保守：优先 attach/link，merge 仅在高置信、多信号叠加时发生。
3. ``recall_and_decide`` — 便捷封装，返回决策 + 召回证据 + 检索元数据。

降级策略（§9.5）：检索异常时回退到 isolate，不阻塞 ingest；元数据中显式标记 degraded。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from .memory_schema import (
    ATTACH_DECISION,
    ISOLATE_DECISION,
    LINK_DECISION,
    MERGE_DECISION,
    MERGE_CONFIDENCE_THRESHOLD,
    PRIORITY_BEHAVIOR,
    PRIORITY_STRONG_RULE,
    CaseAssignmentDecision,
    MemoryFingerprint,
    RecalledEvidence,
    RelationRecord,
    RelationType,
    new_relation_id,
)
from .models import utc_now_iso


logger = logging.getLogger("central-agent.retrieval")


# recall_key 类型 → relation_type 的映射（spec §6.4）。
# session_id 是最强的关联信号（同一会话 = 同一行为者）。
_KEY_TYPE_TO_RELATION_TYPE: dict[str, str] = {
    "session_id": RelationType.SAME_SESSION.value,
    "host_id": RelationType.SHARED_IDENTITY.value,
    "asset_id": RelationType.SHARED_IDENTITY.value,
    "user_id": RelationType.SHARED_IDENTITY.value,
    "src_ip": RelationType.SHARED_IDENTITY.value,
    "dst_ip": RelationType.SAME_DST_IP.value,
    "domain": RelationType.SAME_DOMAIN.value,
    "ioc": RelationType.SHARED_IOC.value,
    "behavior": RelationType.SIMILAR_BEHAVIOR_SIGNATURE.value,
}

# 强身份信号（足以触发 attach）。
_STRONG_IDENTITY_KEYS = {"host_id", "asset_id", "user_id"}
# 弱关联信号（只能触发 link）。
_WEAKER_KEYS = {"dst_ip", "domain", "ioc", "src_ip", "behavior"}

# 决策置信度权重 — 每种命中信号贡献的置信度增量。
_CONFIDENCE_WEIGHTS: dict[str, float] = {
    "session_id": 0.40,
    "host_id": 0.30,
    "asset_id": 0.30,
    "user_id": 0.30,
    "src_ip": 0.15,
    "ioc": 0.25,
    "dst_ip": 0.15,
    "domain": 0.15,
    "behavior": 0.10,
}


@dataclass
class RecallResult:
    """召回结果容器，附降级标记。

    对应设计文档 §9.5：检索失败时 ``degraded=True``，``evidence=[]``，
    调用方应据此回退到保守裁决。
    """

    evidence: list[RecalledEvidence] = field(default_factory=list)
    degraded: bool = False
    error: str | None = None


def _build_recall_reason(matched_keys: list[tuple[str, str]]) -> str:
    """把 matched_keys 渲染为可读的 recall_reason 字符串。

    格式：``"<relation_type>:<key_type>:<value>;<relation_type>:<key_type>:<value>"``
    """
    parts: list[str] = []
    for key_type, key_value in matched_keys:
        relation_type = _KEY_TYPE_TO_RELATION_TYPE.get(key_type, "shared_identity")
        parts.append(f"{relation_type}:{key_type}:{key_value}")
    return ";".join(parts)


def _build_evidence_path(key_type: str) -> str:
    """根据 key_type 推断 evidence_path（用于审计回放）。"""
    if key_type == "session_id":
        return "event.session_id"
    if key_type in ("host_id", "asset_id", "user_id"):
        return f"event.identity.{key_type}"
    if key_type in ("src_ip", "dst_ip", "domain"):
        return f"event.flow_summary.{key_type}"
    if key_type == "ioc":
        return "event.lightweight_evidence.iocs[]"
    if key_type == "behavior":
        return "event.edge_assessment.edge_label+event.flow_summary.protocol+dst_port"
    return f"event.{key_type}"


def _candidate_to_evidence(
    candidate: dict[str, Any],
    *,
    recall_priority: int,
) -> RecalledEvidence:
    """把 storage 返回的候选 dict 转成 RecalledEvidence。"""
    matched_keys = candidate.get("matched_keys") or []
    if not isinstance(matched_keys, list):
        matched_keys = []
    # 确保 matched_keys 是 list[tuple[str,str]]。
    normalized: list[tuple[str, str]] = []
    for item in matched_keys:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            normalized.append((str(item[0]), str(item[1])))

    recall_reason = _build_recall_reason(normalized)
    signal_summary = candidate.get("signal_summary") or {}
    if not isinstance(signal_summary, dict):
        signal_summary = {}
    # 置信度从 signal_summary 中的 edge_confidence 取，否则 0.0。
    raw_conf = signal_summary.get("edge_confidence")
    if isinstance(raw_conf, (int, float)):
        confidence = float(raw_conf)
    else:
        confidence = 0.0

    return RecalledEvidence(
        case_id=str(candidate["case_id"]),
        event_id=str(candidate["event_id"]),
        edge_id=str(candidate["edge_id"]),
        reported_at=str(candidate.get("reported_at") or ""),
        recall_reason=recall_reason,
        recall_priority=recall_priority,
        signal_summary=dict(signal_summary),
        confidence=confidence,
    )


def recall_candidates(
    store: Any,
    fingerprint: MemoryFingerprint,
    *,
    top_k: int = 10,
    exclude_event_id: str | None = None,
    behavior_signature: dict[str, Any] | None = None,
) -> RecallResult:
    """按优先级召回历史候选，返回降级安全的 RecallResult。

    优先级（spec §7.1）：
    1. 强规则召回（session/identity/flow/ioc）
    2. 行为召回（label + protocol + port）

    结果按 (priority asc, matched_count desc, reported_at desc) 排序，截断到 top_k。
    按 case_id 去重（每案只保留最强候选）。
    """
    if not isinstance(top_k, int) or top_k <= 0:
        top_k = 10

    try:
        recall_keys = fingerprint.recall_keys()
        strong_candidates: list[dict[str, Any]] = []
        if recall_keys:
            strong_candidates = store.recall_strong_rule_candidates(
                recall_keys,
                exclude_event_id=exclude_event_id,
                top_k=top_k,
            ) or []

        behavior_candidates: list[dict[str, Any]] = []
        if behavior_signature and isinstance(behavior_signature, dict):
            sig_label = behavior_signature.get("edge_label")
            if isinstance(sig_label, str) and sig_label.strip():
                behavior_candidates = store.recall_behavior_candidates(
                    behavior_signature,
                    exclude_event_id=exclude_event_id,
                    top_k=top_k,
                ) or []

        # 合并、去重（按 case_id，保留优先级更高/命中更多的）。
        per_case: dict[str, RecalledEvidence] = {}
        for candidate in strong_candidates:
            if not isinstance(candidate, dict):
                continue
            case_id = candidate.get("case_id")
            if not isinstance(case_id, str) or not case_id:
                continue
            evidence = _candidate_to_evidence(candidate, recall_priority=PRIORITY_STRONG_RULE)
            existing = per_case.get(case_id)
            if existing is None or existing.recall_priority > evidence.recall_priority:
                per_case[case_id] = evidence

        for candidate in behavior_candidates:
            if not isinstance(candidate, dict):
                continue
            case_id = candidate.get("case_id")
            if not isinstance(case_id, str) or not case_id:
                continue
            evidence = _candidate_to_evidence(candidate, recall_priority=PRIORITY_BEHAVIOR)
            existing = per_case.get(case_id)
            if existing is None:
                per_case[case_id] = evidence
            elif existing.recall_priority > PRIORITY_BEHAVIOR:
                # 强规则优先；行为仅在无强规则时补充。
                per_case[case_id] = evidence

        # 排序：priority asc → matched signal count desc → reported_at desc。
        all_evidence = list(per_case.values())
        all_evidence.sort(
            key=lambda ev: (
                ev.recall_priority,
                -len(ev.recall_reason.split(";")) if ev.recall_reason else 0,
                ev.reported_at,
            )
        )
        return RecallResult(evidence=all_evidence[:top_k], degraded=False)
    except Exception as exc:
        # 降级路径（spec §9.5）：不抛异常，返回空 + degraded 标记。
        logger.exception("recall_candidates failed; returning degraded empty result")
        return RecallResult(evidence=[], degraded=True, error=str(exc))


def _parse_signals_from_reason(recall_reason: str) -> list[tuple[str, str, str]]:
    """从 recall_reason 解析出 (relation_type, key_type, value) 列表。

    输入格式：``"shared_identity:host_id:host-X;same_session:session-1"`` → 
    ``[("shared_identity", "host_id", "host-X"), ("same_session", "session_id", "session-1")]``
    """
    if not isinstance(recall_reason, str) or not recall_reason:
        return []
    signals: list[tuple[str, str, str]] = []
    for part in recall_reason.split(";"):
        part = part.strip()
        if not part:
            continue
        chunks = part.split(":", 2)
        if len(chunks) < 3:
            continue
        relation_type, key_type, value = chunks[0], chunks[1], chunks[2]
        signals.append((relation_type, key_type, value))
    return signals


def _compute_decision_confidence(signals: list[tuple[str, str, str]]) -> float:
    """根据命中的信号类型计算决策置信度。"""
    confidence = 0.0
    seen_key_types: set[str] = set()
    for _relation_type, key_type, _value in signals:
        if key_type in seen_key_types:
            continue
        seen_key_types.add(key_type)
        confidence += _CONFIDENCE_WEIGHTS.get(key_type, 0.0)
    return min(1.0, confidence)


def _has_strong_identity(signals: list[tuple[str, str, str]]) -> bool:
    """是否命中 host_id / asset_id / user_id 中的任意一个。"""
    return any(key_type in _STRONG_IDENTITY_KEYS for _, key_type, _ in signals)


def _has_session(signals: list[tuple[str, str, str]]) -> bool:
    return any(key_type == "session_id" for _, key_type, _ in signals)


def _has_ioc(signals: list[tuple[str, str, str]]) -> bool:
    return any(key_type == "ioc" for _, key_type, _ in signals)


def _build_relation_records(
    signals: list[tuple[str, str, str]],
    *,
    source_id: str,
    target_id: str,
    confidence: float,
) -> list[RelationRecord]:
    """根据命中的信号生成关系边记录（每条信号一条边）。"""
    records: list[RelationRecord] = []
    seen_relation_types: set[str] = set()
    for relation_type, key_type, value in signals:
        # 同一 relation_type 只生成一条边（避免重复）。
        if relation_type in seen_relation_types:
            continue
        seen_relation_types.add(relation_type)
        evidence_path = _build_evidence_path(key_type)
        records.append(
            RelationRecord(
                relation_id=new_relation_id(),
                relation_type=relation_type,
                source_id=source_id,
                target_id=target_id,
                confidence=confidence,
                evidence_paths=[evidence_path],
                explanation=f"{relation_type}:{key_type}:{value}",
                created_at=utc_now_iso(),
            )
        )
    return records


def decide_assignment(
    recalled: list[RecalledEvidence],
    fingerprint: MemoryFingerprint,
    *,
    merge_threshold: float = MERGE_CONFIDENCE_THRESHOLD,
) -> CaseAssignmentDecision:
    """根据召回证据做出 attach / link / merge / isolate 决策。

    决策规则（spec §7.3，保守默认）：

    - 无候选 → **isolate**（新建独立案件）
    - 命中强身份（host/asset/user）且 confidence < merge_threshold → **attach**
    - 命中 session + (identity 或 ioc) 且 confidence >= merge_threshold → **merge**
    - 仅命中弱信号（dst_ip/domain/ioc/behavior）→ **link**
    """
    if not recalled:
        return CaseAssignmentDecision(
            decision=ISOLATE_DECISION,
            target_case_id=None,
            source_event_id=fingerprint.event_id,
            confidence=0.0,
            explanation="no historical candidates recalled",
            evidence_paths=[],
            relation_records=[],
        )

    # 取最优候选（recall_candidates 已排序，第一位是最强）。
    best = recalled[0]
    signals = _parse_signals_from_reason(best.recall_reason)
    if not signals:
        # 召回理由无法解析 — 保守降级为 isolate。
        return CaseAssignmentDecision(
            decision=ISOLATE_DECISION,
            target_case_id=None,
            source_event_id=fingerprint.event_id,
            confidence=0.0,
            explanation="recalled candidate has unparseable recall_reason; conservative isolate",
            evidence_paths=[],
            relation_records=[],
        )

    confidence = _compute_decision_confidence(signals)
    has_session = _has_session(signals)
    has_identity = _has_strong_identity(signals)
    has_ioc = _has_ioc(signals)
    relation_records = _build_relation_records(
        signals,
        source_id=fingerprint.event_id,
        target_id=best.case_id,
        confidence=confidence,
    )
    evidence_paths = sorted({path for r in relation_records for path in r.evidence_paths})

    # MERGE: 多信号叠加 + 高置信（spec §7.3：高置信、低歧义、可操作性明确）。
    # 触发条件：session + (identity 或 ioc)，或 identity + ioc，且置信度达标。
    merge_worthy = (
        (has_session and (has_identity or has_ioc))
        or (has_identity and has_ioc)
    ) and confidence >= merge_threshold

    if merge_worthy:
        explanation = (
            f"merge into case {best.case_id}: session={has_session}, "
            f"identity={has_identity}, ioc={has_ioc}, confidence={confidence:.2f}"
        )
        return CaseAssignmentDecision(
            decision=MERGE_DECISION,
            target_case_id=best.case_id,
            source_event_id=fingerprint.event_id,
            confidence=confidence,
            explanation=explanation,
            evidence_paths=evidence_paths,
            relation_records=relation_records,
        )

    if has_identity:
        explanation = (
            f"attach to case {best.case_id}: shared identity "
            f"({', '.join(k for _, k, _ in signals if k in _STRONG_IDENTITY_KEYS)}), "
            f"confidence={confidence:.2f}"
        )
        return CaseAssignmentDecision(
            decision=ATTACH_DECISION,
            target_case_id=best.case_id,
            source_event_id=fingerprint.event_id,
            confidence=confidence,
            explanation=explanation,
            evidence_paths=evidence_paths,
            relation_records=relation_records,
        )

    # 仅弱信号 → link（保留独立案件，建立软关联）。
    weak_signal_types = sorted({k for _, k, _ in signals if k in _WEAKER_KEYS})
    explanation = (
        f"link to case {best.case_id}: weak signals ({', '.join(weak_signal_types)}), "
        f"confidence={confidence:.2f}"
    )
    return CaseAssignmentDecision(
        decision=LINK_DECISION,
        target_case_id=best.case_id,
        source_event_id=fingerprint.event_id,
        confidence=confidence,
        explanation=explanation,
        evidence_paths=evidence_paths,
        relation_records=relation_records,
    )


def recall_and_decide(
    store: Any,
    fingerprint: MemoryFingerprint,
    *,
    top_k: int = 10,
    merge_threshold: float = MERGE_CONFIDENCE_THRESHOLD,
    behavior_signature: dict[str, Any] | None = None,
    exclude_event_id: str | None = None,
) -> tuple[CaseAssignmentDecision, list[RecalledEvidence], dict[str, Any]]:
    """便捷封装：召回 + 决策 + 元数据。

    返回 ``(decision, recalled_evidence, retrieval_meta)``。
    ``retrieval_meta`` 包含 ``degraded`` / ``reason`` / ``top_k`` / ``priorities_used``，
    供 case view bundle 的 retrieval_meta 字段使用，确保审计可回放。
    """
    result = recall_candidates(
        store,
        fingerprint,
        top_k=top_k,
        exclude_event_id=exclude_event_id,
        behavior_signature=behavior_signature,
    )

    if result.degraded:
        # 降级路径：保守 isolate，不抛异常。
        decision = CaseAssignmentDecision(
            decision=ISOLATE_DECISION,
            target_case_id=None,
            source_event_id=fingerprint.event_id,
            confidence=0.0,
            explanation=f"degraded recall: {result.error or 'unknown error'}",
            evidence_paths=[],
            relation_records=[],
        )
        meta = {
            "degraded": True,
            "reason": result.error or "recall_exception",
            "top_k": top_k,
            "priorities_used": [],
        }
        return decision, [], meta

    decision = decide_assignment(
        result.evidence,
        fingerprint,
        merge_threshold=merge_threshold,
    )
    priorities_used = sorted({ev.recall_priority for ev in result.evidence})
    meta = {
        "degraded": False,
        "reason": None,
        "top_k": top_k,
        "priorities_used": priorities_used,
        "candidate_count": len(result.evidence),
    }
    return decision, result.evidence, meta


def extract_behavior_signature(event_payload: dict[str, Any] | None) -> dict[str, Any]:
    """从 event payload 提取行为签名（label + protocol + port）。

    供 ``recall_candidates`` 的 behavior_signature 参数使用。仅返回非空字段，
    若 label 缺失则返回空 dict（行为召回需要至少 label + 一个次要维度）。
    """
    payload = event_payload if isinstance(event_payload, dict) else {}
    assessment = payload.get("edge_assessment")
    assessment = assessment if isinstance(assessment, dict) else {}
    flow_summary = payload.get("flow_summary")
    flow_summary = flow_summary if isinstance(flow_summary, dict) else {}

    label = assessment.get("edge_label")
    if not isinstance(label, str) or not label.strip():
        return {}

    signature: dict[str, Any] = {"edge_label": label.strip()}
    protocol = flow_summary.get("protocol")
    if isinstance(protocol, str) and protocol.strip():
        signature["protocol"] = protocol.strip()
    port = flow_summary.get("dst_port")
    if isinstance(port, int) and port > 0:
        signature["dst_port"] = port
    elif isinstance(port, str) and port.strip().isdigit():
        signature["dst_port"] = int(port.strip())
    return signature


def record_assignment_decision(
    store: Any,
    *,
    case_id: str,
    event_id: str,
    decision: CaseAssignmentDecision,
    retrieval_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """记录关联决策的审计轨迹：写关系边 + timeline 条目。

    对应设计文档 §9.4 / Task 4：任何关系变化都可回放。
    降级时（``degraded=True``）只写 timeline，不写关系边（因为决策是
    保守 isolate，没有关系可写）。
    失败不抛异常（只 log），确保不影响 edge 闭环（spec §9.3）。
    返回摘要 dict 供调用方观测。
    """
    meta = retrieval_meta if isinstance(retrieval_meta, dict) else {}
    degraded = bool(meta.get("degraded"))
    written_relations = 0

    if not degraded and decision.relation_records:
        for relation in decision.relation_records:
            try:
                store.insert_relation(relation.to_dict())
                written_relations += 1
            except Exception:
                # 单条关系写失败不阻塞其余写回（失败隔离）。
                logger.exception(
                    "insert_relation failed for %s; skipping (audit gap)",
                    getattr(relation, "relation_id", "?"),
                )

    timeline_payload = {
        "event_id": event_id,
        "decision": decision.decision,
        "target_case_id": decision.target_case_id,
        "confidence": decision.confidence,
        "explanation": decision.explanation,
        "degraded": degraded,
        "degraded_reason": meta.get("reason"),
        "relations_written": written_relations,
        "evidence_paths": list(decision.evidence_paths),
    }
    try:
        store.append_timeline_entry(
            case_id,
            "assignment_decision",
            timeline_payload,
            agent_role="central",
        )
    except Exception:
        logger.exception(
            "append_timeline_entry(assignment_decision) failed for case %s",
            case_id,
        )

    return {
        "decision": decision.decision,
        "target_case_id": decision.target_case_id,
        "degraded": degraded,
        "relations_written": written_relations,
    }
