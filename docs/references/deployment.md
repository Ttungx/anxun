---
name: deployment
description: console + edge-agent + central-agent 的部署模式、环境变量与失败策略
type: reference
---

# 部署指南（Console + Edge + Central）

## 1. 目标拓扑

```text
console -> edge-agent -> svm-filter-service / central-edge-model-service
console -> central-agent
edge-agent -> central-agent   (event package / reports archive)
central-agent -> edge-agent   (central-to-edge context retrieval / actions)
```

关键约束：

- `console` 是统一控制台入口。
- `edge-agent` 保持本地检测闭环可独立运行。
- `central-agent` 默认只消费结构化 JSON，不接收原始 pcap/payload。
- `edge-agent` 的分类模型运行时已集中到 `central-edge-model-service`；`central-agent` 仍继续调用外部 API。
- 全网综合研判仅手动触发，不自动调度。

## 2. 资源与依赖

### 2.1 硬件建议

| 环境 | CPU | 内存 | 磁盘 |
|------|------|------|------|
| 开发/演示 | 4 cores | 8 GB | 20 GB |
| 边缘节点 | 2-4 cores | 2-4 GB | 10-50 GB SSD |
| 中心节点（当前外部 API 代理模式） | 2+ cores | 2+ GB | 10+ GB |
| 中心节点（后续本地 LLM 模式） | 8+ cores | 16+ GB | 50+ GB |

### 2.2 软件版本

| 软件 | 最低版本 | 推荐版本 |
|------|------|------|
| Docker | 20.10 | 24.0+（Windows 用 Docker Desktop，WSL2 后端） |
| Docker Compose | 2.0 | 2.20+ |
| Linux Kernel | 4.18 | 5.10+ |
| NVIDIA 驱动 | 较新 | 最新版（vLLM 推理依赖；Windows 走 NVIDIA Windows 驱动的 WSL2 GPU 支持，**勿在 WSL 内另装 Linux 驱动**） |

### 2.3 Windows 开发环境

项目开发环境永久采用「Windows 侧编辑 + WSL2 提供 Docker」拓扑：

