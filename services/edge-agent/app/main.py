"""
探微 (Tanwei) - Edge Agent 主程序
EdgeAgent 核心大脑：五阶段工作流执行

API 端点：
- GET /health - 健康检查
- POST /api/detect - 启动检测流程
- GET /api/status/{task_id} - 查询任务状态
- GET /api/result/{task_id} - 获取检测结果
"""

import asyncio
import json
import os
import sys
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Any

import aiofiles
import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from loguru import logger

from .central_reporter import CentralReporter
from .classification_model_client import (
    ClassificationModelClient,
    ModelServiceError,
    OpenAICompatibleModelClient,
)
from .classification_guardrail_policy import GuardrailPolicy
from .classification_guardrails import apply_guardrails
from .evidence_cache import EvidenceCache
try:
    from .flow_processor import FlowProcessor, Flow, FiveTuple, PacketInfo
except ImportError:
    from .flow_processor import FlowProcessor, Flow

    FiveTuple = None
    PacketInfo = Any
from .incident_aggregator import aggregate_incidents
from .observation_policy import ObservationPolicy
from .report_mapper import build_edge_report_payload
from .report_mapper import build_event_package
from .traffic_tokenizer import TrafficTokenizer
from .windowing import PacketEnvelope, SuspiciousWindow, SuspiciousWindowManager
from .deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow
from .deep_analysis_progress import build_deep_analysis_snapshot
from .flow_sketch_store import FlowSketchStore
from .runtime_types import TaskRuntimeSnapshot
from .streaming_replay import StreamingReplayDriver


# ============================================================
# 日志配置
# ============================================================

from .logging_config import setup_logger as _setup_logger


def setup_logger():
    """配置 logger（委托给 logging_config 模块）"""
    log = _setup_logger("edge-agent")
    log_file = os.environ.get("LOG_FILE")
    if log_file:
        logger.add(
            sink=log_file,
            format='{"timestamp": "{time:YYYY-MM-DDTHH:mm:ss.SSSZ}", "level": "{level}", "service": "edge-agent", "function": "{function}", "line": {line}, "message": "{message}"}',
            level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            rotation="10 MB",
            retention="7 days",
            compression="gz",
            enqueue=True,
        )
    return log


logger = setup_logger()


# ============================================================
# 配置
# ============================================================

SVM_SERVICE_URL = os.environ.get("SVM_SERVICE_URL", "http://svm-filter-service:8001")
CLASSIFICATION_MODEL_BASE_URL = os.environ.get(
    "CLASSIFICATION_MODEL_BASE_URL", "http://central-edge-model-service:8090"
).strip()
CLASSIFICATION_MODEL_NAME = os.environ.get(
    "CLASSIFICATION_MODEL_NAME", "qwen3.5-0.8b"
).strip() or "qwen3.5-0.8b"
CLASSIFICATION_API_KEY = os.environ.get("CLASSIFICATION_API_KEY", "").strip()
CLASSIFICATION_REQUEST_TIMEOUT_SECONDS = float(
    os.environ.get("CLASSIFICATION_REQUEST_TIMEOUT_SECONDS", "30")
)
# Token budget for the LLM classification response. The 4-field JSON schema
# (label/confidence/rationale/evidence_signals) needs headroom for a verbose
# rationale; the old default of 96 truncated almost every response and caused
# parse failures. 256 + the "rationale under 40 words" prompt constraint keeps
# output complete while staying fast.
CLASSIFICATION_MAX_TOKENS = int(
    os.environ.get("CLASSIFICATION_MAX_TOKENS", "256")
)
CLASSIFICATION_ADAPTER_NAME = os.environ.get("CLASSIFICATION_ADAPTER_NAME", "").strip()
MAX_TIME_WINDOW = int(os.environ.get("MAX_TIME_WINDOW", "60"))
MAX_PACKET_COUNT = int(os.environ.get("MAX_PACKET_COUNT", "10"))
MAX_TOKEN_LENGTH = int(os.environ.get("MAX_TOKEN_LENGTH", "690"))
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "/app/uploads")
CENTRAL_AGENT_URL = os.environ.get("CENTRAL_AGENT_URL", "").strip()
CENTRAL_AGENT_TIMEOUT_SECONDS = float(os.environ.get("CENTRAL_AGENT_TIMEOUT_SECONDS", "5"))
EDGE_ID = os.environ.get("EDGE_ID", "edge1").strip() or "edge1"
EVIDENCE_CACHE_TTL_SECONDS = int(os.environ.get("EVIDENCE_CACHE_TTL_SECONDS", "900"))
GUARDRAIL_POLICY = GuardrailPolicy.from_env()

# 版本信息
AGENT_VERSION = "1.0.0"


# ============================================================
# 数据模型
# ============================================================

class TaskStage(str, Enum):
    """任务阶段枚举

    Stage 顺序对齐 ``docs/references/api_specs.md`` 的契约真源，前端
    ``view-models.ts`` 的 PIPELINE 按同一序列绘制链路；任何枚举值缺失或
    上报跳过都会在前端表现为永久灰色的"已排队"节点（视觉断层）。
    """
    PENDING = "pending"
    PACKET_INTAKE = "packet_intake"
    FLOW_SKETCH = "flow_sketch"
    FLOW_RECONSTRUCTION = "flow_reconstruction"
    SVM_PREFILTER = "svm_prefilter"
    WINDOWED_REASSEMBLY = "windowed_reassembly"
    DEEP_ANALYSIS = "deep_analysis"
    ARCHIVE_REPORT = "archive_report"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskStatus(BaseModel):
    """任务状态"""
    task_id: str
    status: str
    stage: str
    progress: int
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = Field(default_factory=dict)
    message: str = ""
    created_at: str | None = None
    updated_at: str | None = None
    last_progress_at: str | None = None


@dataclass
class Task:
    """异步任务"""
    task_id: str
    status: str = "pending"
    stage: TaskStage | str = TaskStage.PENDING
    progress: int = 0
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = field(default_factory=dict)
    message: str = "Task created"
    last_progress_at: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    pcap_path: Optional[str] = None
    pcap_size: int = 0
    result: Optional[dict] = None
    error: Optional[str] = None
    stalled_reason: Optional[str] = None
    replay_cursor: Dict[str, Any] = field(default_factory=dict)
    active_window_count: int = 0
    queue_depth: int = 0
    recent_stage_events: List[dict[str, Any]] = field(default_factory=list)


@dataclass
class AnomalyFlow:
    """异常流信息"""
    five_tuple: dict
    label: str
    confidence: float
    timestamp: str
    flow_metadata: dict
    token_info: dict


# ============================================================
# 全局状态
# ============================================================

# 任务存储（生产环境应使用 Redis）
tasks: Dict[str, Task] = {}

# 启动时间
START_TIME = time.time()
central_reporter = CentralReporter(
    base_url=CENTRAL_AGENT_URL,
    timeout_seconds=CENTRAL_AGENT_TIMEOUT_SECONDS,
)
evidence_cache = EvidenceCache(default_ttl_seconds=EVIDENCE_CACHE_TTL_SECONDS)
observation_policy = ObservationPolicy(default_ttl_seconds=EVIDENCE_CACHE_TTL_SECONDS)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def serialize_stage(stage: TaskStage | str) -> str:
    return stage.value if isinstance(stage, TaskStage) else str(stage)


