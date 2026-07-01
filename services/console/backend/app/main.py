"""
Console FastAPI backend.
负责 edge-agent 检测入口、静态资源托管，以及 central-agent 控制面代理。
"""

import asyncio
import logging
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List

import aiofiles
import httpx
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.central_client import CentralAgentClient
from app.edge_routing import get_routable_edge_ids, resolve_edge_targets


def create_logger() -> logging.Logger:
    logger = logging.getLogger("console")
    if logger.handlers:
        return logger

    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def generate_task_id() -> str:
    """Generate task ID in YYYYMMDD-HHMMSS-{uuid8} format."""
    now = datetime.now(timezone.utc)
    date_part = now.strftime("%Y%m%d-%H%M%S")
    unique_part = uuid.uuid4().hex[:8]
    return f"{date_part}-{unique_part}"


def resolve_demo_samples_dir(current_file: Path) -> Path:
    configured_dir = os.getenv("DEMO_SAMPLES_DIR")
    if configured_dir:
        return Path(configured_dir)

    if current_file == Path("/app/app/main.py"):
        return Path("/app/demo-samples")

    for parent in current_file.resolve().parents:
        candidate = parent / "data/test_traffic/demo_show"
        if candidate.exists():
            return candidate

    return Path("/app/demo-samples")


logger = create_logger()

EDGE_AGENT_URL = os.getenv("EDGE_AGENT_URL", "http://edge-agent:8002")
CENTRAL_AGENT_URL = os.getenv("CENTRAL_AGENT_URL", "http://central-agent:8003")
EDGE_URL_MAP_STR = os.getenv("EDGE_URL_MAP", "")


def _build_edge_url_map() -> Dict[str, str]:
    """Build edge_id -> URL mapping from environment or defaults."""
    url_map: Dict[str, str] = {
        "edge1": os.getenv("EDGE_AGENT_URL", "http://edge-agent:8002"),
    }
    if EDGE_URL_MAP_STR:
        for entry in EDGE_URL_MAP_STR.split(","):
            entry = entry.strip()
            if "=" not in entry:
                continue
            edge_id, url = entry.split("=", 1)
            url_map[edge_id.strip()] = url.strip()
    return url_map


EDGE_URL_MAP = _build_edge_url_map()
DISCOVERABLE_MULTI_EDGE_URLS: Dict[str, str] = {
    "edge2": "http://edge-agent-edge2:8002",
    "edge3": "http://edge-agent-edge3:8002",
}
EDGE_AGENT_POLL_SOFT_LIMIT = int(os.getenv("EDGE_AGENT_POLL_SOFT_LIMIT", "120"))
EDGE_AGENT_POLL_HARD_LIMIT = int(
    os.getenv(
        "EDGE_AGENT_POLL_HARD_LIMIT",
        os.getenv("EDGE_AGENT_POLL_MAX_ATTEMPTS", "600"),
    )
)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/app/uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DEMO_SAMPLES_DIR = resolve_demo_samples_dir(Path(__file__))
SUPPORTED_PCAP_EXTENSIONS = (".pcap", ".pcapng")
STATIC_DIR = Path("/app/static")

tasks: Dict[str, Dict[str, Any]] = {}
central_agent_client = CentralAgentClient(CENTRAL_AGENT_URL, logger)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Console backend starting up...")
    logger.info("Edge Agent URL: %s", EDGE_AGENT_URL)
    logger.info("Central Agent URL: %s", CENTRAL_AGENT_URL)
    logger.info("Upload Directory: %s", UPLOAD_DIR)
    yield


