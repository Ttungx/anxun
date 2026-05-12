# Multi-Edge & 协同态势 Bug Fix Plan

> 全量测试后发现的五个功能性缺陷，按根因分析和修复方案整理。

---

## Bug 1: 前端只显示 edge1 状态，edge2/edge3 被忽略

### 根因

`App.tsx` 的 `handleAssignedDemoStart` 通过 `Promise.all` 同时向 3 个 edge 发起 `startDemoDetection`，正确地创建了 3 个独立任务（3 个 task_id）。但关键问题在第 814-818 行：

```typescript
const primary = responses[0]
setTaskId(primary.response.task_id)                    // ← 只跟踪 edge1 的 task_id
setTaskFilename(primary.row.sample.filename)
await pollStatus(primary.response.task_id, ...)        // ← 只轮询 edge1 的状态
```

**只跟踪第一个 task_id**，当 edge1 完成后 `pollStatus` 结束，前端认为整个工作完成并归档。edge2/edge3 的任务仍在后台运行，但前端完全不感知。

### 修复方案

将单任务轮询改为多任务并发轮询：

1. 存储所有 started task IDs（而非只存 primary）
2. 并发轮询所有任务状态
3. 整体进度 = 所有任务进度的平均值
4. 全部完成后才归档

**修改文件:** `console/frontend/src/App.tsx`
- 新增 state: `activeTaskIds: string[]`（替代单个 `taskId` 用于多 edge 场景）
- 新增 `pollAllTasks()` 函数：并发轮询所有 task_id，用 `Promise.all` 合并状态
- `handleAssignedDemoStart` 结尾调用 `pollAllTasks` 替代 `pollStatus(primary.response.task_id)`
- `pollStatus` 保留用于单 edge 模式，不受影响

---

## Bug 2: 后端 multi-edge 检测串行执行，前端进度只反映一个 edge

### 根因

`console/backend/app/main.py` 的 `process_detection_multi_edge` 第 564 行：

```python
for edge_id, edge_url in edge_targets:
    single_result = await _process_single_edge_detection(...)
```

**串行 await**，每个 edge 检测完成后才开始下一个。而 `_process_single_edge_detection` 内部直接修改 `tasks[task_id]` 的全局状态（stage、progress、message），所以后一个 edge 会覆盖前一个 edge 的进度。

### 修复方案

将串行改为并发执行：

```python
# 改前:
for edge_id, edge_url in edge_targets:
    single_result = await _process_single_edge_detection(...)

# 改后:
import asyncio
tasks_coro = [_process_single_edge_detection(...) for _, _ in edge_targets]
edge_results_list = await asyncio.gather(*tasks_coro, return_exceptions=True)
```

同时 `_process_single_edge_detection` 需要改为**按 edge_id 分离进度**，不再直接写全局 `tasks[task_id]`。改为返回进度信息，由外层聚合：

- 每个子任务返回 `{edge_id, status, progress, stage, ...}`
- 外层聚合为 `per_edge_progress: {edge1: 30, edge2: 80, edge3: 0}`
- `overall_progress = avg(per_edge_progress)`

**修改文件:** `console/backend/app/main.py`
- `process_detection_multi_edge` 改为 `asyncio.gather` 并发
- 新增 `tasks[task_id]["per_edge_progress"]` 字段
- `_process_single_edge_detection` 改为独立写子任务进度，不覆盖全局

---

## Bug 3: 中心研判问答不可用

### 根因

`.env` 文件中 `EXTERNAL_LLM_BASE_URL` 的值被改成了：

```
EXTERNAL_LLM_BASE_URL=https://api.lkeap.cloud.tencent.com/coding/anthropic
```

而 `llm_client.py` 的 `_chat_completions_url()` 会自动拼接 `/chat/completions`，最终请求地址变成：

```
https://api.lkeap.cloud.tencent.com/coding/anthropic/chat/completions
```

这个 URL 可能不正确（原值是 `/v1/chat/completions`）。加上 `central-agent` 容器内 `.env` 通过 `env_file` + `environment` 双重传递，如果 `environment` 中 `${EXTERNAL_LLM_BASE_URL:-}` 取到了空值，会覆盖 `.env` 的配置。

### 修复方案

1. **确认正确的 LLM endpoint URL** — 需要用户验证 `https://api.lkeap.cloud.tencent.com/coding/anthropic` 是否为正确的 API 地址。如果是腾讯云 API，它可能需要不同的路径格式。
2. **修复 `.env` 中的 URL** — 恢复为带 `/v1` 前缀的格式，或者调整 `llm_client.py` 使其不再拼接路径。
3. **验证 Docker 容器内环境变量** — `docker exec tanwei-central-agent env | grep EXTERNAL_LLM` 确认容器内实际拿到的值。