def serialize_status(status: TaskStage | str) -> str:
    return status.value if isinstance(status, TaskStage) else str(status)


def serialize_timestamp(value: float | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return datetime.fromtimestamp(value, timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_runtime_snapshot(task: Task) -> TaskRuntimeSnapshot:
    return TaskRuntimeSnapshot(
        task_id=task.task_id,
        status=serialize_status(task.status),
        stage=serialize_stage(task.stage),
        overall_progress=task.overall_progress,
        stage_progress=task.stage_progress,
        stage_counters=dict(task.stage_counters),
        last_progress_at=task.last_progress_at,
        updated_at=serialize_timestamp(task.updated_at),
        stalled_reason=task.stalled_reason,
        recoverable=serialize_status(task.status) in {"pending", "active", "stalled"},
        replay_cursor=dict(task.replay_cursor),
        active_window_count=task.active_window_count,
        queue_depth=task.queue_depth,
        recent_stage_events=list(task.recent_stage_events),
        per_edge_progress={},
    )


def update_task_progress(
    task: Task,
    *,
    stage: TaskStage,
    overall_progress: int,
    stage_progress: int,
    counters: Dict[str, int],
    message: str,
    replay_cursor: Dict[str, Any] | None = None,
    active_window_count: int | None = None,
    queue_depth: int | None = None,
    stalled_reason: str | None = None,
) -> None:
    previous_stage = serialize_stage(task.stage)
    task.status = "active"
    task.stage = stage
    task.progress = overall_progress
    task.overall_progress = overall_progress
    task.stage_progress = stage_progress
    task.stage_counters = counters
    task.message = message
    task.last_progress_at = utc_now_iso()
    task.updated_at = time.time()
    task.stalled_reason = stalled_reason
    if replay_cursor is not None:
        task.replay_cursor = dict(replay_cursor)
    if active_window_count is not None:
        task.active_window_count = active_window_count
    if queue_depth is not None:
        task.queue_depth = queue_depth
    current_stage = serialize_stage(stage)
    if previous_stage != current_stage:
        task.recent_stage_events.append(
            {
                "stage": current_stage,
                "message": message,
                "timestamp": task.last_progress_at,
            }
        )
        task.recent_stage_events = task.recent_stage_events[-8:]


def flow_key_from_dict(five_tuple: dict[str, Any]) -> tuple[str, int, str, int, str]:
    return (
        str(five_tuple.get("src_ip", "")),
        int(five_tuple.get("src_port", 0)),
        str(five_tuple.get("dst_ip", "")),
        int(five_tuple.get("dst_port", 0)),
        str(five_tuple.get("protocol", "TCP")),
    )


def packet_flags_to_names(tcp_flags: int) -> set[str]:
    flags: set[str] = set()
    if tcp_flags & 0x01:
        flags.add("FIN")
    if tcp_flags & 0x04:
        flags.add("RST")
    if tcp_flags & 0x02:
        flags.add("SYN")
    if tcp_flags & 0x10:
        flags.add("ACK")
    return flags


def payload_preview_from_bytes(payload: bytes) -> str:
    if not payload:
        return ""
    preview = payload[:32]
    try:
        decoded = preview.decode("utf-8", errors="ignore").strip()
    except Exception:
        decoded = ""
    return decoded or preview.hex()


def five_tuple_to_dict(flow_key: tuple[str, int, str, int, str]) -> dict[str, Any]:
    src_ip, src_port, dst_ip, dst_port, protocol = flow_key
    return {
        "src_ip": src_ip,
        "src_port": src_port,
        "dst_ip": dst_ip,
        "dst_port": dst_port,
        "protocol": protocol,
    }


def make_flow(flow_key: tuple[str, int, str, int, str]) -> Flow:
    if FiveTuple is None:
        raise RuntimeError("FiveTuple unavailable for strict streaming replay")
    return Flow(
        five_tuple=FiveTuple(
            src_ip=flow_key[0],
            src_port=flow_key[1],
            dst_ip=flow_key[2],
            dst_port=flow_key[3],
            protocol=flow_key[4],
        )
    )


def record_packet_for_flow(
    flow: Flow,
    packet_info: PacketInfo,
    *,
    max_packet_count: int,
    max_time_window: int,
    flow_key: tuple[str, int, str, int, str] | None = None,
    policy: ObservationPolicy | None = None,
) -> bool:
    if policy is not None and flow_key is not None:
        limits = policy.effective_flow_limits(
            flow_key,
            max_packet_count=max_packet_count,
            max_time_window=max_time_window,
        )
        max_packet_count = int(limits["max_packet_count"])
        max_time_window = int(limits["max_time_window"])
    if flow.packet_count >= max_packet_count:
        return False
    if flow.packet_count > 0 and (packet_info.timestamp - flow.start_time) > max_time_window:
        return False
    flow.add_packet(packet_info)
    return True


def count_packets_in_pcap(pcap_path: str) -> int:
    from scapy.all import PcapReader

    total = 0
    with PcapReader(pcap_path) as pcap_reader:
        for _ in pcap_reader:
            total += 1
    return total


def iter_packet_events_from_reader(flow_processor: FlowProcessor, pcap_path: str):
    from scapy.all import PcapReader

    with PcapReader(pcap_path) as pcap_reader:
        for packet in pcap_reader:
            five_tuple = flow_processor._get_five_tuple(packet)
            if five_tuple is None:
                continue
            packet_info = flow_processor._get_packet_info(packet)
            if packet_info is None:
                continue
            normalized = flow_processor._normalize_five_tuple(five_tuple)
            yield {
                "flow_key": (
                    normalized.src_ip,
                    normalized.src_port,
                    normalized.dst_ip,
                    normalized.dst_port,
                    normalized.protocol,
                ),
                "packet_info": packet_info,
            }


def iter_packet_events_from_flows(flows: List[Flow]):
    for flow in flows:
        flow_key = flow_key_from_dict(flow.five_tuple.to_dict())
        for packet_info in flow.packets:
            yield {
                "flow_key": flow_key,
                "packet_info": packet_info,
            }


def build_packet_replay_source(task: Task, flow_processor: FlowProcessor) -> tuple[int, Any]:
    if can_use_strict_streaming_replay(task, flow_processor):
        total_packets = count_packets_in_pcap(task.pcap_path)
        return total_packets, iter_packet_events_from_reader(flow_processor, task.pcap_path)

    flows, pcap_stats = flow_processor.process_pcap(task.pcap_path)
    total_packets = int(pcap_stats.get("total_packets", sum(flow.packet_count for flow in flows)))
    return total_packets, iter_packet_events_from_flows(flows)


def can_use_strict_streaming_replay(task: Task, flow_processor: FlowProcessor) -> bool:
    return bool(
        FiveTuple is not None
        and task.pcap_path
        and os.path.exists(task.pcap_path)
        and all(
            hasattr(flow_processor, attribute)
            for attribute in ("_get_five_tuple", "_get_packet_info", "_normalize_five_tuple")
        )
    )


def enqueue_window(scheduler: DeepAnalysisScheduler, window: SuspiciousWindow) -> None:
    scheduler.enqueue(
        ScheduledWindow(
            window_id=window.window_id,
            flow_key=window.flow_key,
            started_at=window.started_at,
            last_seen_at=window.last_seen_at,
            packet_count=window.packet_count,
            byte_count=window.byte_count,
            close_reason=window.close_reason,
            svm_confidence=window.svm_confidence,
            payload_preview=window.payload_preview,
        )
    )


# ============================================================
# FastAPI 应用
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    await startup_event()
    try:
        yield
    finally:
        await shutdown_event()


app = FastAPI(
    title="Tanwei Edge Agent",
    description="Edge Agent Core - 五阶段检测工作流",
    version=AGENT_VERSION,
    lifespan=lifespan,
)


# ============================================================
# 服务调用客户端
# ============================================================

from .svm_client import classify as _svm_classify, close_client as _svm_close_client


async def call_svm_service(features: dict) -> dict:
    """
    调用 SVM 过滤服务（委托给 svm_client 模块，复用连接池）
    """
    return await _svm_classify(features)


def build_classification_model_client() -> ClassificationModelClient:
    return OpenAICompatibleModelClient(
        base_url=CLASSIFICATION_MODEL_BASE_URL,
        model_name=CLASSIFICATION_MODEL_NAME,
        api_key=CLASSIFICATION_API_KEY or None,
        timeout_seconds=CLASSIFICATION_REQUEST_TIMEOUT_SECONDS,
    )


# ============================================================
# 检测工作流
# ============================================================

def refresh_result_metrics(result: dict[str, Any], original_size_bytes: int) -> None:
    metrics = result.setdefault("metrics", {})
    statistics = result.setdefault("statistics", {})
    json_output_bytes = metrics.get("json_output_size_bytes", 0)

    while True:
        if original_size_bytes > 0:
            bandwidth_reduction = ((original_size_bytes - json_output_bytes) / original_size_bytes) * 100
        else:
            bandwidth_reduction = 0.0

        rounded_reduction = max(0.0, round(bandwidth_reduction, 2))
        metrics["json_output_size_bytes"] = json_output_bytes
        metrics["bandwidth_saved_percent"] = rounded_reduction
        statistics["bandwidth_reduction"] = f"{rounded_reduction}%"

        exact_size = len(json.dumps(result).encode("utf-8"))
        if exact_size == json_output_bytes:
            break
        json_output_bytes = exact_size

    if original_size_bytes > 0:
        bandwidth_reduction = ((original_size_bytes - json_output_bytes) / original_size_bytes) * 100
    else:
        bandwidth_reduction = 0.0
    rounded_reduction = max(0.0, round(bandwidth_reduction, 2))
    metrics["json_output_size_bytes"] = json_output_bytes
    metrics["bandwidth_saved_percent"] = rounded_reduction
    statistics["bandwidth_reduction"] = f"{rounded_reduction}%"


async def attach_central_reporting(task: Task) -> dict[str, Any]:
    if not task.result:
        return {"status": "skipped", "message": "task.result is empty"}

    meta = task.result.setdefault("meta", {})
    threats = task.result.get("threats") or []
    primary_threat: dict[str, Any] = {}
    if threats and isinstance(threats[0], dict):
        primary_threat = threats[0]
    flow_id = str(primary_threat.get("id") or f"flow-{task.task_id}")
    event_id = str(meta.get("event_id") or f"event-{task.task_id}")
    session_id = str(meta.get("session_id") or task.task_id)
    evidence_id = str(meta.get("evidence_id") or f"evidence-{task.task_id}")
    available_levels = ["summary_plus", "evidence_plus", "correlated_flows", "raw_window"]

    event_package = build_event_package(
        task.result,
        edge_id=EDGE_ID,
        event_id=event_id,
        flow_id=flow_id,
        session_id=session_id,
        evidence_id=evidence_id,
        available_levels=available_levels,
    )
    retrieval_handle = event_package.get("event", {}).get("retrieval_handle")
    if isinstance(retrieval_handle, dict):
        retrieval_handle["cache_ttl_seconds"] = evidence_cache.default_ttl_seconds
    meta["event_id"] = event_id
    meta["session_id"] = session_id
    meta["evidence_id"] = evidence_id
    _cache_event_evidence(
        result=task.result,
        event_id=event_id,
        evidence_id=evidence_id,
    )

    report_payload = build_edge_report_payload(
        task.result,
        edge_id=EDGE_ID,
        max_time_window=MAX_TIME_WINDOW,
        max_packet_count=MAX_PACKET_COUNT,
        max_token_length=MAX_TOKEN_LENGTH,
    )

    try:
        report_status = await central_reporter.report(report_payload)
    except Exception as exc:
        report_status = {
            "status": "failed",
            "error_code": "CENTRAL_REPORT_UPLOAD_FAILED",
            "message": str(exc),
        }

    try:
        status = await central_reporter.report_event(event_package)
    except Exception as exc:
        status = {
            "status": "failed",
            "error_code": "CENTRAL_EVENT_UPLOAD_FAILED",
            "message": str(exc),
        }

    if not status.get("event_id"):
        status["event_id"] = event_id
    status["report_status"] = report_status
    status["evidence_id"] = evidence_id
    meta["central_reporting"] = status
    refresh_result_metrics(task.result, task.pcap_size)
    return status


def _cache_event_evidence(*, result: dict[str, Any], event_id: str, evidence_id: str) -> None:
    threats = result.get("threats") or []
    primary_threat: dict[str, Any] = {}
    if threats and isinstance(threats[0], dict):
        primary_threat = threats[0]
    primary_classification = primary_threat.get("classification") if isinstance(primary_threat, dict) else {}
    primary_label = "Unknown"
    if isinstance(primary_classification, dict):
        primary_label = str(primary_classification.get("primary_label") or "Unknown")

    summary = {
        "headline": f"{len(threats)} threat(s) detected on {EDGE_ID}",
        "threat_count": len(threats),
        "edge_label": primary_label,
        "reported_at": result.get("meta", {}).get("timestamp"),
    }
    evidence = {
        "threat": primary_threat if isinstance(primary_threat, dict) else {},
        "statistics": result.get("statistics", {}),
        "metrics": result.get("metrics", {}),
    }
    correlated_flows = []
    for index, threat in enumerate(threats, start=1):
        if not isinstance(threat, dict):
            continue
        classification = threat.get("classification")
        flow_metadata = threat.get("flow_metadata")
        correlated_flows.append(
            {
                "flow_id": threat.get("id") or f"{event_id}-flow-{index}",
                "five_tuple": threat.get("five_tuple", {}),
                "edge_label": classification.get("primary_label") if isinstance(classification, dict) else None,
                "confidence": classification.get("confidence") if isinstance(classification, dict) else None,
                "packet_count": flow_metadata.get("packet_count") if isinstance(flow_metadata, dict) else None,
                "byte_count": flow_metadata.get("byte_count") if isinstance(flow_metadata, dict) else None,
            }
        )

    raw_window = None
    if isinstance(primary_threat, dict):
        token_info = primary_threat.get("token_info", {})
        snippet = None
        if isinstance(token_info, dict):
            snippets = token_info.get("sanitized_snippets") or []
            if snippets:
                snippet = snippets[0]
        raw_window = {
            "window_seconds": min(MAX_TIME_WINDOW, 10),
            "snippet": snippet,
        }

    evidence_cache.put(
        event_id=event_id,
        evidence_id=evidence_id,
        summary=summary,
        evidence=evidence,
        correlated_flows=correlated_flows,
        raw_window=raw_window,
    )


async def run_detection_pipeline(task_id: str):
    """
    执行五阶段检测工作流

    阶段1：基于五元组的流重组
    阶段2：双重特征截断
    阶段3：SVM 初筛调用
    阶段4：跨模态对齐与分词
    阶段5：LLM 标签化与 JSON 封装
    """
    task = tasks.get(task_id)
    if not task:
        logger.error(f"Task not found: {task_id}")
        return

    try:
        # 初始化处理器
        flow_processor = FlowProcessor(
            max_time_window=MAX_TIME_WINDOW,
            max_packet_count=MAX_PACKET_COUNT
        )
        tokenizer = TrafficTokenizer(max_token_length=MAX_TOKEN_LENGTH)
        model_client = build_classification_model_client()

        window_manager = SuspiciousWindowManager(
            packet_limit=32,
            time_limit_seconds=2,
            idle_timeout_seconds=1,
            observation_policy=observation_policy,
        )
        scheduler = DeepAnalysisScheduler(
            max_inflight=2,
            merge_gap_seconds=0.5,
            promotion_confidence=0.85,
            observation_policy=observation_policy,
        )
        normal_count = 0
        logger.info(f"[Task {task_id}] Stage 1: Packet intake")
        if can_use_strict_streaming_replay(task, flow_processor):
            total_packets, packet_stream = build_packet_replay_source(task, flow_processor)

            if total_packets == 0:
                update_task_progress(
                    task,
                    stage=TaskStage.ARCHIVE_REPORT,
                    overall_progress=90,
                    stage_progress=100,
                    counters={
                        "packets_ingested": total_packets,
                        "flows_sketch_built": 0,
                        "windows_completed": 0,
                    },
                    message="无有效流，正在归档空结果",
                    replay_cursor={"packets_ingested": total_packets, "total_packets": total_packets},
                )
                task.result = {
                    "meta": {
                        "task_id": task_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "agent_version": AGENT_VERSION,
                        "processing_time_ms": int((time.time() - task.created_at) * 1000)
                    },
                    "statistics": {
                        "total_packets": total_packets,
                        "total_flows": 0,
                        "normal_flows_dropped": 0,
                        "anomaly_flows_detected": 0,
                        "svm_filter_rate": "0.00%",
                        "bandwidth_reduction": "0.00%"
                    },
                    "threats": [],
                    "metrics": {
                        "original_pcap_size_bytes": task.pcap_size,
                        "json_output_size_bytes": 0,
                        "bandwidth_saved_percent": 0.0
                    }
                }
                await attach_central_reporting(task)
                task.status = "completed"
                task.stage = TaskStage.COMPLETED
                task.progress = 100
                task.overall_progress = 100
                task.stage_progress = 100
                task.message = "No valid flows detected"
                task.last_progress_at = utc_now_iso()
                task.updated_at = time.time()
                return

            logger.info(f"[Task {task_id}] Stage 2-4: Streaming replay and filtering")

            driver = StreamingReplayDriver(batch_size=32)
            sketch_store = FlowSketchStore(min_packets_before_prefilter=3)
            flow_cache: Dict[tuple[str, int, str, int, str], Flow] = {}
            evaluated_flows: set[tuple[str, int, str, int, str]] = set()
            suspicious_flows: set[tuple[str, int, str, int, str]] = set()
            last_packet_timestamp = 0.0
            total_windows_submitted = 0

            for replay_batch in driver.iter_batches(packet_stream, total_packets=total_packets):
                replay_cursor = {
                    "packets_ingested": replay_batch.cursor.packets_ingested,
                    "total_packets": replay_batch.cursor.total_packets,
                }
                packet_progress = int(
                    (replay_batch.cursor.packets_ingested / max(replay_batch.cursor.total_packets, 1)) * 100
                )
                safe_total_packets = max(replay_batch.cursor.total_packets, 1)
                batch_evaluated_before = len(evaluated_flows)

                for replay_packet in replay_batch.packets:
                    flow_key = replay_packet["flow_key"]
                    packet_info = replay_packet["packet_info"]
                    last_packet_timestamp = packet_info.timestamp

                    flow = flow_cache.get(flow_key)
                    if flow is None:
                        flow = make_flow(flow_key)
                        flow_cache[flow_key] = flow

                    if not record_packet_for_flow(
                        flow,
                        packet_info,
                        max_packet_count=flow_processor.max_packet_count,
                        max_time_window=flow_processor.max_time_window,
                        flow_key=flow_key,
                        policy=observation_policy,
                    ):
                        continue

                    ready = sketch_store.ingest_packet(
                        flow_key,
                        packet_size=packet_info.size,
                        timestamp=packet_info.timestamp,
                        tcp_flags=packet_flags_to_names(packet_info.tcp_flags),
                    )

                    if ready and flow_key not in evaluated_flows:
                        features = flow_processor.extract_unified_features(flow)
                        svm_result = await call_svm_service(features)
                        evaluated_flows.add(flow_key)

                        if svm_result.get("prediction", 0) == 1:
                            confidence = float(svm_result.get("confidence", 0.5))
                            suspicious_flows.add(flow_key)
                            for cached_packet in flow.packets:
                                for window in window_manager.ingest(
                                    flow_key=flow_key,
                                    packet=PacketEnvelope(
                                        timestamp=cached_packet.timestamp,
                                        tcp_flags=packet_flags_to_names(cached_packet.tcp_flags),
                                        payload_preview=payload_preview_from_bytes(cached_packet.payload),
                                        size=cached_packet.size,
                                    ),
                                    svm_confidence=confidence,
                                ):
                                    enqueue_window(scheduler, window)
                        else:
                            normal_count += 1
                    elif flow_key in suspicious_flows and flow.packet_count > sketch_store.min_packets_before_prefilter:
                        for window in window_manager.ingest(
                            flow_key=flow_key,
                            packet=PacketEnvelope(
                                timestamp=packet_info.timestamp,
                                tcp_flags=packet_flags_to_names(packet_info.tcp_flags),
                                payload_preview=payload_preview_from_bytes(packet_info.payload),
                                size=packet_info.size,
                            ),
                        ):
                            enqueue_window(scheduler, window)

                for window in window_manager.flush_idle(now=last_packet_timestamp):
                    enqueue_window(scheduler, window)

                new_windows = scheduler.queued_count + scheduler.inflight_count - total_windows_submitted
                total_windows_submitted = scheduler.queued_count + scheduler.inflight_count
                batch_evaluated = len(evaluated_flows) - batch_evaluated_before
                safe_total_flows = max(len(flow_cache), 1)

                if batch_evaluated > 0:
                    eval_ratio = len(evaluated_flows) / safe_total_flows
                    update_task_progress(
                        task,
                        stage=TaskStage.SVM_PREFILTER,
                        overall_progress=min(50, 30 + int(eval_ratio * 20)),
                        stage_progress=min(100, int(eval_ratio * 100)),
                        counters={
                            "evaluated": len(evaluated_flows),
                            "prefilter_ready": len(evaluated_flows),
                            "total_candidates": len(flow_cache),
                            "flows_marked_normal": normal_count,
                            "flows_marked_suspicious": len(suspicious_flows),
                        },
                        message="SVM 粗筛中",
                        replay_cursor=replay_cursor,
                        active_window_count=window_manager.snapshot_counts()["active_windows"],
                        queue_depth=scheduler.queued_count + scheduler.inflight_count,
                    )
                elif total_windows_submitted > 0:
                    window_ratio = min(1.0, total_windows_submitted / max(safe_total_flows, 1))
                    update_task_progress(
                        task,
                        stage=TaskStage.WINDOWED_REASSEMBLY,
                        overall_progress=min(65, 50 + int(window_ratio * 15)),
                        stage_progress=min(100, int(window_ratio * 100)),
                        counters={
                            "flows_marked_normal": normal_count,
                            "flows_marked_suspicious": len(suspicious_flows),
                            "windows_completed": total_windows_submitted,
                            "active_windows": window_manager.snapshot_counts()["active_windows"],
                        },
                        message="正在封装窗口分析单元",
                        replay_cursor=replay_cursor,
                        active_window_count=window_manager.snapshot_counts()["active_windows"],
                        queue_depth=scheduler.queued_count + scheduler.inflight_count,
                    )
                else:
                    # Distinguish the three physical sub-stages that the
                    # api_specs contract exposes as independent pipeline nodes
                    # (packet_intake → flow_sketch → flow_reconstruction). The
                    # previous implementation collapsed all three into a single
                    # packet_intake report, which left flow_sketch /
                    # flow_reconstruction permanently "queued" on the console
                    # — a visual break in the progress chain.
                    sketch_counts = sketch_store.snapshot_counts()
                    observed_flows = sketch_counts["observed"]
                    ready_flows = sketch_counts["prefilter_ready"]
                    flows_observed = len(flow_cache)

                    if flows_observed == 0:
                        # No flow aggregated yet: pure packet intake.
                        update_task_progress(
                            task,
                            stage=TaskStage.PACKET_INTAKE,
                            overall_progress=min(10, int(packet_progress * 0.10)),
                            stage_progress=packet_progress,
                            counters={
                                "packets_ingested": replay_batch.cursor.packets_ingested,
                                "total_packets": replay_batch.cursor.total_packets,
                                "flows_observed": flows_observed,
                            },
                            message="仿真态流式回放中",
                            replay_cursor=replay_cursor,
                            active_window_count=window_manager.snapshot_counts()["active_windows"],
                            queue_depth=scheduler.queued_count + scheduler.inflight_count,
                        )
                    elif ready_flows < max(observed_flows, 1):
                        # Flows exist but most have not yet accumulated enough
                        # packets for SVM prefiltering: building flow sketches.
                        sketch_ratio = min(1.0, observed_flows / max(safe_total_flows, 1))
                        update_task_progress(
                            task,
                            stage=TaskStage.FLOW_SKETCH,
                            overall_progress=min(20, 10 + int(sketch_ratio * 10)),
                            stage_progress=int(sketch_ratio * 100),
                            counters={
                                "packets_ingested": replay_batch.cursor.packets_ingested,
                                "total_packets": replay_batch.cursor.total_packets,
                                "flows_observed": flows_observed,
                                "flows_ready": ready_flows,
                            },
                            message="归并轻量流统计，为粗筛建立工作单位",
                            replay_cursor=replay_cursor,
                            active_window_count=window_manager.snapshot_counts()["active_windows"],
                            queue_depth=scheduler.queued_count + scheduler.inflight_count,
                        )
                    else:
                        # All observed flows are prefilter-ready: aggregating
                        # packet timing and five-tuple context into analysable
                        # flows (flow reconstruction).
                        reconstruction_ratio = min(
                            1.0,
                            ready_flows / max(safe_total_flows, 1),
                        )
                        update_task_progress(
                            task,
                            stage=TaskStage.FLOW_RECONSTRUCTION,
                            overall_progress=min(30, 20 + int(reconstruction_ratio * 10)),
                            stage_progress=int(reconstruction_ratio * 100),
                            counters={
                                "packets_ingested": replay_batch.cursor.packets_ingested,
                                "total_packets": replay_batch.cursor.total_packets,
                                "flows_reconstructed": ready_flows,
                                "flows_observed": flows_observed,
                            },
                            message="聚合报文时序与五元组上下文，形成可分析流",
                            replay_cursor=replay_cursor,
                            active_window_count=window_manager.snapshot_counts()["active_windows"],
                            queue_depth=scheduler.queued_count + scheduler.inflight_count,
                        )

            for flow_key in list(suspicious_flows):
                trailing_window = window_manager.close_flow(flow_key)
                if trailing_window is not None:
                    enqueue_window(scheduler, trailing_window)

            total_flows = len(flow_cache)
            logger.info(
                f"[Task {task_id}] Streaming filtering complete: {normal_count} normal, "
                f"{scheduler.queued_count + scheduler.inflight_count} windows queued"
            )
        else:
            flows, pcap_stats = flow_processor.process_pcap(task.pcap_path)
            total_packets = pcap_stats.get("total_packets", 0)
            total_flows = len(flows)

            if total_flows == 0:
                update_task_progress(
                    task,
                    stage=TaskStage.ARCHIVE_REPORT,
                    overall_progress=90,
                    stage_progress=100,
                    counters={
                        "packets_ingested": total_packets,
                        "flows_sketch_built": 0,
                        "windows_completed": 0,
                    },
                    message="无有效流，正在归档空结果",
                    replay_cursor={"packets_ingested": total_packets, "total_packets": total_packets},
                )
                task.result = {
                    "meta": {
                        "task_id": task_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "agent_version": AGENT_VERSION,
                        "processing_time_ms": int((time.time() - task.created_at) * 1000)
                    },
                    "statistics": {
                        "total_packets": total_packets,
                        "total_flows": 0,
                        "normal_flows_dropped": 0,
                        "anomaly_flows_detected": 0,
                        "svm_filter_rate": "0.00%",
                        "bandwidth_reduction": "0.00%"
                    },
                    "threats": [],
                    "metrics": {
                        "original_pcap_size_bytes": task.pcap_size,
                        "json_output_size_bytes": 0,
                        "bandwidth_saved_percent": 0.0
                    }
                }
                await attach_central_reporting(task)
                task.status = "completed"
                task.stage = TaskStage.COMPLETED
                task.progress = 100
                task.overall_progress = 100
                task.stage_progress = 100
                task.message = "No valid flows detected"
                task.last_progress_at = utc_now_iso()
                task.updated_at = time.time()
                return

            # Batch path (no streaming replay) still walks the flow_sketch →
            # flow_reconstruction contract stages so the console pipeline does
            # not skip nodes. Both are instantaneous here because process_pcap
            # returns fully-aggregated flows, but surfacing them keeps the
            # stage chain aligned with api_specs and the streaming path.
            update_task_progress(
                task,
                stage=TaskStage.FLOW_SKETCH,
                overall_progress=15,
                stage_progress=100,
                counters={
                    "packets_ingested": total_packets,
                    "total_packets": total_packets,
                    "flows_observed": total_flows,
                    "flows_ready": total_flows,
                },
                message="归并轻量流统计，为粗筛建立工作单位",
                replay_cursor={"packets_ingested": total_packets, "total_packets": total_packets},
            )
            update_task_progress(
                task,
                stage=TaskStage.FLOW_RECONSTRUCTION,
                overall_progress=25,
                stage_progress=100,
                counters={
                    "packets_ingested": total_packets,
                    "total_packets": total_packets,
                    "flows_reconstructed": total_flows,
                    "flows_observed": total_flows,
                },
                message="聚合报文时序与五元组上下文，形成可分析流",
                replay_cursor={"packets_ingested": total_packets, "total_packets": total_packets},
            )

            for i, flow in enumerate(flows):
                update_task_progress(
                    task,
                    stage=TaskStage.SVM_PREFILTER,
                    overall_progress=min(50, 30 + int((i / max(total_flows, 1)) * 20)),
                    stage_progress=int((i / max(total_flows, 1)) * 100),
                    counters={
                        "processed": i,
                        "total": total_flows,
                        "flows_marked_normal": normal_count,
                        "flows_marked_suspicious": scheduler.queued_count + scheduler.inflight_count,
                    },
                    message="SVM 粗筛中",
                    replay_cursor={"packets_ingested": total_packets, "total_packets": total_packets},
                    active_window_count=window_manager.snapshot_counts()["active_windows"],
                    queue_depth=scheduler.queued_count + scheduler.inflight_count,
                )
                # 用单包对齐特征（与训练分布一致）。流级统计聚合会引入
                # train/serve skew，导致 Miuref/Tinba 检出率从 ~100% 跌到 <15%。
                features = flow_processor.extract_unified_features(flow)
                svm_result = await call_svm_service(features)

                if svm_result.get("prediction", 0) == 1:
                    confidence = float(svm_result.get("confidence", 0.5))
                    flow_key = flow_key_from_dict(flow.five_tuple.to_dict())
                    packets = getattr(flow, "packets", None)
                    if packets:
                        for packet in packets:
                            for window in window_manager.ingest(
                                flow_key=flow_key,
                                packet=PacketEnvelope(
                                    timestamp=packet.timestamp,
                                    tcp_flags=packet_flags_to_names(packet.tcp_flags),
                                    payload_preview=payload_preview_from_bytes(packet.payload),
                                    size=packet.size,
                                ),
                                svm_confidence=confidence,
                            ):
                                enqueue_window(scheduler, window)
                        for window in window_manager.flush_idle(now=flow.end_time or flow.start_time):
                            enqueue_window(scheduler, window)
                        trailing = window_manager.close_flow(flow_key)
                        if trailing is not None:
                            enqueue_window(scheduler, trailing)
                    else:
                        flow_text = flow_processor.flow_to_text(flow)
                        enqueue_window(
                            scheduler,
                            SuspiciousWindow(
                                window_id=str(uuid.uuid4()),
                                flow_key=flow_key,
                                started_at=float(getattr(flow, "start_time", 0.0) or 0.0),
                                last_seen_at=float(getattr(flow, "end_time", 0.0) or getattr(flow, "start_time", 0.0) or 0.0),
                                packet_count=int(getattr(flow, "packet_count", 0) or 0),
                                byte_count=int(getattr(flow, "total_bytes", 0) or 0),
                                payload_preview=[flow_text] if flow_text else [],
                                close_reason="flow_closed",
                                svm_confidence=confidence,
                            ),
                        )
                else:
                    normal_count += 1

            update_task_progress(
                task,
                stage=TaskStage.WINDOWED_REASSEMBLY,
                overall_progress=65,
                stage_progress=100,
                counters={
                    "processed": total_flows,
                    "total": total_flows,
                    "flows_marked_normal": normal_count,
                    "flows_marked_suspicious": scheduler.queued_count + scheduler.inflight_count,
                    "windows_queued": scheduler.queued_count,
                },
                message="粗筛完成，正在准备窗口分析单元",
                replay_cursor={"packets_ingested": total_packets, "total_packets": total_packets},
                active_window_count=window_manager.snapshot_counts()["active_windows"],
                queue_depth=scheduler.queued_count + scheduler.inflight_count,
            )

            logger.info(
                f"[Task {task_id}] Batch fallback filtering complete: {normal_count} normal, "
                f"{scheduler.queued_count + scheduler.inflight_count} windows queued"
            )

        logger.info(f"[Task {task_id}] Stage 5: LLM inference")
        threats = []
        analyzed_window_count = 0
        llm_normal_count = 0
        total_windows = max(
            scheduler.queued_count + scheduler.inflight_count + scheduler.pending_promotion_count,
            1,
        )

        while scheduler.queued_count or scheduler.inflight_count:
            progress_snapshot = build_deep_analysis_snapshot(
                completed_count=len(threats),
                total_windows=total_windows,
                scheduler=scheduler,
                replay_cursor=task.replay_cursor,
                active_window_count=window_manager.snapshot_counts()["active_windows"],
            )
            update_task_progress(
                task,
                stage=TaskStage.DEEP_ANALYSIS,
                **progress_snapshot,
            )
            for scheduled in scheduler.start_available():
                flow_text = "\n".join(segment for segment in scheduled.payload_preview if segment)

                prompt, token_count, was_truncated = tokenizer.tokenize_flow(
                    flow_text=flow_text,
                    five_tuple=five_tuple_to_dict(scheduled.flow_key),
                )

                try:
                    content = await model_client.classify(
                        system_prompt="You are a network traffic classifier. Return JSON only.",
                        user_prompt=prompt,
                        adapter_name=CLASSIFICATION_ADAPTER_NAME,
                        max_tokens=CLASSIFICATION_MAX_TOKENS,
                    )
                except ModelServiceError as exc:
                    raise HTTPException(
                        status_code=503,
                        detail={
                            "error_code": "MODEL_SERVICE_UNAVAILABLE",
                            "message": exc.message,
                        },
                    ) from exc

                classification = tokenizer.parse_llm_response(content)
                classification = apply_guardrails(
                    flow={
                        "five_tuple": five_tuple_to_dict(scheduled.flow_key),
                        "flow_metadata": {"packet_count": scheduled.packet_count},
                        "flow_text": flow_text,
                    },
                    classification=classification,
                    svm_confidence=scheduled.svm_confidence,
                    policy=GUARDRAIL_POLICY,
                )
                analyzed_window_count += 1

                threat = {
                    "id": f"threat-{len(threats) + 1:03d}",
                    "five_tuple": five_tuple_to_dict(scheduled.flow_key),
                    "classification": {
                        "primary_label": classification.get("final_label", "Unknown"),
                        "secondary_label": classification.get("secondary_label"),
                        "confidence": classification.get("llm_confidence", scheduled.svm_confidence),
                        "model": CLASSIFICATION_ADAPTER_NAME or CLASSIFICATION_MODEL_NAME,
                        "llm_raw_label": classification.get("llm_raw_label", "Unknown"),
                        "llm_confidence": classification.get("llm_confidence"),
                        "final_label": classification.get("final_label", "Unknown"),
                        "final_reason": classification.get("final_reason", ""),
                        "parse_status": classification.get("parse_status", "ok"),
                        "guardrail_candidate": classification.get("guardrail_candidate", False),
                        "guardrail_adjusted": classification.get("guardrail_adjusted", False),
                        "evidence_signals": classification.get("evidence_signals", []),
                    },
                    "flow_metadata": {
                        "start_time": datetime.fromtimestamp(scheduled.started_at, timezone.utc).isoformat()
                        if scheduled.started_at
                        else None,
                        "end_time": datetime.fromtimestamp(scheduled.last_seen_at, timezone.utc).isoformat()
                        if scheduled.last_seen_at
                        else None,
                        "packet_count": scheduled.packet_count,
                        "byte_count": scheduled.byte_count,
                        "avg_packet_size": scheduled.byte_count / scheduled.packet_count
                        if scheduled.packet_count > 0
                        else 0.0,
                    },
                    "token_info": {
                        "token_count": token_count,
                        "truncated": was_truncated,
                    },
                }
                if classification.get("final_label") == "Normal":
                    llm_normal_count += 1
                else:
                    threats.append(threat)
                scheduler.mark_done(scheduled.window_id)
                progress_snapshot = build_deep_analysis_snapshot(
                    completed_count=analyzed_window_count,
                    total_windows=total_windows,
                    scheduler=scheduler,
                    replay_cursor=task.replay_cursor,
                    active_window_count=window_manager.snapshot_counts()["active_windows"],
                )
                update_task_progress(
                    task,
                    stage=TaskStage.DEEP_ANALYSIS,
                    **progress_snapshot,
                )

        # ============================================================
        # 生成最终结果
        # ============================================================

        # Aggregate threats into incidents
        incidents = aggregate_incidents(threats)

        update_task_progress(
            task,
            stage=TaskStage.ARCHIVE_REPORT,
            overall_progress=90,
            stage_progress=100,
            counters={
                "windows_completed": analyzed_window_count,
                "llm_normal_windows": llm_normal_count,
                "threats_generated": len(threats),
                "incidents_generated": len(incidents),
            },
            message="正在归档结果并上报中心",
        )

        # 计算统计信息
        svm_filter_rate = (normal_count / total_flows * 100) if total_flows > 0 else 0.0

        # 构建 JSON 结果
        result = {
            "meta": {
                "task_id": task_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "agent_version": AGENT_VERSION,
                "processing_time_ms": int((time.time() - task.created_at) * 1000)
            },
            "statistics": {
                "total_packets": total_packets,
                "total_flows": total_flows,
                "normal_flows_dropped": normal_count,
                "anomaly_flows_detected": len(threats),
                "llm_windows_analyzed": analyzed_window_count,
                "llm_normal_windows": llm_normal_count,
                "svm_filter_rate": f"{svm_filter_rate:.2f}%",
                "bandwidth_reduction": "0.0%"
            },
            "threats": threats,
            "incidents": incidents,
            "metrics": {
                "original_pcap_size_bytes": task.pcap_size,
                "json_output_size_bytes": 0,
                "bandwidth_saved_percent": 0.0
            }
        }

        # 构建完 JSON 结果后，重新序列化并依据真实物理字节差计算压降率
        refresh_result_metrics(result, task.pcap_size)

        task.result = result
        await attach_central_reporting(task)
        task.status = "completed"
        task.stage = TaskStage.COMPLETED
        task.progress = 100
        task.overall_progress = 100
        task.stage_progress = 100
        task.message = "检测完成"
        task.last_progress_at = utc_now_iso()
        task.updated_at = time.time()

        logger.info(f"[Task {task_id}] Detection complete: {len(threats)} threats found")

    except HTTPException as exc:
        # 后台任务不能继续向 ASGI 层抛出 HTTPException，否则会导致
        # "response already started" 并让 console 永远轮询不到终态。
        task.status = "failed"
        task.stage = TaskStage.FAILED
        task.progress = 0
        task.overall_progress = 0
        task.stage_progress = 0
        task.stage_counters = {}
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        task.error = str(detail.get("message") or exc.detail or "Service unavailable")
        task.message = "检测失败"
        task.last_progress_at = utc_now_iso()
        task.updated_at = time.time()

    except Exception as e:
        logger.exception(f"[Task {task_id}] Detection failed: {e}")
        task.status = "failed"
        task.stage = TaskStage.FAILED
        task.progress = 0
        task.overall_progress = 0
        task.stage_progress = 0
        task.stage_counters = {}
        task.error = str(e)
        task.message = "检测失败"
        task.last_progress_at = utc_now_iso()
        task.updated_at = time.time()


# ============================================================
# API 端点
# ============================================================

@app.get("/health")
async def health_check():
    """
    健康检查端点
    """
    uptime = int(time.time() - START_TIME)

    return {
        "status": "healthy",
        "service": "edge-agent",
        "version": AGENT_VERSION,
        "uptime_seconds": uptime
    }


@app.post("/api/detect")
async def start_detection(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """
    上传 Pcap 文件并启动检测流程
    """
    # 验证文件类型
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "INVALID_PCAP_FILE",
                "message": "No filename provided"
            }
        )

    filename = file.filename.lower()
    if not (filename.endswith(".pcap") or filename.endswith(".pcapng")):
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "INVALID_PCAP_FILE",
                "message": "File must be .pcap or .pcapng format",
                "details": {"filename": file.filename}
            }
        )

    # 生成任务 ID
    task_id = str(uuid.uuid4())

    # 确保上传目录存在
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    # 保存文件
    pcap_path = os.path.join(UPLOAD_DIR, f"{task_id}.pcap")
    pcap_size = 0

    try:
        async with aiofiles.open(pcap_path, "wb") as f:
            content = await file.read()
            await f.write(content)
            pcap_size = len(content)
    except Exception as e:
        logger.error(f"Failed to save pcap file: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "INTERNAL_ERROR",
                "message": f"Failed to save uploaded file: {e}"
            }
        )

    # 创建任务
    task = Task(
        task_id=task_id,
        status="pending",
        stage=TaskStage.PENDING,
        progress=0,
        overall_progress=0,
        stage_progress=0,
        stage_counters={},
        message="Detection task started",
        last_progress_at=None,
        created_at=time.time(),
        updated_at=time.time(),
        pcap_path=pcap_path,
        pcap_size=pcap_size
    )
    tasks[task_id] = task

    # 在后台启动检测流程
    background_tasks.add_task(run_detection_pipeline, task_id)

    logger.info(f"Task created: {task_id}, file: {file.filename}, size: {pcap_size} bytes")

    return {
        "status": "success",
        "task_id": task_id,
        "message": "Detection task started"
    }


