# Superpowers Docs Index

当前 `docs/superpowers/` 按"是否应继续作为执行入口"区分为三类：

## Current Execution Entry Points

当前应直接用于实现执行的文档：

*(暂无活跃执行文档)*

## Completed

已完成并归档：

### Runtime Stability Hardening（已完成）

- Design: `docs/superpowers/completed/specs/2026-04-18-runtime-stability-hardening-design.md`
- Plan: `docs/superpowers/completed/plans/2026-04-18-runtime-stability-hardening-plan.md`

这组文档负责加固 `edge-agent -> central-edge-model-service` 链路的稳定性、失败路径处理与防回退测试。

### Central Edge Model Service vLLM Migration（已完成）

- Design: `docs/superpowers/completed/specs/2026-04-17-central-edge-model-service-vllm-design.md`
- Plan: `docs/superpowers/completed/plans/2026-04-17-central-edge-model-service-vllm-plan.md`

这组文档负责把 edge 分类运行时从 `llm-service + llama.cpp + GGUF` 切换到 `central-edge-model-service + vLLM + HuggingFace weights`。

### Edge Classification Contract（已完成）

- Design: `docs/superpowers/completed/specs/2026-04-17-edge-classification-contract-design.md`
- Plan: `docs/superpowers/completed/plans/2026-04-17-edge-classification-contract-plan.md`

### Edge Guardrail Aggregation（已完成）

- Design: `docs/superpowers/completed/specs/2026-04-17-edge-guardrail-aggregation-design.md`
- Plan: `docs/superpowers/completed/plans/2026-04-17-edge-guardrail-aggregation-plan.md`

### Multi-Edge Routing（已完成）

- Design: `docs/superpowers/completed/specs/2026-04-17-multi-edge-routing-design.md`
- Plan: `docs/superpowers/completed/plans/2026-04-17-multi-edge-routing-plan.md`

## Removed / Superseded

旧的 `TrafficLLM -> GGUF -> llama.cpp` 训练与交付路线不再作为当前执行入口。当前主线已经切换到中心部署的 `vLLM + HuggingFace weights` 运行时。

此前的 demo 总控文档和 central/console presentation 文档也已从 `docs/superpowers/` 当前执行集合中移除；如后续需要继续这条线，应基于重构后的运行时重新起草 spec/plan。