**修改文件:** `.env`（URL 修正） + 可能需要修改 `central-agent/app/llm_client.py` 的 URL 拼接逻辑

---

## Bug 4: tinba.pcap 检测结果从 "malware" 降级为 "Suspicious activity"

### 根因分析

这个不是代码 bug，而是**运行时环境问题**，可能原因：

1. **adapter 未正确加载** — `central-edge-model-service` 的 adapter volume mount 路径不对，或 vLLM 启动时 adapter 加载失败
2. **模型冷启动** — 首次请求时 adapter 还未完成加载，降级到 base model 推理
3. **edge-agent 的 classification prompt 被改过** — 但从代码检查看 prompt 没有变化

### 修复方案

1. 检查 `central-edge-model-service` 容器日志确认 adapter 是否成功加载：
   ```bash
   docker logs tanwei-central-edge-model-service 2>&1 | grep -i "adapter\|lora\|error"
   ```
2. 检查 adapter 目录是否存在：
   ```bash
   ls -la /root/anxun/adapter/checkpoint-128793/
   ```
3. 确认 `CLASSIFICATION_ADAPTER_NAME` 环境变量在 edge-agent 容器内正确设置

**此问题不需要代码修改，需要运维检查和日志确认。**

---

## Bug 5: 协同态势拓扑图显示上一次任务状态

### 根因

`TheaterPage.tsx` 的轮询依赖 `getEdges()` 和 `getActiveTasks()`：

- `getEdges()` → 调用 `GET /api/edges` → console backend → central-agent `GET /api/v1/edges`
- `getActiveTasks()` → 调用 `GET /api/tasks/active` → console backend 本地内存

`getEdges()` 返回的是 central-agent 中**已归档的报告摘要**（threat_count、risk_level），不是实时检测进度。当一个新任务正在运行时，edge 的 `threat_count` 仍然是上一次已完成任务的结果。

`getActiveTasks()` 返回的是 console backend 内存中的活跃任务，但只有**一个全局 task 记录**（Bug 2 导致），且其进度数据被最后一个 edge 覆盖。

### 修复方案

1. **修复 Bug 2 后**，后端的 `tasks[task_id]` 会包含 `per_edge_progress`，前端可以按 edge 分别展示实时进度
2. 在 `TheaterTopology` 组件中，将 `activeTasks` 中的 per-edge 进度覆盖 edges 的静态 `threat_count`：
   - 如果某 edge 有活跃任务 → 显示 "检测中 XX%"
   - 如果无活跃任务且有归档报告 → 显示归档的 threat_count
   - 如果无活跃任务也无报告 → 显示 "待命"

**修改文件:** `console/frontend/src/pages/TheaterPage.tsx` + `TheaterTopology.tsx`

---

## Bug 6: 任务编号格式

### 根因

经检查代码，`generate_task_id()` 已经正确实现为 `YYYYMMDD-HHMMSS-{uuid[:8]}` 格式（`console/backend/app/main.py` 第 49-54 行），且 upload 和 demo detect 都已调用。

**可能的原因:** 用户看到的是旧任务 ID（在修复之前创建的），或者 edge-agent 返回的 task_id（edge-agent 自己内部仍用 `uuid4()`）。

### 修复方案

确认用户看到的是 console backend 的 task_id 还是 edge-agent 的 task_id。如果是 console 层面，已经修复。

---

## 修复优先级

| 优先级 | Bug | 影响 | 复杂度 |
|--------|-----|------|--------|
| P0 | Bug 1: 前端只跟踪 edge1 | 核心功能缺失 | 中 |
| P0 | Bug 2: 后端串行执行 | 核心功能缺失 | 中 |
| P0 | Bug 3: 问答不可用 | 核心功能缺失 | 低 |
| P1 | Bug 5: 拓扑图旧状态 | 依赖 Bug 1+2 修复 | 低 |
| P2 | Bug 4: 检测降级 | 运维问题，非代码 | 无代码改动 |
| P2 | Bug 6: 任务编号 | 可能已修复，需确认 | 无 |

## 修复顺序建议

1. 先修 Bug 2（后端并发 + per-edge 进度）→ 这是数据层基础
2. 再修 Bug 1（前端多任务轮询）→ 依赖 Bug 2 的 per-edge 数据
3. 修 Bug 3（LLM URL 配置）→ 独立问题，快速修复
4. 修 Bug 5（拓扑图实时状态）→ 依赖 Bug 1+2 的数据
5. 确认 Bug 4 和 Bug 6