@app.get("/api/v1/events/{event_id}/context")
async def get_event_context(event_id: str, level: str, evidence_id: str) -> dict[str, Any]:
    return _build_context_response(event_id=event_id, evidence_id=evidence_id, level=level)


@app.get("/api/v1/context/{evidence_id}")
async def get_context_by_evidence_id(evidence_id: str, event_id: str, level: str = "summary_plus") -> dict[str, Any]:
    return _build_context_response(event_id=event_id, evidence_id=evidence_id, level=level)


def _build_context_response(*, event_id: str, evidence_id: str, level: str) -> dict[str, Any]:
    try:
        payload = evidence_cache.get(event_id, evidence_id, level=level)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "INVALID_CONTEXT_LEVEL",
                "message": str(exc),
            },
        ) from exc
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "EVIDENCE_NOT_FOUND",
                "message": f"No cached evidence for event_id={event_id}, evidence_id={evidence_id}.",
            },
        ) from exc

    return {
        "event_id": event_id,
        "evidence_id": evidence_id,
        "level": level,
        "payload": payload,
    }


@app.post("/api/v1/actions")
async def execute_action(request: dict[str, Any]) -> dict[str, Any]:
    try:
        return observation_policy.apply_action(request)
    except ValueError as exc:
        action_type = str(request.get("action_type") or "").strip()
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "UNSUPPORTED_ACTION",
                "message": f"Unsupported action `{action_type}`.",
            },
        ) from exc


