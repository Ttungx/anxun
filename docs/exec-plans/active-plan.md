---
name: active-plan
description: 当前执行计划（项目深度优化进行中）
type: project
status: active
updated_at: 2026-06-18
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

### 进行中

| Workstream | 目标 |
|-----------|------|
| edge-agent 架构拆分 | main.py 1670 行 → 按职责拆分为 detection_pipeline / task_manager / svm_client / api_routes |
| central-agent 工具调用型重构 | 从「带单次 LLM 的 CRUD」重构为「工具调用型 agent」：`CentralAgentRunner`（agent loop）+ 8 工具 + IntentRouter。`/chat`、`/network/analyze`、`/edges/{id}/analyze` 已委托 Runner；`/review` 仍走 legacy review_loop，待删除 legacy 后迁移。详见 `docs/superpowers/plans/2026-06-21-central-agent-rebuild.md` |
| Harness 机制化落地 | 把架构边界、禁止依赖、文档同步从文档变为可执行契约测试 |

### Deferred（暂不动）

- LLM adapter 训练（纳入计划但不实际更改）
- ~~langgraph 运行时去留~~ → 已决定删除（Task 17，含 legacy `review_loop`/`review_runtime`/`workflows/`，并迁移 `/review` 到 Runner adjudicate intent）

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
