"""Central 结构化记忆模型 — 关联检索与案件视图的基础数据结构。

本模块定义 central-agent 在做关联检索、案件归属决策、案件视图组装时使用的
结构化记忆原语。它遵循设计文档 §6/§7/§8 的约束：

- 记忆必须落到可查询的结构化状态中（不是 prompt 隐式上下文）。
- 关联必须可解释、可审计、可回放。
- LLM 只消费 case-level bundle，不承担长期记忆职责。
- 所有结构都可序列化为 JSON，便于落库与回放。

不依赖 pydantic，使用 dataclass 保持轻量；与 storage/main 层的 dict 流转保持
兼容（to_dict / from_dict 双向）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4

from .models import utc_now_iso


class RelationType(str, Enum):
    """关系记忆的边类型，对应设计文档 §6.4。

    每种关系都是可解释的关联信号，而不是黑箱相似度。
    """

    SAME_SESSION = "same_session"
    SHARED_IDENTITY = "shared_identity"
    SHARED_IOC = "shared_ioc"
    SAME_DST_IP = "same_dst_ip"
    SAME_DOMAIN = "same_domain"
    SIMILAR_BEHAVIOR_SIGNATURE = "similar_behavior_signature"
    CROSS_EDGE_CAMPAIGN = "cross_edge_campaign"


class DecisionType(str, Enum):
    """关联决策的四种结果，对应设计文档 §7.3。

    默认策略偏保守：优先 attach / link，merge 仅在高置信时发生；
    isolate 表示未找到任何历史关联，新建独立案件。
    """

    ATTACH = "attach"
    LINK = "link"
    MERGE = "merge"
    ISOLATE = "isolate"


# 字符串常量，方便外部模块直接使用而无需导入枚举。
ATTACH_DECISION = DecisionType.ATTACH.value
LINK_DECISION = DecisionType.LINK.value
MERGE_DECISION = DecisionType.MERGE.value
ISOLATE_DECISION = DecisionType.ISOLATE.value

# 召回优先级，对应设计文档 §7.1 的混合检索优先顺序。
PRIORITY_STRONG_RULE = 1
PRIORITY_BEHAVIOR = 2
PRIORITY_CASE_GRAPH = 3
PRIORITY_SIMILARITY = 4

# merge 决策所需的最低置信度阈值（设计文档 §7.3：高置信、低歧义、可操作性明确）。
MERGE_CONFIDENCE_THRESHOLD = 0.85

CASE_VIEW_BUNDLE_VERSION = "case-view/v1"


_RELATION_TYPE_VALUES = {rt.value for rt in RelationType}
_DECISION_TYPE_VALUES = {dt.value for dt in DecisionType}


def _clamp_confidence(value: Any) -> float:
    """把任意输入规范化为 [0.0, 1.0] 的 float。"""
    if isinstance(value, bool):
        # bool 是 int 的子类，先排除以免 0.0/1.0 误判。
        numeric = float(int(value))
    elif isinstance(value, int):
        numeric = float(value)
    elif isinstance(value, float):
        numeric = value
    else:
        raise ValueError("confidence must be a number in [0, 1].")
    if numeric != numeric:  # NaN 检测
        raise ValueError("confidence must not be NaN.")
    return max(0.0, min(1.0, numeric))


def _ensure_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        # 单个字符串不应当被拆成字符列表。
        return [value]
    if isinstance(value, (list, tuple)):
        result: list[str] = []
        for item in value:
            if isinstance(item, str):
                result.append(item)
        return result
    return []


def _ensure_str(value: Any) -> str:
    if isinstance(value, str):
        return value
    return ""


@dataclass
class RelationRecord:
    """关系记忆中的一条可审计关联边。

    source_id / target_id 可以是 case_id 或 event_id，取决于 relation_type
    与具体场景。evidence_paths 指向触发该关系的字段路径（如
    `event.identity.host_id`），用于回放与解释。
    """

    relation_id: str
    relation_type: str
    source_id: str
    target_id: str
    confidence: float
    evidence_paths: list[str]
    explanation: str
    created_at: str

    def __post_init__(self) -> None:
        if self.relation_type not in _RELATION_TYPE_VALUES:
            raise ValueError(
                f"relation_type must be one of {sorted(_RELATION_TYPE_VALUES)}; "
                f"got {self.relation_type!r}"
            )
        if not isinstance(self.source_id, str) or not self.source_id:
            raise ValueError("source_id must be a non-empty string.")
        if not isinstance(self.target_id, str) or not self.target_id:
            raise ValueError("target_id must be a non-empty string.")
        if self.source_id == self.target_id:
            raise ValueError("source_id and target_id must differ.")
        self.confidence = _clamp_confidence(self.confidence)
        self.evidence_paths = _ensure_str_list(self.evidence_paths)
        self.explanation = _ensure_str(self.explanation)
        if not isinstance(self.created_at, str) or not self.created_at:
            self.created_at = utc_now_iso()

    def to_dict(self) -> dict[str, Any]:
        return {
            "relation_id": self.relation_id,
            "relation_type": self.relation_type,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "confidence": self.confidence,
            "evidence_paths": list(self.evidence_paths),
            "explanation": self.explanation,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RelationRecord":
        return cls(
            relation_id=str(data["relation_id"]),
            relation_type=str(data["relation_type"]),
            source_id=str(data["source_id"]),
            target_id=str(data["target_id"]),
            confidence=data["confidence"],
            evidence_paths=list(data.get("evidence_paths") or []),
            explanation=str(data.get("explanation") or ""),
            created_at=str(data.get("created_at") or utc_now_iso()),
        )


@dataclass
class MemoryFingerprint:
    """从一个 event package 中抽取的强规则召回键。

    对应设计文档 §6.1（实体记忆）与 §7.1（强规则召回）。这些键是确定性、
    可审计的：相同输入永远产生相同指纹，可用于回放与测试。
    """

    event_id: str
    edge_id: str
    flow_id: str
    session_id: str
    host_ids: list[str] = field(default_factory=list)
    asset_ids: list[str] = field(default_factory=list)
    user_ids: list[str] = field(default_factory=list)
    src_ips: list[str] = field(default_factory=list)
    dst_ips: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    iocs: list[str] = field(default_factory=list)

    def recall_keys(self) -> list[tuple[str, str]]:
        """返回 (key_type, key_value) 元组列表，用于强规则召回。

        顺序固定（session → identity → flow → ioc），保证可回放。
        去重但保留首次出现顺序，便于审计。
        """
        keys: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        def push(key_type: str, values: list[str]) -> None:
            for value in values:
                cache_key = (key_type, value)
                if cache_key in seen:
                    continue
                seen.add(cache_key)
                keys.append(cache_key)

        push("session_id", [self.session_id] if self.session_id else [])
        push("host_id", self.host_ids)
        push("asset_id", self.asset_ids)
        push("user_id", self.user_ids)
        push("src_ip", self.src_ips)
        push("dst_ip", self.dst_ips)
        push("domain", self.domains)
        push("ioc", self.iocs)
        return keys

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "edge_id": self.edge_id,
            "flow_id": self.flow_id,
            "session_id": self.session_id,
            "host_ids": list(self.host_ids),
            "asset_ids": list(self.asset_ids),
            "user_ids": list(self.user_ids),
            "src_ips": list(self.src_ips),
            "dst_ips": list(self.dst_ips),
            "domains": list(self.domains),
            "iocs": list(self.iocs),
        }


def _collect_strings(value: Any) -> list[str]:
    """从标量或列表中收集非空、去空白后的字符串。"""
    if value is None:
        return []
    if isinstance(value, str):
        stripped = value.strip()
        return [stripped] if stripped else []
    if isinstance(value, (list, tuple)):
        result: list[str] = []
        for item in value:
            if isinstance(item, str):
                stripped = item.strip()
                if stripped:
                    result.append(stripped)
        return result
    return []


def extract_memory_fingerprint(
    *,
    event_id: str,
    edge_id: str,
    flow_id: str,
    session_id: str,
    event_payload: dict[str, Any] | None,
) -> MemoryFingerprint:
    """从 event package payload 抽取结构化记忆指纹。

    对应设计文档 §6.1。容忍缺失块（edge 上报可能省略某些字段），
    但 session_id / event_id / edge_id / flow_id 必须存在（它们是
    EventPackageIn 的必填字段）。
    """
    payload = event_payload if isinstance(event_payload, dict) else {}

    identity = payload.get("identity")
    identity = identity if isinstance(identity, dict) else {}
    flow_summary = payload.get("flow_summary")
    flow_summary = flow_summary if isinstance(flow_summary, dict) else {}
    evidence = payload.get("lightweight_evidence")
    evidence = evidence if isinstance(evidence, dict) else {}

    return MemoryFingerprint(
        event_id=event_id,
        edge_id=edge_id,
        flow_id=flow_id,
        session_id=session_id,
        host_ids=_collect_strings(identity.get("host_id")),
        asset_ids=_collect_strings(identity.get("asset_id")),
        user_ids=_collect_strings(identity.get("user_id")),
        src_ips=_collect_strings(flow_summary.get("src_ip")),
        dst_ips=_collect_strings(flow_summary.get("dst_ip")),
        domains=_collect_strings(flow_summary.get("domain")),
        iocs=_collect_strings(evidence.get("iocs")),
    )


@dataclass
class RecalledEvidence:
    """单个被召回的历史证据，附召回理由。

    对应设计文档 §7.2：召回结果必须可读、可审计，每个候选都要带命中原因。
    signal_summary 是 compact 摘要（label / 命中实体等），不是 raw payload。
    """

    case_id: str
    event_id: str
    edge_id: str
    reported_at: str
    recall_reason: str
    recall_priority: int
    signal_summary: dict[str, Any]
    confidence: float

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not self.case_id:
            raise ValueError("case_id must be a non-empty string.")
        if not isinstance(self.event_id, str) or not self.event_id:
            raise ValueError("event_id must be a non-empty string.")
        if not isinstance(self.edge_id, str) or not self.edge_id:
            raise ValueError("edge_id must be a non-empty string.")
        if not isinstance(self.reported_at, str):
            self.reported_at = ""
        if not isinstance(self.recall_reason, str):
            self.recall_reason = ""
        if not isinstance(self.signal_summary, dict):
            raise ValueError("signal_summary must be a dict (compact signal, not raw payload).")
        self.confidence = _clamp_confidence(self.confidence)
        if not isinstance(self.recall_priority, int) or self.recall_priority < 0:
            self.recall_priority = PRIORITY_SIMILARITY

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "event_id": self.event_id,
            "edge_id": self.edge_id,
            "reported_at": self.reported_at,
            "recall_reason": self.recall_reason,
            "recall_priority": self.recall_priority,
            "signal_summary": dict(self.signal_summary),
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RecalledEvidence":
        return cls(
            case_id=str(data["case_id"]),
            event_id=str(data["event_id"]),
            edge_id=str(data["edge_id"]),
            reported_at=str(data.get("reported_at") or ""),
            recall_reason=str(data.get("recall_reason") or ""),
            recall_priority=int(data.get("recall_priority") or PRIORITY_SIMILARITY),
            signal_summary=dict(data.get("signal_summary") or {}),
            confidence=data.get("confidence", 0.0),
        )


@dataclass
class CaseAssignmentDecision:
    """关联检索的最终决策：attach / link / merge / isolate。

    对应设计文档 §7.3。决策必须可从输入证据复现，因此保留 explanation、
    evidence_paths 与 relation_records。
    """

    decision: str
    target_case_id: str | None
    source_event_id: str
    confidence: float
    explanation: str
    evidence_paths: list[str]
    relation_records: list[RelationRecord]

    def __post_init__(self) -> None:
        if self.decision not in _DECISION_TYPE_VALUES:
            raise ValueError(
                f"decision must be one of {sorted(_DECISION_TYPE_VALUES)}; "
                f"got {self.decision!r}"
            )
        if not isinstance(self.source_event_id, str) or not self.source_event_id:
            raise ValueError("source_event_id must be a non-empty string.")
        self.confidence = _clamp_confidence(self.confidence)
        self.evidence_paths = _ensure_str_list(self.evidence_paths)
        self.explanation = _ensure_str(self.explanation)
        if not isinstance(self.relation_records, list):
            self.relation_records = []
        # merge 决策必须满足最低置信度阈值。
        if self.decision == MERGE_DECISION and self.confidence < MERGE_CONFIDENCE_THRESHOLD:
            raise ValueError(
                f"merge decision requires confidence >= {MERGE_CONFIDENCE_THRESHOLD}; "
                f"got {self.confidence}"
            )
        # attach / link / merge 必须有 target_case_id；isolate 必须没有。
        if self.decision == ISOLATE_DECISION:
            if self.target_case_id is not None:
                raise ValueError("isolate decision must not carry a target_case_id.")
        else:
            if not isinstance(self.target_case_id, str) or not self.target_case_id:
                raise ValueError(
                    f"{self.decision} decision requires a non-empty target_case_id."
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "target_case_id": self.target_case_id,
            "source_event_id": self.source_event_id,
            "confidence": self.confidence,
            "explanation": self.explanation,
            "evidence_paths": list(self.evidence_paths),
            "relation_records": [r.to_dict() for r in self.relation_records],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CaseAssignmentDecision":
        relations_raw = data.get("relation_records") or []
        relations = [
            RelationRecord.from_dict(item)
            for item in relations_raw
            if isinstance(item, dict)
        ]
        return cls(
            decision=str(data["decision"]),
            target_case_id=data.get("target_case_id"),
            source_event_id=str(data["source_event_id"]),
            confidence=data.get("confidence", 0.0),
            explanation=str(data.get("explanation") or ""),
            evidence_paths=list(data.get("evidence_paths") or []),
            relation_records=relations,
        )


@dataclass
class CaseViewBundle:
    """LLM 裁决输入：召回后的最小决策包。

    对应设计文档 §8：LLM 的输入应是紧凑的 case bundle，包括
    case header / 当前 event / 相关历史案件摘要 / correlation summary /
    recent timeline / 已召回的高信号证据。

    retrieval_meta 记录降级状态与召回边界，确保审计可回放。
    """

    case_id: str
    case_header: dict[str, Any]
    current_event: dict[str, Any]
    correlation_summary: dict[str, Any]
    recent_timeline: list[dict[str, Any]]
    recalled_evidence: list[RecalledEvidence]
    related_cases: list[dict[str, Any]]
    retrieval_meta: dict[str, Any]
    bundle_version: str = CASE_VIEW_BUNDLE_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not self.case_id:
            raise ValueError("case_id must be a non-empty string.")
        if not isinstance(self.case_header, dict):
            self.case_header = {}
        if not isinstance(self.current_event, dict):
            self.current_event = {}
        if not isinstance(self.correlation_summary, dict):
            self.correlation_summary = {}
        if not isinstance(self.recent_timeline, list):
            self.recent_timeline = []
        if not isinstance(self.recalled_evidence, list):
            self.recalled_evidence = []
        if not isinstance(self.related_cases, list):
            self.related_cases = []
        if not isinstance(self.retrieval_meta, dict):
            self.retrieval_meta = {}
        if not isinstance(self.bundle_version, str) or not self.bundle_version:
            self.bundle_version = CASE_VIEW_BUNDLE_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "case_header": dict(self.case_header),
            "current_event": dict(self.current_event),
            "correlation_summary": dict(self.correlation_summary),
            "recent_timeline": [dict(item) if isinstance(item, dict) else item for item in self.recent_timeline],
            "recalled_evidence": [
                ev.to_dict() if isinstance(ev, RecalledEvidence) else ev
                for ev in self.recalled_evidence
            ],
            "related_cases": [
                dict(item) if isinstance(item, dict) else item
                for item in self.related_cases
            ],
            "retrieval_meta": dict(self.retrieval_meta),
            "bundle_version": self.bundle_version,
        }


def new_relation_id() -> str:
    """生成新的 relation_id。"""
    return str(uuid4())