@app.get("/api/status/{task_id}")
async def get_task_status(task_id: str):
    """
    查询检测任务状态
    """
    task = tasks.get(task_id)

    if not task:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "TASK_NOT_FOUND",
                "message": f"Task {task_id} not found"
            }
        )

    snapshot = build_runtime_snapshot(task)
    return {
        "task_id": snapshot.task_id,
        "status": snapshot.status,
        "stage": snapshot.stage,
        "progress": snapshot.overall_progress,
        "overall_progress": snapshot.overall_progress,
        "stage_progress": snapshot.stage_progress,
        "stage_counters": snapshot.stage_counters,
        "message": task.message,
        "last_progress_at": snapshot.last_progress_at,
        "updated_at": snapshot.updated_at,
        "recoverable": snapshot.recoverable,
        "replay_cursor": snapshot.replay_cursor,
        "active_window_count": snapshot.active_window_count,
        "queue_depth": snapshot.queue_depth,
        "recent_stage_events": snapshot.recent_stage_events,
        "per_edge_progress": snapshot.per_edge_progress,
    }


@app.get("/api/tasks/active")
async def get_active_tasks():
    active_statuses = {"pending", "active", "stalled"}
    items = []
    for task in tasks.values():
        snapshot = build_runtime_snapshot(task)
        if snapshot.status not in active_statuses:
            continue
        items.append(
            {
                "task_id": snapshot.task_id,
                "status": snapshot.status,
                "stage": snapshot.stage,
                "overall_progress": snapshot.overall_progress,
                "stage_progress": snapshot.stage_progress,
                "last_progress_at": snapshot.last_progress_at,
                "updated_at": snapshot.updated_at,
                "recoverable": snapshot.recoverable,
                "per_edge_progress": snapshot.per_edge_progress,
            }
        )
    items.sort(key=lambda item: item["updated_at"] or "", reverse=True)
    return items


