# Tanwei Agents Index

> Last synced: 2026-04-21  
> Scope: `console + edge-agent + central-agent` repository

## 1. 当前项目变更基线

- Phase 1/2 Edge/Central 协作已完成。
- `central-edge-model-service + vLLM + HuggingFace weights` 已上线，取代旧 llama.cpp + GGUF 运行时。
- Streaming Windowed Workflow + Strict Streaming Runtime 已完成（2026-04-20）。
- 所有已完成 workstream 归档见本地 `completed/` 目录（不纳入版本控制），摘要见 `docs/exec-plans/active-plan.md`。

## 2. 默认协作闭环

默认链路：

`lead-agent -> specialist -> evaluator-agent -> doc-gardener`

执行规则：

- 跨服务任务先进入 `lead-agent` 拆解。
- 方案不稳或需求发散时，先走 `brainstorm-architect`。
- 所有实现变更必须经过 `evaluator-agent` 独立验收。
- 行为/契约/计划变化必须进入 `doc-gardener` 做知识同步。

## 3. Agent 路由总表

| Agent | 主要 ownership | 明确不 owning |
| --- | --- | --- |
| `lead-agent` | 跨服务拆解、路由、验收口径、harness 治理 | 具体领域实现细节 |
| `brainstorm-architect` | 方案探索、优化扫描、问题重构 | 直接落地实现 |
| `edge-agent-engineer` | `edge-agent/` 编排、上报契约 | `central-agent/` 研判内部、`console/` 展示层 |
| `central-agent-engineer` | `central-agent/` 归档、案件 review loop | `edge-agent/` 检测内部 |
| `console-developer` | `console/` 管理员流与展示面 | 检测/研判内部推理实现 |
| `svm-filter-engineer` | `svm-filter-service/` 在线推理 | 离线训练策略 |
| `central-edge-model-service-engineer` | `central-edge-model-service/` vLLM 共享分类服务 | 业务编排 ownership |
| `detection-ml-engineer` | SVM 离线训练、特征工程 | 在线 runtime serving |
| `traffic-security-analyst` | 流量语义判定、威胁标签解释 | 直接生产代码改动 |
| `data-scientist` | 实验设计、统计比较 | 运行时部署/路由 ownership |
| `docker-expert` | Dockerfile/compose/部署 wiring | 业务逻辑实现 |
| `evaluator-agent` | 独立验收与证据审查 | 验收阶段改实现 |
| `doc-gardener` | 文档、计划、harness 一致性治理 | 脱离代码现实的架构发明 |
| `competition-doc-generator` | 竞赛文档生成 | 生产代码实现 |
| `llm-service-engineer` | **[已退役]** 原 `llm-service/` 运行时 | - |

## 4. 维护触发条件

发生以下任一变化时，必须同步更新本文件：

1. 新增/删除 agent，或 ownership 调整。
2. 服务拓扑、契约边界、默认工作流变化。

同步时至少交叉检查：

- `CLAUDE.md`
- `docs/references/agent-harness.md`
- `docs/design-docs/core-beliefs.md`
- `docs/exec-plans/active-plan.md`
