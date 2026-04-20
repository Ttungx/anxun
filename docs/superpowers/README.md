# Superpowers Docs Index

当前 `docs/superpowers/` 按"是否应继续作为执行入口"区分为两类。
归档位置统一为 `docs/exec-plans/completed/superpowers-plans/` 和 `docs/exec-plans/completed/superpowers-specs/`。

## Current Execution Entry Points

当前应直接用于实现执行的文档：

### Console Single-Edge Workflow Reliability Repair（活跃）

- Design: `docs/superpowers/specs/2026-04-19-console-single-edge-workflow-reliability-repair-design.md`
- Plan: `docs/superpowers/plans/2026-04-19-console-single-edge-workflow-reliability-repair-plan.md`

目标：修复 console 在单 edge 部署下的错误路由、mock 成功回退和标签漂移问题，恢复真实可验证的检测工作流。

## Completed

已完成并归档到 `docs/exec-plans/completed/superpowers-{plans,specs}/`：

### Console CPA-Insppired Mid Redesign（已完成 2026-04-18）

- Design: `docs/exec-plans/completed/superpowers-specs/2026-04-18-console-cpa-inspired-mid-redesign-design.md`
- Plan: `docs/exec-plans/completed/superpowers-plans/2026-04-18-console-cpa-inspired-mid-redesign-plan.md`

结果：console frontend 已重构为三页明确分工（系统总览、检测工作台、威胁归档），采用 CPA 风格布局节奏和非 sticky 页头，前端测试全部通过。

### Runtime Stability Hardening（已完成 2026-04-18）

- Design: `docs/exec-plans/completed/superpowers-specs/2026-04-18-runtime-stability-hardening-design.md`
- Plan: `docs/exec-plans/completed/superpowers-plans/2026-04-18-runtime-stability-hardening-plan.md`

结果：加固 `edge-agent -> central-edge-model-service` 链路的稳定性、失败路径处理与防回退测试，38 个测试全部通过。

### Central Edge Model Service vLLM Migration（已完成 2026-04-17）

- Design: `docs/exec-plans/completed/superpowers-specs/2026-04-17-central-edge-model-service-vllm-design.md`
- Plan: `docs/exec-plans/completed/superpowers-plans/2026-04-17-central-edge-model-service-vllm-plan.md`

结果：edge 分类运行时从 `llm-service + llama.cpp + GGUF` 切换到 `central-edge-model-service + vLLM + HuggingFace weights`。

### Edge Classification Contract（已完成 2026-04-17）

- Design: `docs/exec-plans/completed/superpowers-specs/2026-04-17-edge-classification-contract-design.md`
- Plan: `docs/exec-plans/completed/superpowers-plans/2026-04-17-edge-classification-contract-plan.md`

### Edge Guardrail Aggregation（已完成 2026-04-17）

- Design: `docs/exec-plans/completed/superpowers-specs/2026-04-17-edge-guardrail-aggregation-design.md`
- Plan: `docs/exec-plans/completed/superpowers-plans/2026-04-17-edge-guardrail-aggregation-plan.md`

### Multi-Edge Routing（已完成 2026-04-17）

- Design: `docs/exec-plans/completed/superpowers-specs/2026-04-17-multi-edge-routing-design.md`
- Plan: `docs/exec-plans/completed/superpowers-plans/2026-04-17-multi-edge-routing-plan.md`

## Removed / Superseded

旧的 `TrafficLLM -> GGUF -> llama.cpp` 训练与交付路线不再作为当前执行入口。当前主线已经切换到中心部署的 `vLLM + HuggingFace weights` 运行时。

此前的 demo 总控文档和 central/console presentation 文档也已从 `docs/superpowers/` 当前执行集合中移除；如后续需要继续这条线，应基于重构后的运行时重新起草 spec/plan。
