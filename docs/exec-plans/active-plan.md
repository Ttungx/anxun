---
name: active-plan
description: 当前执行计划（项目深度优化进行中）
type: project
status: active
updated_at: 2026-06-29
---

# 探微 (Tanwei) — 当前执行计划

## 状态：项目深度优化中

端云协同多 Agent 平台已完成 P0-P7 交付并收口。当前进入深度优化阶段，目标：清晰架构、层次分明、文档简洁高效。

### 已完成

| Workstream | 完成日期 | 核心改动 |
|-----------|----------|----------|
| SVM 特征统一 + RBF 重训 | 2026-06-18 | 统一特征提取器，异常召回率 63% → 93%，准确率 75% → 93% |
| SVM confidence 语义修复 | 2026-06-18 | 修复 abs(sigmoid) bug，guardrail 决策不再被污染 |
| 文档系统重构 | 2026-06-18 | 合并 core-beliefs/traffic-tokenization 入 architecture.md，精简 AGENTS.md 为路书 |
| central-agent 工具调用型重构 | 2026-06-21 | `/review` 已迁移到 `CentralAgentRunner` adjudicate intent；LangGraph runtime 已删除，Branch A 确定性快路径保留 |

### 进行中

| Workstream | 目标 |
|-----------|------|
| edge-agent 架构拆分 | 已抽出 `task_manager.py` / `api_routes.py`，下一步继续收口 detection_pipeline；`main.py` 保留兼容导出 |
| Harness 机制化落地 | 已把 edge-agent 模块边界与 context retrieval allowlist 纳入契约测试；继续补齐文档同步与跨服务边界检查 |

### 本轮增量（2026-06-29）

- `TaskStage` / `Task` / `TaskStatus` / `tasks` / 进度快照逻辑迁入 `services/edge-agent/app/task_manager.py`，`app.main` 继续兼容导出。
- status / result / context / action 的响应构造迁入 `services/edge-agent/app/api_routes.py`，FastAPI 路由仍在 `main.py` 注册。
- central-to-edge context retrieval 收口为 `summary_plus | evidence_plus | correlated_flows`，删除对 `raw_window` / `max_raw_window_seconds` 的上云契约暴露。
- `tests/test_harness_contracts.py` 增加 edge-agent 拆分边界与 context retrieval allowlist 回归检查。

### Deferred（暂不动）

- LLM adapter 训练（纳入计划但不实际更改）
- ~~langgraph 运行时去留~~ → 已删除（Task 17，删除 LangGraph workflows/runtime；`/review` 已迁移到 Runner adjudicate intent，Branch A 确定性快路径保留）

### 维护期守则

- case collaboration、context retrieval、console 统一入口等既有契约必须守住
- training 流水线继续作为 deferred operational work

## 回归验证

```bash
./scripts/test.sh
```

## 红线提醒

- 禁止原始 pcap/payload 上云
- 每个 Edge 必须可独立检测、独立查询、独立上报
- 全网综合研判必须手动触发
- console 是唯一统一控制台入口