app = FastAPI(
    title="Console",
    description="项目控制台后端服务",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TaskStatus(BaseModel):
    task_id: str
    status: str
    stage: str
    progress: int
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = Field(default_factory=dict)
    message: str = ""
    last_progress_at: str | None = None
    per_edge_progress: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class ActiveTaskSummary(BaseModel):
    task_id: str
    status: str
    stage: str
    overall_progress: int
    stage_progress: int = 0
    filename: str = ""
    last_progress_at: str | None = None
    updated_at: str | None = None
    recoverable: bool = True
    edge_id: str | None = None
    target_edge_ids: List[str] = Field(default_factory=list)
    per_edge_progress: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class DetectionResponse(BaseModel):
    status: str
    task_id: str
    message: str


class DemoDetectRequest(BaseModel):
    sample_id: str
    edge_id: str = "edge1"
    broadcast_enabled: bool = False
    broadcast_edge_ids: List[str] = Field(default_factory=list)


class NetworkAnalyzeBody(BaseModel):
    edge_ids: list[str] = Field(default_factory=list)


class ChatProxyRequest(BaseModel):
    message: str
    scope: str = "network"
    edge_id: str | None = None


class HumanReviewQueueBody(BaseModel):
    reason: str = Field(..., min_length=1, max_length=4000)


class HumanReviewSubmissionBody(BaseModel):
    final_label: str = Field(..., min_length=1, max_length=256)
    reason: str = Field(..., min_length=1, max_length=4000)
    notes: str | None = Field(default=None, max_length=4000)


def build_display_name(filename: str) -> str:
    stem = Path(filename).stem
    return stem.replace("_", " ").replace("-", " ").strip().title()


async def _is_edge_healthy(
    edge_url: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> bool:
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=2.0)
    try:
        response = await http_client.get(f"{edge_url.rstrip('/')}/health")
        return response.status_code < 400
    except httpx.HTTPError:
        return False
    finally:
        if owns_client:
            await http_client.aclose()


async def resolve_runtime_edge_url_map() -> Dict[str, str]:
    runtime_map = dict(EDGE_URL_MAP)
    async with httpx.AsyncClient(timeout=2.0) as client:
        for edge_id, edge_url in DISCOVERABLE_MULTI_EDGE_URLS.items():
            if edge_id in runtime_map:
                continue
            if await _is_edge_healthy(edge_url, client=client):
                runtime_map[edge_id] = edge_url
    return runtime_map


def _build_edge_inventory_row(
    edge_id: str,
    archived_edge: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    if archived_edge:
        return {
            **archived_edge,
            "edge_id": edge_id,
        }

    return {
        "edge_id": edge_id,
        "display_name": build_display_name(edge_id),
        "status": "online",
        "location": "Live Edge",
        "last_reported_at": None,
        "threat_count": 0,
        "risk_level": "unknown",
    }


def get_demo_sample_files() -> List[Path]:
    if not DEMO_SAMPLES_DIR.exists() or not DEMO_SAMPLES_DIR.is_dir():
        return []

    return sorted(
        [
            path
            for path in DEMO_SAMPLES_DIR.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_PCAP_EXTENSIONS
        ],
        key=lambda path: path.name.lower(),
    )


def initialize_task(task_id: str, filename: str, original_size: int) -> None:
    now = utc_now_iso()
    tasks[task_id] = {
        "task_id": task_id,
        "status": "pending",
        "stage": "pending",
        "progress": 0,
        "overall_progress": 0,
        "stage_progress": 0,
        "stage_counters": {},
        "message": "任务已创建，等待处理",
        "last_progress_at": None,
        "updated_at": now,
        "recoverable": True,
        "filename": filename,
        "original_size": original_size,
        "created_at": now,
        "per_edge_progress": {},
    }


def summarize_task(task: dict[str, Any]) -> dict[str, Any]:
    active_statuses = {"pending", "active", "stalled"}
    return {
        "task_id": task["task_id"],
        "status": task.get("status", "unknown"),
        "stage": task.get("stage", "unknown"),
        "overall_progress": task.get("overall_progress", task.get("progress", 0)),
        "stage_progress": task.get("stage_progress", 0),
        "filename": task.get("filename", ""),
        "last_progress_at": task.get("last_progress_at"),
        "updated_at": task.get("updated_at"),
        "recoverable": task.get("recoverable", task.get("status") in active_statuses),
        "edge_id": task.get("edge_id"),
        "target_edge_ids": task.get("target_edge_ids", []),
    }


def mark_task_updated(task: dict[str, Any]) -> None:
    task["updated_at"] = utc_now_iso()
    task["recoverable"] = task.get("status") in {"pending", "active", "stalled"}


def resolve_demo_sample(sample_id: str) -> Path:
    if Path(sample_id).name != sample_id:
        raise HTTPException(status_code=400, detail="Invalid sample_id")

    sample_path = DEMO_SAMPLES_DIR / sample_id
    if not sample_path.exists() or not sample_path.is_file():
        raise HTTPException(status_code=404, detail="Demo sample not found")

    if sample_path.suffix.lower() not in SUPPORTED_PCAP_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Only .pcap and .pcapng files are accepted",
        )

    return sample_path


async def process_detection(task_id: str, file_path: Path, original_size: int, edge_url: str) -> None:
    try:
        async with aiofiles.open(file_path, "rb") as uploaded_file:
            file_content = await uploaded_file.read()

        edge_result = await _process_single_edge_detection(
            task_id,
            file_content,
            file_path.name,
            tasks.get(task_id, {}).get("edge_id", "edge1"),
            edge_url,
            original_size,
        )

        if edge_result["status"] == "completed":
            tasks[task_id]["result"] = edge_result["result"]
            tasks[task_id]["status"] = "completed"
            tasks[task_id]["stage"] = "completed"
            tasks[task_id]["progress"] = 100
            tasks[task_id]["overall_progress"] = 100
            tasks[task_id]["stage_progress"] = 100
            tasks[task_id]["message"] = "检测完成"
            tasks[task_id]["edge_agent_task_id"] = edge_result.get("edge_agent_task_id")
            mark_task_updated(tasks[task_id])
        elif edge_result["status"] == "stalled":
            tasks[task_id]["status"] = "stalled"
            tasks[task_id]["edge_agent_task_id"] = edge_result.get("edge_agent_task_id")
            tasks[task_id]["message"] = edge_result.get(
                "message",
                tasks[task_id].get("message", "当前阶段耗时偏长，但任务仍在运行"),
            )
            mark_task_updated(tasks[task_id])
        else:
            tasks[task_id]["status"] = "failed"
            tasks[task_id]["stage"] = "failed"
            tasks[task_id]["error"] = edge_result.get("error", "Unknown error")
            if "Polling timeout" in tasks[task_id]["error"]:
                tasks[task_id]["message"] = "检测超时，任务未在预期时间内完成"
            else:
                tasks[task_id]["message"] = f"检测失败: {tasks[task_id]['error']}"
            tasks[task_id]["edge_agent_task_id"] = edge_result.get("edge_agent_task_id")
            mark_task_updated(tasks[task_id])
    except Exception as exc:
        tasks[task_id]["status"] = "failed"
        tasks[task_id]["stage"] = "failed"
        tasks[task_id]["error"] = str(exc)
        tasks[task_id]["message"] = f"检测失败: {exc}"
        mark_task_updated(tasks[task_id])
        logger.exception("[Task %s] Detection failed with exception", task_id)
    finally:
        if file_path.exists():
            file_path.unlink()
            logger.debug("[Task %s] Cleaned up uploaded file", task_id)


async def _process_single_edge_detection(
    task_id: str,
    file_content: bytes,
    file_name: str,
    edge_id: str,
    edge_url: str,
    original_size: int,
) -> Dict[str, Any]:
    try:
        # Surface the full pre-edge stage chain (packet_intake → flow_sketch →
        # flow_reconstruction → svm_prefilter) so the console pipeline stays
        # connected even while waiting for the edge-agent to take over.
        _update_per_edge(task_id, edge_id, {
            "status": "active",
            "stage": "packet_intake",
            "progress": 5,
            "message": "接收样本并推进仿真态流式回放",
        })
        _aggregate_multi_edge_status(task_id)
        await asyncio.sleep(0.3)

        _update_per_edge(task_id, edge_id, {
            "status": "active",
            "stage": "flow_sketch",
            "progress": 15,
            "message": "归并轻量流统计，为粗筛建立工作单位",
        })
        _aggregate_multi_edge_status(task_id)
        await asyncio.sleep(0.3)

        _update_per_edge(task_id, edge_id, {
            "status": "active",
            "stage": "flow_reconstruction",
            "progress": 25,
            "message": "聚合报文时序与五元组上下文，形成可分析流",
        })
        _aggregate_multi_edge_status(task_id)

        logger.info(
            "[Task %s] Starting detection, edge=%s, file_size=%s, edge_url=%s",
            task_id, edge_id, original_size, edge_url,
        )

        await asyncio.sleep(1)

        _update_per_edge(task_id, edge_id, {
            "status": "active",
            "stage": "svm_prefilter",
            "progress": 35,
            "message": "SVM 初筛丢弃正常流量",
        })
        _aggregate_multi_edge_status(task_id)

        try:
            files = {
                "file": (file_name, file_content, "application/vnd.tcpdump.pcap")
            }
            logger.debug("[Task %s] Calling edge-agent at %s", task_id, edge_url)
            response = httpx.post(
                f"{edge_url}/api/detect",
                files=files,
                timeout=300,
            )
            response.raise_for_status()
            result = response.json()

            edge_agent_task_id = result.get("task_id")
            logger.info(
                "[Task %s] Edge-agent task created for %s: %s",
                task_id, edge_id, edge_agent_task_id,
            )

            for attempt in range(EDGE_AGENT_POLL_HARD_LIMIT):
                status_response = httpx.get(
                    f"{edge_url}/api/status/{edge_agent_task_id}",
                    timeout=10,
                )
                status_response.raise_for_status()
                status_data = status_response.json()

                edge_status = status_data.get("status")
                edge_stage = status_data.get("stage", "pending")
                live_status = edge_status or "active"
                overall_progress = int(status_data.get("overall_progress", status_data.get("progress", 0)))
                stage_progress = int(status_data.get("stage_progress", 0))
                stage_counters = status_data.get("stage_counters", {})
                message = status_data.get("message", "")

                _update_per_edge(task_id, edge_id, {
                    "status": live_status,
                    "stage": edge_stage,
                    "progress": overall_progress,
                    "stage_progress": stage_progress,
                    "stage_counters": stage_counters,
                    "message": message,
                })
                _aggregate_multi_edge_status(task_id)

                if live_status == "completed" or edge_stage == "completed":
                    result_response = httpx.get(
                        f"{edge_url}/api/result/{edge_agent_task_id}",
                        timeout=10,
                    )
                    result_response.raise_for_status()
                    logger.info(
                        "[Task %s] Detection completed successfully for %s",
                        task_id, edge_id,
                    )
                    return {
                        "edge_id": edge_id,
                        "edge_url": edge_url,
                        "edge_agent_task_id": edge_agent_task_id,
                        "status": "completed",
                        "result": result_response.json(),
                    }

                if live_status == "failed" or edge_stage == "failed":
                    logger.error(
                        "[Task %s] Detection failed for %s: %s",
                        task_id, edge_id, status_data.get("error", "Unknown error"),
                    )
                    return {
                        "edge_id": edge_id,
                        "edge_url": edge_url,
                        "edge_agent_task_id": edge_agent_task_id,
                        "status": "failed",
                        "error": status_data.get("error", "Unknown error"),
                    }

                if attempt >= EDGE_AGENT_POLL_SOFT_LIMIT and edge_status == "active":
                    _update_per_edge(task_id, edge_id, {
                        "status": "stalled",
                        "message": message or "当前阶段耗时偏长，但任务仍在运行",
                    })
                    _aggregate_multi_edge_status(task_id)
                await asyncio.sleep(1)
            else:
                timeout_error = "Polling timeout: detection did not reach terminal state"
                logger.error("[Task %s] %s for %s", task_id, timeout_error, edge_id)
                return {
                    "edge_id": edge_id,
                    "edge_url": edge_url,
                    "edge_agent_task_id": edge_agent_task_id,
                    "status": "failed",
                    "error": timeout_error,
                }

        except httpx.HTTPError as exc:
            logger.warning(
                "[Task %s] Edge-agent request failed for %s: %s",
                task_id, edge_id, exc,
            )
            return {
                "edge_id": edge_id,
                "edge_url": edge_url,
                "edge_agent_task_id": None,
                "status": "failed",
                "error": f"edge-agent request failed: {exc}",
            }
    except Exception as exc:
        logger.exception("[Task %s] Detection failed with exception on %s", task_id, edge_id)
        return {
            "edge_id": edge_id,
            "edge_url": edge_url,
            "edge_agent_task_id": None,
            "status": "failed",
            "error": str(exc),
        }


def _update_per_edge(task_id: str, edge_id: str, snapshot: Dict[str, Any]) -> None:
    if task_id not in tasks:
        return
    per = tasks[task_id].setdefault("per_edge_progress", {})
    per[edge_id] = snapshot


def _aggregate_multi_edge_status(task_id: str) -> None:
    if task_id not in tasks:
        return
    per = tasks[task_id].get("per_edge_progress", {})
    if not per:
        return
    progresses = [s.get("progress", 0) for s in per.values()]
    tasks[task_id]["overall_progress"] = sum(progresses) // len(progresses)
    tasks[task_id]["progress"] = tasks[task_id]["overall_progress"]
    tasks[task_id]["per_edge_progress"] = per
    any_active = any(s.get("status") not in ("completed", "failed") for s in per.values())
    all_done = all(s.get("status") in ("completed", "failed") for s in per.values())
    if all_done:
        tasks[task_id]["status"] = "completed"
    elif any_active:
        tasks[task_id]["status"] = "active"
    # Propagate stage-level detail from the most progressed edge so the
    # console can surface granular progress (stage, stage_progress,
    # stage_counters). Only while at least one edge is still active: once
    # every edge reaches a terminal state the caller sets the final
    # stage ("completed"/"failed") and we must not overwrite it with a
    # per-edge intermediate stage.
    most_advanced = max(per.values(), key=lambda s: s.get("progress", 0), default={})
    if any_active and "stage" in most_advanced:
        tasks[task_id]["stage"] = most_advanced["stage"]
    if "stage_progress" in most_advanced:
        tasks[task_id]["stage_progress"] = most_advanced["stage_progress"]
    if "stage_counters" in most_advanced:
        tasks[task_id]["stage_counters"] = most_advanced["stage_counters"]
    tasks[task_id]["message"] = " | ".join(
        f"{eid}: {s.get('stage', '?')} {s.get('progress', 0)}%"
        for eid, s in per.items()
    )
    tasks[task_id]["last_progress_at"] = utc_now_iso()
    mark_task_updated(tasks[task_id])


async def process_detection_multi_edge(
    task_id: str,
    file_path: Path,
    original_size: int,
    edge_targets: List[tuple[str, str]],
) -> None:
    try:
        async with aiofiles.open(file_path, "rb") as uploaded_file:
            file_content = await uploaded_file.read()

        edge_results: Dict[str, Dict[str, Any]] = {}
        edge_agent_task_ids: Dict[str, str] = {}
        primary_edge_id = edge_targets[0][0]

        coroutines = [
            _process_single_edge_detection(
                task_id, file_content, file_path.name, edge_id, edge_url, original_size,
            )
            for edge_id, edge_url in edge_targets
        ]
        gather_results = await asyncio.gather(*coroutines, return_exceptions=True)

        for result in gather_results:
            if isinstance(result, Exception):
                logger.error("[Task %s] Edge detection exception: %s", task_id, result)
                continue
            if isinstance(result, dict):
                eid = result.get("edge_id", "unknown")
                edge_results[eid] = result
                if result.get("edge_agent_task_id"):
                    edge_agent_task_ids[eid] = str(result["edge_agent_task_id"])

        tasks[task_id]["edge_results"] = edge_results
        tasks[task_id]["edge_agent_task_ids"] = edge_agent_task_ids

        completed_results = {
            edge_id: payload["result"]
            for edge_id, payload in edge_results.items()
            if payload.get("status") == "completed" and "result" in payload
        }
        failed_results = {
            edge_id: payload.get("error", "Unknown error")
            for edge_id, payload in edge_results.items()
            if payload.get("status") != "completed"
        }

        if primary_edge_id in completed_results:
            tasks[task_id]["result"] = completed_results[primary_edge_id]
        elif completed_results:
            tasks[task_id]["result"] = next(iter(completed_results.values()))

        if failed_results and not completed_results:
            tasks[task_id]["status"] = "failed"
            tasks[task_id]["stage"] = "failed"
            tasks[task_id]["error"] = "; ".join(
                f"{edge_id}: {message}" for edge_id, message in failed_results.items()
            )
            tasks[task_id]["message"] = "广播检测失败"
            mark_task_updated(tasks[task_id])
            return

        tasks[task_id]["status"] = "completed"
        tasks[task_id]["stage"] = "completed"
        tasks[task_id]["progress"] = 100
        tasks[task_id]["overall_progress"] = 100
        tasks[task_id]["stage_progress"] = 100
        tasks[task_id]["message"] = (
            "广播检测完成（部分 edge 失败）" if failed_results else "广播检测完成"
        )
        if failed_results:
            tasks[task_id]["edge_failures"] = failed_results
        mark_task_updated(tasks[task_id])
    except Exception as exc:
        tasks[task_id]["status"] = "failed"
        tasks[task_id]["stage"] = "failed"
        tasks[task_id]["error"] = str(exc)
        tasks[task_id]["message"] = f"广播检测失败: {exc}"
        mark_task_updated(tasks[task_id])
        logger.exception("[Task %s] Broadcast detection failed with exception", task_id)
    finally:
        if file_path.exists():
            file_path.unlink()
            logger.debug("[Task %s] Cleaned up uploaded file after broadcast", task_id)


def generate_mock_result(task_id: str, original_size: int) -> Dict[str, Any]:
    json_size = int(original_size * 0.215)
    reduction_percent = (
        round((1 - json_size / original_size) * 100, 1) if original_size > 0 else 0
    )

    return {
        "meta": {
            "task_id": task_id,
            "timestamp": utc_now_iso(),
            "agent_version": "edge-agent-v1",
            "processing_time_ms": 1250,
        },
        "statistics": {
            "total_packets": 1500,
            "total_flows": 150,
            "normal_flows_dropped": 148,
            "anomaly_flows_detected": 2,
            "svm_filter_rate": "98.67%",
            "bandwidth_reduction": f"{reduction_percent}%",
        },
        "threats": [
            {
                "id": "threat-001",
                "five_tuple": {
                    "src_ip": "192.168.1.100",
                    "src_port": 54321,
                    "dst_ip": "10.0.0.1",
                    "dst_port": 443,
                    "protocol": "TCP",
                },
                "classification": {
                    "primary_label": "Malware",
                    "secondary_label": "Botnet",
                    "confidence": 0.92,
                    "model": "Qwen3.5-0.8B",
                },
                "flow_metadata": {
                    "start_time": utc_now_iso(),
                    "end_time": utc_now_iso(),
                    "packet_count": 10,
                    "byte_count": 5120,
                    "avg_packet_size": 512.0,
                },
                "token_info": {
                    "token_count": 156,
                    "truncated": False,
                },
            },
            {
                "id": "threat-002",
                "five_tuple": {
                    "src_ip": "192.168.1.105",
                    "src_port": 49876,
                    "dst_ip": "45.33.32.156",
                    "dst_port": 8080,
                    "protocol": "TCP",
                },
                "classification": {
                    "primary_label": "Suspicious",
                    "secondary_label": "C2 Communication",
                    "confidence": 0.87,
                    "model": "Qwen3.5-0.8B",
                },
                "flow_metadata": {
                    "start_time": utc_now_iso(),
                    "end_time": utc_now_iso(),
                    "packet_count": 8,
                    "byte_count": 3072,
                    "avg_packet_size": 384.0,
                },
                "token_info": {
                    "token_count": 98,
                    "truncated": False,
                },
            },
        ],
        "metrics": {
            "original_pcap_size_bytes": original_size,
            "json_output_size_bytes": json_size,
            "bandwidth_saved_percent": reduction_percent,
        },
    }


@app.get("/health")
async def health_check() -> Dict[str, str]:
    return {"status": "healthy", "service": "console", "version": "2.0.0"}


@app.get("/api/edges")
async def get_edges() -> List[Dict[str, Any]]:
    runtime_edge_url_map = await resolve_runtime_edge_url_map()
    routable_edge_ids = get_routable_edge_ids(runtime_edge_url_map)
    archived_inventory = {
        str(edge.get("edge_id", "")).strip(): edge
        for edge in central_agent_client.list_edges()
        if str(edge.get("edge_id", "")).strip() in routable_edge_ids
    }
    return [
        _build_edge_inventory_row(edge_id, archived_inventory.get(edge_id))
        for edge_id in routable_edge_ids
    ]


@app.get("/api/edges/{edge_id}/reports/latest")
async def get_latest_edge_report(edge_id: str) -> Dict[str, Any]:
    return central_agent_client.get_latest_report(edge_id)


@app.get("/api/edges/{edge_id}/reports")
async def get_edge_reports(edge_id: str) -> List[Dict[str, Any]]:
    return central_agent_client.list_edge_reports(edge_id)


@app.post("/api/edges/{edge_id}/analyze")
async def analyze_edge(edge_id: str) -> Dict[str, Any]:
    return central_agent_client.analyze_edge(edge_id)


@app.post("/api/network/analyze")
async def analyze_network(request: NetworkAnalyzeBody | None = None) -> Dict[str, Any]:
    edge_ids = request.edge_ids if request else None
    return central_agent_client.analyze_network(edge_ids=edge_ids or None)


@app.get("/api/cases")
async def get_cases(status: str | None = Query(default=None, max_length=64)) -> List[Dict[str, Any]]:
    normalized_status = status.strip() if isinstance(status, str) and status.strip() else None
    return central_agent_client.list_cases(status=normalized_status)


@app.get("/api/cases/{case_id}")
async def get_case(case_id: str) -> Dict[str, Any]:
    return central_agent_client.get_case(case_id)


@app.post("/api/cases/{case_id}/review")
async def review_case(case_id: str) -> Dict[str, Any]:
    return central_agent_client.trigger_case_review(case_id)


@app.get("/api/corrections")
async def get_corrections() -> List[Dict[str, Any]]:
    return central_agent_client.list_corrections()


@app.get("/api/observability/summary")
async def get_observability_summary() -> Dict[str, Any]:
    return central_agent_client.get_observability_summary()


@app.post("/api/cases/{case_id}/human-review/request")
async def request_case_human_review(
    case_id: str,
    request: HumanReviewQueueBody,
) -> Dict[str, Any]:
    return central_agent_client.request_case_human_review(
        case_id,
        {"reason": request.reason},
    )


@app.post("/api/cases/{case_id}/human-review")
async def submit_case_human_review(
    case_id: str,
    request: HumanReviewSubmissionBody,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "final_label": request.final_label,
        "reason": request.reason,
    }
    if request.notes is not None:
        payload["notes"] = request.notes
    return central_agent_client.submit_case_human_review(case_id, payload)


@app.post("/api/chat")
def chat_proxy(request: ChatProxyRequest) -> dict[str, Any]:
    return central_agent_client.chat(request.model_dump())


@app.post("/api/detect", response_model=DetectionResponse)
async def upload_pcap(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> DetectionResponse:
    if not file.filename:
        logger.warning("Upload rejected: no filename provided")
        raise HTTPException(status_code=400, detail="No file provided")

    if not file.filename.lower().endswith(SUPPORTED_PCAP_EXTENSIONS):
        logger.warning("Upload rejected: invalid format - %s", file.filename)
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Only .pcap and .pcapng files are accepted",
        )

    task_id = generate_task_id()
    file_path = UPLOAD_DIR / f"{task_id}_{file.filename}"

    async with aiofiles.open(file_path, "wb") as output_file:
        content = await file.read()
        original_size = len(content)
        await output_file.write(content)

    logger.info(
        "Task created: %s, file=%s, size=%s bytes",
        task_id,
        file.filename,
        original_size,
    )

    edge_url = EDGE_URL_MAP.get("edge1", EDGE_AGENT_URL)
    initialize_task(task_id, file.filename, original_size)
    background_tasks.add_task(process_detection, task_id, file_path, original_size, edge_url)

    return DetectionResponse(
        status="success",
        task_id=task_id,
        message="Detection task started",
    )


@app.get("/api/demo-samples")
async def get_demo_samples() -> List[Dict[str, Any]]:
    samples = []
    for sample_file in get_demo_sample_files():
        samples.append(
            {
                "id": sample_file.name,
                "filename": sample_file.name,
                "display_name": build_display_name(sample_file.name),
                "size_bytes": sample_file.stat().st_size,
            }
        )
    return samples


@app.post("/api/detect-demo", response_model=DetectionResponse)
async def detect_demo_sample(
    payload: DemoDetectRequest,
    background_tasks: BackgroundTasks,
) -> DetectionResponse:
    sample_path = resolve_demo_sample(payload.sample_id)
    task_id = generate_task_id()
    file_path = UPLOAD_DIR / f"{task_id}_{sample_path.name}"
    original_size = sample_path.stat().st_size
    runtime_edge_url_map = await resolve_runtime_edge_url_map()
    try:
        edge_targets = resolve_edge_targets(
            selected_edge_id=payload.edge_id,
            broadcast_enabled=payload.broadcast_enabled,
            broadcast_edge_ids=payload.broadcast_edge_ids,
            edge_url_map=runtime_edge_url_map,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"{payload.edge_id} not available in current deployment",
        ) from exc

    shutil.copyfile(sample_path, file_path)

    primary_edge_id, primary_edge_url = edge_targets[0]

    logger.info(
        "Demo task created: %s, sample=%s, size=%s bytes, edge=%s, broadcast=%s, targets=%s",
        task_id,
        sample_path.name,
        original_size,
        primary_edge_id,
        payload.broadcast_enabled,
        [t[0] for t in edge_targets],
    )
    initialize_task(task_id, sample_path.name, original_size)
    tasks[task_id]["edge_id"] = primary_edge_id
    tasks[task_id]["broadcast_enabled"] = payload.broadcast_enabled
    tasks[task_id]["target_edge_ids"] = [t[0] for t in edge_targets]
    if len(edge_targets) > 1:
        background_tasks.add_task(
            process_detection_multi_edge,
            task_id,
            file_path,
            original_size,
            edge_targets,
        )
    else:
        background_tasks.add_task(
            process_detection,
            task_id,
            file_path,
            original_size,
            primary_edge_url,
        )

    return DetectionResponse(
        status="success",
        task_id=task_id,
        message="Detection task started",
    )


@app.get("/api/status/{task_id}")
async def get_task_status(task_id: str) -> TaskStatus:
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    task = tasks[task_id]
    return TaskStatus(
        task_id=task_id,
        status=task.get("status", "unknown"),
        stage=task.get("stage", "unknown"),
        progress=task.get("progress", 0),
        overall_progress=task.get("overall_progress", task.get("progress", 0)),
        stage_progress=task.get("stage_progress", 0),
        stage_counters=task.get("stage_counters", {}),
        message=task.get("message", ""),
        last_progress_at=task.get("last_progress_at"),
        per_edge_progress=task.get("per_edge_progress", {}),
    )


@app.get("/api/tasks/active")
async def get_active_tasks() -> list[dict[str, Any]]:
    active_statuses = {"pending", "active", "stalled"}
    active_items = [
        summarize_task(task)
        for task in tasks.values()
        if task.get("status") in active_statuses
    ]
    active_items.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return active_items


@app.get("/api/result/{task_id}")
async def get_task_result(task_id: str) -> Any:
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    task = tasks[task_id]
    if task.get("stage") != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Task not completed. Current stage: {task.get('stage')}",
        )

    if "error" in task:
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error_code": "DETECTION_FAILED",
                "message": task["error"],
            },
        )

    return task.get("result", {})


if STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/")
async def serve_index() -> Any:
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"message": "Console API is running. Frontend not built yet."}


@app.get("/{path:path}")
async def serve_spa(path: str) -> Any:
    file_path = STATIC_DIR / path
    if file_path.exists() and file_path.is_file():
        return FileResponse(file_path)

    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)

    raise HTTPException(status_code=404, detail="Not found")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
