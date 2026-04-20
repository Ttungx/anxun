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
from .classification_guardrails import apply_guardrails
from .evidence_cache import EvidenceCache
from .flow_processor import FlowProcessor, Flow
from .incident_aggregator import aggregate_incidents
from .report_mapper import build_edge_report_payload
from .report_mapper import build_event_package
from .traffic_tokenizer import TrafficTokenizer
from .windowing import PacketEnvelope, SuspiciousWindow, SuspiciousWindowManager
from .deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow


# ============================================================
# 日志配置
# ============================================================

LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>edge-agent</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)


def setup_logger():
    """配置 logger"""
    logger.remove()
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    log_format = os.environ.get("LOG_FORMAT", "console").lower()

    if log_format == "json":
        format_str = '{"timestamp": "{time:YYYY-MM-DDTHH:mm:ss.SSSZ}", "level": "{level}", "service": "edge-agent", "function": "{function}", "line": {line}, "message": "{message}"}'
    else:
        format_str = LOG_FORMAT

    logger.add(
        sink=sys.stdout,
        format=format_str,
        level=log_level,
        colorize=(log_format != "json"),
        enqueue=True,
    )

    log_file = os.environ.get("LOG_FILE")
    if log_file:
        logger.add(
            sink=log_file,
            format='{"timestamp": "{time:YYYY-MM-DDTHH:mm:ss.SSSZ}", "level": "{level}", "service": "edge-agent", "function": "{function}", "line": {line}, "message": "{message}"}',
            level=log_level,
            rotation="10 MB",
            retention="7 days",
            compression="gz",
            enqueue=True,
        )

    return logger.bind(service="edge-agent")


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
CLASSIFICATION_ADAPTER_NAME = os.environ.get("CLASSIFICATION_ADAPTER_NAME", "").strip()
MAX_TIME_WINDOW = int(os.environ.get("MAX_TIME_WINDOW", "60"))
MAX_PACKET_COUNT = int(os.environ.get("MAX_PACKET_COUNT", "10"))
MAX_TOKEN_LENGTH = int(os.environ.get("MAX_TOKEN_LENGTH", "690"))
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "/app/uploads")
CENTRAL_AGENT_URL = os.environ.get("CENTRAL_AGENT_URL", "").strip()
CENTRAL_AGENT_TIMEOUT_SECONDS = float(os.environ.get("CENTRAL_AGENT_TIMEOUT_SECONDS", "5"))
EDGE_ID = os.environ.get("EDGE_ID", "edge1").strip() or "edge1"
EVIDENCE_CACHE_TTL_SECONDS = int(os.environ.get("EVIDENCE_CACHE_TTL_SECONDS", "900"))

# 版本信息
AGENT_VERSION = "1.0.0"


# ============================================================
# 数据模型
# ============================================================

class TaskStage(str, Enum):
    """任务阶段枚举"""
    PENDING = "pending"
    PACKET_INTAKE = "packet_intake"
    FLOW_SKETCH = "flow_sketch"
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


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def serialize_stage(stage: TaskStage | str) -> str:
    return stage.value if isinstance(stage, TaskStage) else str(stage)


def serialize_status(status: TaskStage | str) -> str:
    return status.value if isinstance(status, TaskStage) else str(status)


def update_task_progress(
    task: Task,
    *,
    stage: TaskStage,
    overall_progress: int,
    stage_progress: int,
    counters: Dict[str, int],
    message: str,
) -> None:
    task.status = "active"
    task.stage = stage
    task.progress = overall_progress
    task.overall_progress = overall_progress
    task.stage_progress = stage_progress
    task.stage_counters = counters
    task.message = message
    task.last_progress_at = utc_now_iso()
    task.updated_at = time.time()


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

