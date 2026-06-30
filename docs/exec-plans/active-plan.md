---
name: active-plan
description: 当前执行计划（项目深度优化进行中）
type: project
status: active
updated_at: 2026-06-29
---

# 探微 (Tanwei) — 当前执行计划

## 状态：端侧优先架构重构准备中

端云协同多 Agent 平台已完成 P0-P7 交付并收口。当前进入端侧优先架构重构阶段：edge 负责单 pcap / 单边缘节点内可就地完成的行为融合，central 负责结构化情报消费、轻量二次研判与跨 edge 关联。

### 已完成

| Workstream | 完成日期 | 核心改动 |
|-----------|----------|----------|
| SVM 特征统一 + RBF 重训 | 2026-06-18 | 统一特征提取器，异常召回率 63% → 93%，准确率 75% → 93% |
| SVM confidence 语义修复 | 2026-06-18 | 修复 abs(sigmoid) bug，guardrail 决策不再被污染 |
| 文档系统重构 | 2026-06-18 | 合并 core-beliefs/traffic-tokenization 入 architecture.md，精简 AGENTS.md 为路书 |
| central-agent 工具调用型重构 | 2026-06-21 | `/review` 已迁移到 `CentralAgentRunner` adjudicate intent；LangGraph runtime 已删除，Branch A 确定性快路径保留 |
| edge-agent 拆分前置清理 | 2026-06-29 | 抽出 `task_manager.py` / `api_routes.py`；context retrieval 收口为结构化层级，删除 `raw_window` 暴露 |

### 进行中

| Workstream | 目标 |
|-----------|------|
| edge 行为融合层 | 在 edge 本地把多条单流威胁融合为行为级 incident，计算 interval distribution / burst score / topology features，并用确定性规则给出 refined label（C2 / Scan / ...） |
| edge-agent 架构拆分 | 继续收口 `detection_pipeline`，让 `main.py` 只保留 FastAPI 装配与少量兼容导出 |
| Harness 机制化落地 | 把 edge 行为融合契约、context retrieval allowlist、端云边界纳入可执行契约测试 |

### 下一阶段优先级

1. **Plan A：edge behavior fusion**
   - 新增 `behavior_features.py`：从 `flow_metadata.start_time/end_time` 计算时间间隔分布、源爆发度、流量聚合特征。
   - 新增 `behavior_classifier.py`：用轻量确定性规则识别 C2 Beacon / Scan 等行为级标签。
   - 改造 `incident_aggregator.py`：将 incident 从 `(label,dst_ip,dst_port)` 的浅分组升级为带 `behavior_features` / `refined_label` / `classification_reason` 的行为级结论。
   - 改造 `report_mapper.py`：用 incident 行为特征填充 `event.local_context`，替代 `similar_event_count=1` / `source_burst_score=None` 等占位值。

2. **Plan B：central batch second opinion**
   - central 在 ingest 后按批次消费 enriched event，不同步阻塞 edge 检测。
   - central 只基于结构化情报做轻量 second opinion / case timeline 写回。
   - central 重点做跨 edge / 跨 case 关联，而不是重做单 pcap 深度分析。

### 本轮增量（2026-06-29）

- `TaskStage` / `Task` / `TaskStatus` / `tasks` / 进度快照逻辑迁入 `services/edge-agent/app/task_manager.py`，`app.main` 继续兼容导出。
- status / result / context / action 的响应构造迁入 `services/edge-agent/app/api_routes.py`，FastAPI 路由仍在 `main.py` 注册。
- central-to-edge context retrieval 收口为 `summary_plus | evidence_plus | correlated_flows`，删除对 `raw_window` / `max_raw_window_seconds` 的上云契约暴露。
- `tests/test_harness_contracts.py` 增加 edge-agent 拆分边界与 context retrieval allowlist 回归检查。

### Deferred（暂不动）

- LLM adapter 训练（纳入计划但不实际更改）
- ~~langgraph 运行时去留~~ → 已删除（Task 17，删除 LangGraph workflows/runtime；`/review` 已迁移到 Runner adjudicate intent，Branch A 确定性快路径保留）

### 维护期守则

- case collaboration、context retrieval、console 统一入口等既有契约必须守住。
- training 流水线继续作为 deferred operational work。
- edge 侧优先完成能就地完成的分析；central 不重跑边缘检测，只消费结构化情报并做横向关联。

## 回归验证

```bash
./scripts/test.sh
```

## 红线提醒

- 禁止原始 pcap/payload/完整 packet window 上云。
- 每个 Edge 必须可独立检测、独立查询、独立上报。
- central 自动研判只能消费结构化情报，不阻塞 edge 本地闭环。
- console 是唯一统一控制台入口。