- 项目代码位于 Windows 磁盘（如 `E:\...\anxun`，WSL 视角 `/mnt/e/.../anxun`）。
- Python 虚拟环境用 uv 创建在项目根目录 `.venv/`（Windows 结构为 `.venv\Scripts\`）。
- Docker Desktop 后端勾选 WSL2，复用现有 Ubuntu distro 仅作容器引擎。
- GPU 经 NVIDIA Windows 驱动的 WSL2 GPU 支持直通，无需额外配置。
- `scripts/*.sh` 是 bash 脚本，必须在 WSL 终端或 Git Bash 执行。
- 仓库换行符统一 LF（`.gitattributes` 强制），Windows clone 后须 `git config core.autocrlf input`。

搭建与排障细节见 `windows-dev-setup.md`。

## 3. 端口与暴露策略

| 服务 | 容器端口 | 暴露策略 |
|------|------|------|
| `console` | 8000 | 映射宿主 `3000`（管理员首选入口） |
| `edge-agent` | 8002 | 开发/联调用途映射宿主 `8002` |
| `central-agent` | 8003 | 开发/联调用途映射宿主 `8003` |
| `svm-filter-service` | 8001 | 开发诊断用途映射宿主 `8001` |
| `central-edge-model-service` | 8090 | 校内私网共享分类模型服务，开发诊断映射宿主 `8090` |

`central-edge-model-service` 适配器相关变量：

| 变量 | 默认值 | 说明 |
|------|------|------|
| `ENABLE_ADAPTERS` | `false` | 启用 vLLM LoRA 运行时 |
| `DEFAULT_ADAPTER` | 空 | 默认转发到的 adapter 名称 |
| `DEFAULT_ADAPTER_PATH` | 空 | 默认 adapter 的容器内路径 |
| `VLLM_MAX_LORA_RANK` | `32` | vLLM LoRA rank 上限 |

说明：

- 单机演示可直接暴露以上端口。
- 多 edge 实际部署时，`central-agent` 到各 edge 的 central-to-edge 通道建议走内网或 VPN。
- `svm-filter-service` 更适合作为 edge 本机或边缘侧私网依赖，不建议公网暴露。
- `central-edge-model-service` 仅作为内部共享分类服务设计，不建议公网暴露。

## 4. 环境变量

### 4.1 console

| 变量 | 默认值 | 说明 |
|------|------|------|
| `EDGE_AGENT_URL` | `http://edge-agent:8002` | console -> edge-agent |
| `EDGE_URL_MAP` | 见下 | edge_id 到 URL 的映射，默认仅含 `edge1` |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | console -> central-agent |
| `LOG_LEVEL` | `INFO` | 日志级别 |
| `DEMO_SAMPLES_DIR` | `/app/demo-samples` | 演示样本路径 |

说明：

- 未显式设置 `EDGE_URL_MAP` 时，默认仅注册 `edge1`（`http://edge-agent:8002`）。
- 只有通过环境变量显式配置多个 edge 后，才会追加额外路由条目。
- 在 docker 开发模式下，如果 `multi-edge` profile 已启动且 `edge-agent-edge2` / `edge-agent-edge3` 健康可达，`console` 会自动发现这些默认服务地址并把它们加入当前运行时 edge 集合，即使未显式设置 `EDGE_URL_MAP`。
- `/api/edges` 仅返回当前可路由的 edge，不可路由的 edge 不作为检测目标暴露。
- 旧 scenario dry-run API 已移除；当前演示样本通过 `DEMO_SAMPLES_DIR` 暴露，并由 console 分发给可路由 edge 执行真实检测任务。

### 4.2 edge-agent

| 变量 | 默认值 | 说明 |
|------|------|------|
| `SVM_SERVICE_URL` | `http://svm-filter-service:8001` | SVM 初筛服务 |
| `CLASSIFICATION_MODEL_BASE_URL` | `http://central-edge-model-service:8090` | 共享 edge 分类模型服务 |
| `CLASSIFICATION_MODEL_NAME` | `qwen3.5-0.8b` | 基础模型标识 |
| `CLASSIFICATION_API_KEY` | 空 | 共享模型服务可选鉴权 |
| `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | `30` | 分类调用超时（秒） |
| `CLASSIFICATION_ADAPTER_NAME` | 空 | 如 central-edge-model-service 启用默认 adapter，可显式指定 adapter 名称 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | 上报 `POST /api/v1/events`（空则跳过自动上报） |
| `CENTRAL_AGENT_TIMEOUT_SECONDS` | `5` | 上报超时（秒） |
| `EDGE_ID` | `edge1` | 边缘节点 ID |
| `MAX_TIME_WINDOW` | `60` | 时间窗截断 |
| `MAX_PACKET_COUNT` | `10` | 包数截断 |
| `MAX_TOKEN_LENGTH` | `690` | token 长度上限 |
| `EVIDENCE_CACHE_TTL_SECONDS` | `900` | edge 侧证据缓存 TTL，同时回写到 `retrieval_handle.cache_ttl_seconds` |
| `GUARDRAIL_LOW_CONFIDENCE_NORMAL_THRESHOLD` | `0.8` | LLM `Normal` 低置信阈值；低于该值时允许 guardrail 提升为 `Suspicious` |
| `GUARDRAIL_SCAN_CONFLICT_THRESHOLD` | `0.7` | scan 信号与 `Normal` 冲突时所需的 SVM 阈值 |
| `GUARDRAIL_SVM_CONFLICT_THRESHOLD` | `0.9` | 纯 SVM/LLM `Normal` 冲突时的强覆盖阈值 |
| `GUARDRAIL_SMB_CONFLICT_THRESHOLD` | `0.7` | SMB exploit-like 模式与 `Normal` 冲突时所需的 SVM 阈值 |
| `LOG_LEVEL` | `INFO` | 日志级别 |

### 4.2.1 central-edge-model-service

| 变量 | 默认值 | 说明 |
|------|------|------|
| `MODEL_PATH` | `/models/qwen3.5-0.8b` | vLLM base model path |
| `MODEL_NAME` | `qwen3.5-0.8b` | base model name used by proxy fallback |
| `VLLM_GPU_MEMORY_UTILIZATION` | `0.8` | vLLM GPU memory ratio |
| `API_KEY` | 空 | 共享分类服务可选 Bearer 鉴权；compose 默认透传 `${CLASSIFICATION_API_KEY:-}` |
| `ENABLE_ADAPTERS` | `false` | 是否启用 LoRA adapter runtime |
| `DEFAULT_ADAPTER` | 空 | 默认转发 adapter 名称 |
| `DEFAULT_ADAPTER_PATH` | 空 | 默认 adapter 挂载路径 |
| `VLLM_MAX_LORA_RANK` | `32` | `vllm serve --max-lora-rank` |

说明：

- 当 `ENABLE_ADAPTERS=true` 时，`start.sh` 会为 `vllm serve` 注入 `--enable-lora --max-lora-rank`。
- 当 `DEFAULT_ADAPTER` 与 `DEFAULT_ADAPTER_PATH` 同时设置时，还会追加 `--lora-modules <name>=<path>`。
- compose 默认把 `CLASSIFICATION_API_KEY` 透传到该服务的 `API_KEY`，这样 edge-agent 的 Bearer header 与服务端校验能够对齐。
- 代理层会把缺失 `model` 或显式请求基础 `MODEL_NAME` 的调用改写为 `DEFAULT_ADAPTER`，这样 edge-agent 无需感知服务侧 adapter mount 细节。
- 当前代理面向 edge-agent 的非流式 `chat.completions` 调用；若后续需要 `stream=true` 或完整 OpenAI 兼容语义，应单独扩展。
- 比赛/演示环境的 adapter 配置见 `feature/competition-demo` 分支中的 `docker-compose.competition.yml`。

#### P6 观测与 adapter 切换

`central-agent` 暴露两个轻量观测入口，供压测、答辩演示和 dashboard 采集：

- `GET /api/v1/observability/summary`：返回结构化 JSON，包含 case 状态计数、timeline 的 `agent_role` / `entry_type` 计数、action 状态计数、action 失败率、平均 review 决策耗时。
- `GET /metrics`：返回 Prometheus text format，可采集 `central_agent_case_total`、`central_agent_timeline_event_total`、`central_agent_action_total`、`central_agent_review_decision_latency_ms_avg`、`central_agent_action_failure_rate`。

adapter 热切换默认保持关闭：

- 默认演示与开发环境继续使用 `ENABLE_ADAPTERS=false`。
- 当 correction 导出和再训练完成后，可显式改为 `ENABLE_ADAPTERS=true`，并设置 `DEFAULT_ADAPTER` 与 `DEFAULT_ADAPTER_PATH` 指向 `artifacts/` 下的 adapter 产物。
- `edge-agent` 可继续保持 `CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090`，必要时通过 `CLASSIFICATION_ADAPTER_NAME` 指定服务侧 adapter 名称。

### 4.3 central-agent

| 变量 | 默认值 | 说明 |
|------|------|------|
| `CENTRAL_AGENT_DB_PATH` | `/app/data/central-agent.db` | central SQLite 路径，包含 reports、cases、corrections |
| `CENTRAL_AGENT_CONTEXT_BUDGET` | `3` | CentralAgentRunner 每次 run 允许的 `fetch_edge_context` 回拉次数上限（端云带宽约束） |
| `CENTRAL_AGENT_MAX_ITERATIONS` | `8` | CentralAgentRunner 的 LLM↔tool 循环最大迭代数，到顶强制降级 finalize |
| `CENTRAL_AGENT_REVIEW_RUNTIME` | `legacy` | `legacy` or `langgraph`（仅 `/review` 用；待 legacy review_loop 删除后本项移除） |
| `CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH` | `/app/data/central-agent-review-checkpoints.db` | LangGraph checkpoint SQLite path（待 legacy runtime 删除后本项移除） |
| `EDGE_CLIENT_TIMEOUT_SECONDS` | `10` | central-to-edge context retrieval 超时 |
| `EDGE_CONTEXT_URL_MAP` | `{}` | `edge_id -> base_url` JSON 映射，供 central 回拉 `/api/v1/events/{event_id}/context` |
| `EXTERNAL_LLM_BASE_URL` | 空 | 开发阶段外部 LLM Base URL |
| `EXTERNAL_LLM_API_KEY` | 空 | 开发阶段外部 LLM API Key |
| `EXTERNAL_LLM_MODEL` | `gpt-4o-mini` | 当前中心推理模型标识 |
| `EXTERNAL_LLM_TIMEOUT_SECONDS` | `45` | 外部 LLM 请求超时 |
| `LOG_LEVEL` | `INFO` | 日志级别 |

说明：

- 当前代码路径使用 `EXTERNAL_LLM_*` 访问外部 API。
- 这只是算力受限下的开发替代；部署策略仍应按“central 本地 LLM”做网络与隐私边界设计。
- 多 edge 联动前，必须补齐 `EDGE_CONTEXT_URL_MAP`，否则 central 无法对指定 edge 发起补证。
- `/chat`、`/network/analyze`、`/edges/{id}/analyze` 已委托 `CentralAgentRunner`（advise/investigate intent），受 `CENTRAL_AGENT_CONTEXT_BUDGET` 与 `CENTRAL_AGENT_MAX_ITERATIONS` 约束。
- `/api/v1/cases/{id}/review` 仍走 legacy runtime（`CENTRAL_AGENT_REVIEW_RUNTIME`），待后续删除 legacy `review_loop` 后迁移到 Runner（adjudicate intent）。届时 `CENTRAL_AGENT_REVIEW_RUNTIME` 与 `CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH` 一并移除。
- business truth is `cases` / `case_timeline` / `corrections`; checkpoint DB is separate/local execution state, not business truth。

## 5. 部署模式

### 5.1 模式 A：边缘闭环（不含 central-agent）

用于仅验证边缘检测链路：

```bash
docker compose up -d central-edge-model-service svm-filter-service edge-agent console
```

此模式下：

- `console` 的中央分析、cases、corrections 相关入口应视为降级不可用。
- `edge-agent` 仍应完成本地检测并返回结果。
- `CENTRAL_AGENT_URL` 可留空，或保持默认但容忍上报失败。

### 5.2 模式 B：完整三层（当前开发默认）

主 `docker-compose.yml` 已纳入 `central-agent`。启动前请在宿主环境或 `.env` 中准备：

```bash
export EXTERNAL_LLM_BASE_URL="https://your-llm-endpoint.example/v1"
export EXTERNAL_LLM_API_KEY="your-api-key"
export EXTERNAL_LLM_MODEL="gpt-4o-mini"
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002"}'
```

启动：

```bash
docker compose up -d
```

### 5.3 模式 C：Phase 2 多 Edge 联调

用于验证 `Phase 2 - Multi-Edge Collaboration & Ops`：

```bash
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
docker compose --profile multi-edge up -d
```

此模式下：

- `edge-agent` 继续作为 `edge1`
- `edge-agent-edge2` 与 `edge-agent-edge3` 分别作为额外 edge 实例
- `central-agent` 必须能按 `edge_id` 回拉指定 edge 的 context / actions
- `console` 仍通过统一入口展示多 Edge 归档、cases 与 network analysis

### 5.4 模式 D：目标形态（central 本地 LLM）

当前仓库已把 edge 分类模型运行时接进 `central-edge-model-service`，并保留：

- `edge-agent` 到 `central-edge-model-service` 的共享分类通路
- `central-agent` 继续走 `EXTERNAL_LLM_*` 外部 API 通路
- `edge-agent` 到 `central-agent` 的结构化 event package 通路
- `central-agent` 到 edge 的 central-to-edge 补证通路
- `cases` / `corrections` / reports 的持久化卷和 backup 机制

## 6. 运行检查

```bash
curl -s http://localhost:3000/health
curl -s http://localhost:8002/health
curl -s http://localhost:8001/health
curl -s http://localhost:8090/health
curl -s http://localhost:8003/health
```

建议补充联调检查：

1. 从 console 发起一次检测，确认 `meta.central_reporting.event_id/case_id/evidence_id` 已写回结果。
2. 调 `GET /api/cases` 与 `GET /api/corrections`，确认 central 可查询案件与纠错。
3. 对某个案件执行 `POST /api/cases/{case_id}/review`，确认 review loop 能返回 `confirm`、`correct` 或 `request_more_context`。
4. 当 `request_more_context` 发生时，确认 `EDGE_CONTEXT_URL_MAP` 所指 edge 可响应 retrieval。
5. 打开 console 默认页，确认 `协同态势` 显示 live topology、agent collaboration timeline 与 AI chat；再通过 Workspace 的 per-edge sample assignment 为不同 edge 分配 demo 样本并启动检测。
6. 调 `POST /api/chat`，确认 console backend 会代理到 central-agent `POST /api/v1/chat`；如外部 LLM 不可用，应返回明确降级信息而不是静默失败。

## 7. 数据持久化、backup 与 retention

### 7.1 edge-agent

- `uploads/`：检测上传文件的短期工作目录，应设置清理策略。
- `EVIDENCE_CACHE_TTL_SECONDS`：控制 event 级证据缓存 retention；当前默认 900 秒。
- 证据缓存是短期工作内存，不应替代长期归档。

### 7.2 central-agent

- `CENTRAL_AGENT_DB_PATH` 持久化保存：
  - reports archive
  - `cases`
  - `case_events`
  - `case_timeline`
  - `corrections`
- 建议把 `/app/data` 映射到持久卷，并纳入定期 backup。
- 建议至少区分：
  - 短期 retention：event 级补证缓存与联调日志
  - 中期 retention：cases / corrections / reports
  - 长期 backup：central SQLite 快照或后续数据库备份

## 8. 失败策略

1. `edge-agent` 检测失败仅影响该任务，不影响其他 Edge。
2. `edge-agent -> central-agent` 上报失败，不阻断本地检测闭环完成。
3. `central-agent -> edge-agent` 回拉失败，仅影响当前案件调查，不影响 edge 主链。
4. `central-agent` 当前外部 LLM 不可用时，cases 与归档仍可查询，但分析/复核能力会失败。
5. 全网综合研判失败，不影响单 Edge 查询、cases 查看与 corrections 浏览。

## 9. 数据安全与上云红线

绝对禁止上云字段：

- 原始 pcap 二进制
- 原始 payload
- 完整十六进制包内容
- 其他 pcap/payload-like 衍生字段（如 `packet hex`、`application payload`）

补充说明：

- `prompt`、异常栈、环境变量、本地路径等敏感调试信息同样不应进入上云契约。
- 默认允许上云的是 event package / correction record / reports archive 中的结构化字段。
- 若未来开放样本导出，也应走显式人工流程；当前训练执行仍 deferred。

## 10. Phase 2 多 Edge 验证路径

Phase 2 已完成归档（2026-04-15）。验证路径如下：

```bash
rtk python3 -m unittest central-agent.tests.test_central_agent_api central-agent.tests.test_contract_governance -v
rtk python3 -m unittest console.backend.tests.test_control_plane -v
```

验收标准：

- 多 Edge `event package` 可挂入同一 `case_id`
- `case detail` 返回稳定排序的 `edge_ids` 与 `correlation_summary`（含 `cross_edge_signals`、`time_window`）
- 手动 `network analyze` 可按请求的 `edge_ids` 收敛到目标范围
- forbidden `payload_hex` / payload-like 字段继续被拒绝
- `TD-012` 已于 Phase 2 完成时关闭