@app.get("/api/result/{task_id}")
async def get_task_result(task_id: str):
    """
    获取检测结果
    """
    task = tasks.get(task_id)

    if not task:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "TASK_NOT_FOUND",
                "message": f"Task {task_id} not found"
            }
        )

    task_status = serialize_status(task.status)

    if task_status == TaskStage.PENDING.value:
        return {
            "task_id": task.task_id,
            "status": "pending",
            "message": "Task is waiting to be processed"
        }

    if task_status == TaskStage.FAILED.value:
        return {
            "task_id": task.task_id,
            "status": "failed",
            "error": task.error
        }

    if task_status != TaskStage.COMPLETED.value:
        return {
            "task_id": task.task_id,
            "status": task_status,
            "progress": task.overall_progress,
            "message": task.message
        }

    # 返回完整结果
    return task.result


@app.delete("/api/task/{task_id}")
async def delete_task(task_id: str):
    """
    删除任务（可选功能）
    """
    task = tasks.get(task_id)

    if not task:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "TASK_NOT_FOUND",
                "message": f"Task {task_id} not found"
            }
        )

    # 删除上传的文件
    if task.pcap_path and os.path.exists(task.pcap_path):
        try:
            os.remove(task.pcap_path)
        except Exception as e:
            logger.warning(f"Failed to delete pcap file: {e}")

    # 从内存中移除任务
    del tasks[task_id]

    return {
        "status": "success",
        "message": f"Task {task_id} deleted"
    }


