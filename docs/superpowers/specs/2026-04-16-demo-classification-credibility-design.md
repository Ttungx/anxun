---
name: demo-classification-credibility-master-design
description: 探微”演示可信”工作的总控设计文档，负责拆分并编排多 agent 并行工作流
type: project
status: partially_implemented
updated_at: 2026-04-18
implementation_notes: |
  Workstream A (classification contract) - COMPLETED (archived to completed/specs/)
  Workstream B (guardrail + aggregation) - COMPLETED (archived to completed/specs/)
  Workstream C (multi-edge routing) - COMPLETED (archived to completed/specs/)
  Workstream D (central/console presentation) - IN_PROGRESS (比赛文档已创建，incident-first 渲染已实现)
---

# Demo Classification Credibility Master Design

## Goal

将探微当前“链路能跑通但结果不够可信”的状态，拆解成一组适合多 agent 并行推进的工作流，并最终交付一个“首屏结论可信、架构语义清晰、比赛可讲述”的演示系统。

## Why This Document Was Split

原始设计已经覆盖了分类契约、guardrail、incident 聚合、多 edge 测试入口、central/console 展示与比赛文档，但这些内容同时落在一份 spec 和一份 plan 里，对单 agent 顺序执行是够用的，对多 agent 并行协作则不够友好：

- agent 必须反复在同一大文档里定位自己的边界
- 不同工作流的依赖关系不够显式
- review 时不容易判断“哪条线已经可以单独开工”
- 合流时容易把运行时、展示层和文档包装混在一起

因此，本轮文档体系调整为：

- 1 份总控 design
- 1 份总控 plan
- 4 份子 design
- 4 份子 plan

## Workstream Overview

### Workstream A: Edge Classification Contract (COMPLETED)

目标是把 edge 侧 LLM 分类从自由文本解析切换到严格结构化契约。

- 子 design: [completed/specs/2026-04-17-edge-classification-contract-design.md](../completed/specs/2026-04-17-edge-classification-contract-design.md)
- 子 plan: [completed/plans/2026-04-17-edge-classification-contract-plan.md](../completed/plans/2026-04-17-edge-classification-contract-plan.md)

这一条线负责：

- prompt 收紧为 JSON-only 输出
- 严格解析、标签白名单、非法输出降级
- 为后续 guardrail 和 incident 聚合提供稳定输入

### Workstream B: Edge Guardrail and Aggregation (COMPLETED)

目标是在 edge 侧新增”保守兜底 + 事件聚合”能力，把逐流噪声结果变成少量可信 incident。

- 子 design: [completed/specs/2026-04-17-edge-guardrail-aggregation-design.md](../completed/specs/2026-04-17-edge-guardrail-aggregation-design.md)
- 子 plan: [completed/plans/2026-04-17-edge-guardrail-aggregation-plan.md](../completed/plans/2026-04-17-edge-guardrail-aggregation-plan.md)

这一条线负责：

- guardrail 拦截离谱的 `Normal`
- threat -> incident 聚合
- edge report payload 中的 `incidents` 与最终标签字段

### Workstream C: Multi-Edge Routing (COMPLETED)

目标是把测试入口的语义修正成”默认定向到单 edge，只有显式广播时才多 edge fan-out”。

- 子 design: [completed/specs/2026-04-17-multi-edge-routing-design.md](../completed/specs/2026-04-17-multi-edge-routing-design.md)
- 子 plan: [completed/plans/2026-04-17-multi-edge-routing-plan.md](../completed/plans/2026-04-17-multi-edge-routing-plan.md)

这一条线负责：

- console backend 的目标 edge 解析
- console frontend 的 edge 选择和 broadcast 开关
- 单 edge 检测与广播对比模式的接口语义

### Workstream D: Central, Console, and Competition Presentation (IN_PROGRESS)

目标是让 central / console 消费统一的可信结果，并同时交付人读的比赛文档。

- 子 design: [2026-04-17-central-console-demo-presentation-design.md](./2026-04-17-central-console-demo-presentation-design.md)
- 子 plan: [../plans/2026-04-17-central-console-demo-presentation-plan.md](../plans/2026-04-17-central-console-demo-presentation-plan.md)

这一条线负责：

- `central-agent` 的结果契约兼容
- `console` 的 incident-first 呈现
- `docs/比赛文档` 下的人读项目说明文档

## Dependency Rules

四条线不是完全独立的，但可以按以下方式并行：

- A 和 C 可以立即并行开工
- B 依赖 A 输出的稳定分类字段命名
- D 依赖 B 的 `incidents` 与最终标签契约、依赖 C 的上传入口语义

推荐的并行顺序为：

1. Agent A 先做 Workstream A
2. Agent B 同时做 Workstream C
3. Agent C 在 A 契约稳定后做 Workstream B
4. Agent D 在 B/C 边界稳定后做 Workstream D

## Boundary Rules

为避免多 agent 冲突，执行时遵守以下边界：

- Workstream A 不修改 central / console 展示层
- Workstream B 不改上传路由语义
- Workstream C 不直接定义 threat/incident 结果结构
- Workstream D 不回头重写 edge 分类与 guardrail 逻辑

如果某一条线需要变更别的工作流的接口，先修改对应子 design，再通知相关 agent 以 design 为准更新 plan。

## Global Acceptance Criteria

整个“演示可信”项目的统一验收标准仍然保持不变：

1. `永恒之蓝.pcapng` 首屏主结论不能再是 `Normal`
2. 控制台首屏默认展示少量 incident，而不是直接铺满 threat
3. `central-agent` 和 `console` 对同一 edge 的主风险结论保持一致
4. 普通测试上传默认只能命中一个被选中的 edge
5. 多 edge fan-out 只能在显式启用广播模式时发生
6. `docs/比赛文档` 中存在独立的人读说明，不混入 agent spec/plan 元数据

## Document Index

### Master Docs

- Design: [2026-04-16-demo-classification-credibility-design.md](./2026-04-16-demo-classification-credibility-design.md)
- Plan: [../plans/2026-04-16-demo-classification-credibility-plan.md](../plans/2026-04-16-demo-classification-credibility-plan.md)

### Child Designs (Completed - archived to completed/specs/)

- [2026-04-17-edge-classification-contract-design.md](../completed/specs/2026-04-17-edge-classification-contract-design.md) - COMPLETED
- [2026-04-17-edge-guardrail-aggregation-design.md](../completed/specs/2026-04-17-edge-guardrail-aggregation-design.md) - COMPLETED
- [2026-04-17-multi-edge-routing-design.md](../completed/specs/2026-04-17-multi-edge-routing-design.md) - COMPLETED

### Child Designs (Active)

- [2026-04-17-central-console-demo-presentation-design.md](./2026-04-17-central-console-demo-presentation-design.md) - IN_PROGRESS

### Child Plans (Completed - archived to completed/plans/)

- [2026-04-17-edge-classification-contract-plan.md](../completed/plans/2026-04-17-edge-classification-contract-plan.md) - COMPLETED
- [2026-04-17-edge-guardrail-aggregation-plan.md](../completed/plans/2026-04-17-edge-guardrail-aggregation-plan.md) - COMPLETED
- [2026-04-17-multi-edge-routing-plan.md](../completed/plans/2026-04-17-multi-edge-routing-plan.md) - COMPLETED

### Child Plans (Active)

- [2026-04-17-central-console-demo-presentation-plan.md](../plans/2026-04-17-central-console-demo-presentation-plan.md) - IN_PROGRESS

## Follow-Through

后续调度应以总控文档作为入口，但具体执行、review 和 agent 分发都应以下游子文档为主，不再回到单体大文档中混合推进。