async def call_svm_service(features: dict) -> dict:
    """
    调用 SVM 过滤服务

    Args:
        features: 流量统计特征

    Returns:
        分类结果
    """
    url = f"{SVM_SERVICE_URL}/api/classify"

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(url, json={"features": features})
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException:
        logger.error(f"SVM service timeout: {url}")
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": "SVM_SERVICE_UNAVAILABLE",
                "message": "SVM service timeout"
            }
        )
    except httpx.HTTPStatusError as e:
        logger.error(f"SVM service error: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": "SVM_SERVICE_UNAVAILABLE",
                "message": f"SVM service returned error: {e.response.status_code}"
            }
        )
    except Exception as e:
        logger.error(f"SVM service call failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": "SVM_SERVICE_UNAVAILABLE",
                "message": str(e)
            }
        )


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

        update_task_progress(
            task,
            stage=TaskStage.PACKET_INTAKE,
            overall_progress=5,
            stage_progress=0,
            counters={},
            message="正在接入样本并准备流式回放",
        )
        logger.info(f"[Task {task_id}] Stage 1: Packet intake")

        flows, pcap_stats = flow_processor.process_pcap(task.pcap_path)
        total_flows = len(flows)

        update_task_progress(
            task,
            stage=TaskStage.FLOW_SKETCH,
            overall_progress=15,
            stage_progress=100 if total_flows == 0 else 0,
            counters={
                "packets_ingested": pcap_stats.get("total_packets", 0),
                "flows_sketch_built": total_flows,
            },
            message="正在构建流草图",
        )

        if total_flows == 0:
            update_task_progress(
                task,
                stage=TaskStage.ARCHIVE_REPORT,
                overall_progress=90,
                stage_progress=100,
                counters={
                    "packets_ingested": pcap_stats.get("total_packets", 0),
                    "flows_sketch_built": 0,
                    "windows_completed": 0,
                },
                message="无有效流，正在归档空结果",
            )
            task.result = {
                "meta": {
                    "task_id": task_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "agent_version": AGENT_VERSION,
                    "processing_time_ms": int((time.time() - task.created_at) * 1000)
                },
                "statistics": {
                    "total_packets": pcap_stats.get("total_packets", 0),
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

        logger.info(f"[Task {task_id}] Stage 2-3: SVM filtering")

        queued_windows: List[SuspiciousWindow] = []
        normal_count = 0
        window_manager = SuspiciousWindowManager(
            packet_limit=32,
            time_limit_seconds=2,
            idle_timeout_seconds=1,
        )

        for i, flow in enumerate(flows):
            update_task_progress(
                task,
                stage=TaskStage.SVM_PREFILTER,
                overall_progress=min(55, 20 + int((i / max(total_flows, 1)) * 35)),
                stage_progress=int((i / max(total_flows, 1)) * 100),
                counters={
                    "processed": i,
                    "total": total_flows,
                    "flows_marked_normal": normal_count,
                    "flows_marked_suspicious": len(queued_windows),
                },
                message="SVM 粗筛中",
            )
            # 提取统计特征
            features = flow_processor.extract_statistical_features(flow)

            # 调用 SVM 服务
            svm_result = await call_svm_service(features)

            # 判断是否异常
            if svm_result.get("prediction", 0) == 1:  # 1 = 异常
                confidence = float(svm_result.get("confidence", 0.5))
                flow_key = flow_key_from_dict(flow.five_tuple.to_dict())
                packets = getattr(flow, "packets", None)
                if packets:
                    for packet in packets:
                        queued_windows.extend(
                            window_manager.ingest(
                                flow_key=flow_key,
                                packet=PacketEnvelope(
                                    timestamp=packet.timestamp,
                                    tcp_flags=packet_flags_to_names(packet.tcp_flags),
                                    payload_preview=payload_preview_from_bytes(packet.payload),
                                    size=packet.size,
                                ),
                                svm_confidence=confidence,
                            )
                        )
                    queued_windows.extend(window_manager.flush_idle(now=flow.end_time or flow.start_time))
                    trailing = window_manager.close_flow(flow_key)
                    if trailing is not None:
                        queued_windows.append(trailing)
                else:
                    flow_text = flow_processor.flow_to_text(flow)
                    queued_windows.append(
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
                        )
                    )
            else:
                normal_count += 1

        update_task_progress(
            task,
            stage=TaskStage.WINDOWED_REASSEMBLY,
            overall_progress=60,
            stage_progress=100,
            counters={
                "processed": total_flows,
                "total": total_flows,
                "flows_marked_normal": normal_count,
                "flows_marked_suspicious": len(queued_windows),
                "windows_queued": len(queued_windows),
            },
            message="粗筛完成，正在准备窗口分析单元",
        )

        logger.info(f"[Task {task_id}] SVM filtering complete: {normal_count} normal, {len(queued_windows)} windows queued")

        logger.info(f"[Task {task_id}] Stage 4-5: LLM inference")

        threats = []
        scheduler = DeepAnalysisScheduler(max_inflight=2, merge_gap_seconds=0.5, promotion_confidence=0.85)
        for window in queued_windows:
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

        total_windows = max(
            scheduler.queued_count + scheduler.inflight_count + scheduler.pending_promotion_count,
            1,
        )

        while scheduler.queued_count or scheduler.inflight_count:
            update_task_progress(
                task,
                stage=TaskStage.DEEP_ANALYSIS,
                overall_progress=65 + int((len(threats) / total_windows) * 25),
                stage_progress=int((len(threats) / total_windows) * 100),
                counters={
                    "completed": len(threats),
                    "queued": scheduler.queued_count,
                    "inflight": scheduler.inflight_count,
                    "total_windows": total_windows,
                    "pending_promotion": scheduler.pending_promotion_count,
                },
                message="深度分析处理中",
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
                        max_tokens=96,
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
                    },
                    classification=classification,
                    svm_confidence=scheduled.svm_confidence,
                )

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
                threats.append(threat)
                scheduler.mark_done(scheduled.window_id)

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
                "windows_completed": len(threats),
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
                "total_packets": pcap_stats.get("total_packets", 0),
                "total_flows": total_flows,
                "normal_flows_dropped": normal_count,
                "anomaly_flows_detected": len(threats),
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
    action_type = str(request.get("action_type") or "").strip()

    if action_type == "increase_observation":
        return {
            "status": "accepted",
            "action_type": action_type,
            "case_id": request.get("case_id"),
            "event_id": request.get("event_id"),
            "tracking_ttl_seconds": evidence_cache.default_ttl_seconds,
        }
    if action_type == "track_entity":
        return {
            "status": "accepted",
            "action_type": action_type,
            "case_id": request.get("case_id"),
            "event_id": request.get("event_id"),
            "tracked_entity": request.get("entity"),
        }
    raise HTTPException(
        status_code=400,
        detail={
            "error_code": "UNSUPPORTED_ACTION",
            "message": f"Unsupported action `{action_type}`.",
        },
    )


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

    return {
        "task_id": task.task_id,
        "status": serialize_status(task.status),
        "stage": serialize_stage(task.stage),
        "progress": task.overall_progress,
        "overall_progress": task.overall_progress,
        "stage_progress": task.stage_progress,
        "stage_counters": task.stage_counters,
        "message": task.message,
        "last_progress_at": task.last_progress_at,
    }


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

    logger.info("Edge Agent shutdown complete")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