# ============================================================
# 异常处理
# ============================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """HTTP 异常处理器"""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status": "error",
            **exc.detail
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """通用异常处理器"""
    logger.exception(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "error_code": "INTERNAL_ERROR",
            "message": "An internal error occurred"
        }
    )


# ============================================================
# 启动事件
# ============================================================

async def startup_event():
    """应用启动事件"""
    logger.info("Edge Agent starting...")
    logger.info(f"Version: {AGENT_VERSION}")
    logger.info(f"SVM Service: {SVM_SERVICE_URL}")
    logger.info(f"Classification Model Base URL: {CLASSIFICATION_MODEL_BASE_URL}")
    logger.info(f"Classification Model Name: {CLASSIFICATION_MODEL_NAME}")
    logger.info(f"Classification Adapter Name: {CLASSIFICATION_ADAPTER_NAME or '<none>'}")
    logger.info(f"Classification Request Timeout: {CLASSIFICATION_REQUEST_TIMEOUT_SECONDS}s")
    logger.info(f"Max Time Window: {MAX_TIME_WINDOW}s")
    logger.info(f"Max Packet Count: {MAX_PACKET_COUNT}")
    logger.info(f"Max Token Length: {MAX_TOKEN_LENGTH}")
    logger.info(f"Upload Directory: {UPLOAD_DIR}")

    # 确保上传目录存在
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    logger.info("Edge Agent started successfully")


async def shutdown_event():
    """应用关闭事件"""
    logger.info("Edge Agent shutting down...")

    # 清理上传的文件
    try:
        for task in tasks.values():
            if task.pcap_path and os.path.exists(task.pcap_path):
                os.remove(task.pcap_path)
    except Exception as e:
        logger.warning(f"Error cleaning up: {e}")

    # 关闭 SVM 客户端连接池
    await _svm_close_client()

    logger.info("Edge Agent shutdown complete")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
