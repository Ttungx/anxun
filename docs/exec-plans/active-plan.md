---
name: active-plan
description: 当前执行计划（回顾已完成的 central-edge-model-service 迁移，进入运行时稳定性加固阶段）
type: project
status: active
---

# 探微 (Tanwei) - 当前执行计划

## 状态：进入 Runtime Stability Hardening 阶段

Phase 1（Edge/Central 协作闭环第一阶段）已于 `2026-04-13` 完成归档，覆盖 `WP-1` 至 `WP-7`。

Phase 2（Multi-Edge Collaboration & Ops）已于 `2026-04-15` 完成归档，覆盖 `WP-8` 至 `WP-11`。

Dependency-Slimming（依赖瘦身与交付修复）已于 `2026-04-15` 完成，覆盖已退役旧 edge 运行时的可复现构建与 console httpx 回退行为修复。

Container-Slimming（容器构建优化）已于 `2026-04-16` 完成，覆盖镜像源配置优化。

Central Edge Model Service vLLM Migration 已于 `2026-04-17` 完成，edge 分类运行时已从 `llm-service + llama.cpp + GGUF` 切换为 `central-edge-model-service + vLLM + HuggingFace weights`。

## 当前进度：Runtime Stability Hardening

### 当前活跃执行

| Workstream | 状态 | 设计文档 | 实施计划 |
|-----------|------|---------|----------|
| Runtime Stability Hardening | 进行中 | `docs/superpowers/specs/2026-04-18-runtime-stability-hardening-design.md` | `docs/superpowers/plans/2026-04-18-runtime-stability-hardening-plan.md` |

本工作流目标：

- 补齐 `edge-agent` 模型客户端失败路径测试
- 加固 `central-edge-model-service` 代理层边界与错误映射
- 锁定运行契约与防回退测试
- 不新增新功能，仅在现有拓扑上提高稳定性、可预测性与测试完备度

### 已完成工作流

| Workstream | 状态 | 实现位置 |
|-----------|------|---------|
| A: Edge Classification Contract | 完成 | `edge-agent/app/classification_contract.py` |
| B: Edge Guardrail + Aggregation | 完成 | `edge-agent/app/classification_guardrails.py`, `edge-agent/app/incident_aggregator.py` |
| C: Multi-Edge Routing | 完成 | `console/backend/app/edge_routing.py` |
| D: Central/Console Presentation | 待实施 | - |

### 已移出当前执行集合的工作流

central / console presentation 旧文档已从 `docs/superpowers/` 当前执行集合移除。

当前处理原则：

- 已实现的 central incident 支持、console incident-first 渲染和比赛文档保留为代码与人读文档事实
- 如后续需要继续这一条线，基于重构后的 runtime 重新起草 spec / plan

## 已归档阶段

### Phase 1: Edge/Central 协作闭环第一阶段

归档文档：`docs/exec-plans/completed/2026-04-edge-central-collab-phase1.md`

核心成果：
- 命名迁移：`edge-test-console -> console`，`agent-loop -> edge-agent`
- 端云契约升级：`EventPackageIn` 成为案件协作主契约
- 协作闭环：event package 上报、case review loop、context retrieval、central-to-edge action dispatch

### Phase 2: Multi-Edge Collaboration & Ops

归档文档：`docs/exec-plans/completed/superpowers-plans/2026-04-14-phase2-plan-index.md`

核心成果：
- 多 Edge 拓扑与部署收口（WP-8）
- 多 Edge 验证与治理闭环（WP-9）
- central 跨 Edge 关联增强（WP-10）
- console 多 Edge 控制面增强（WP-11）

### Dependency-Slimming: 依赖瘦身与交付修复

归档文档：`docs/exec-plans/completed/2026-04-15-dependency-slimming-plan.md`

核心成果：
- 已退役旧 edge 运行时曾完成可复现构建：pinned artifact (`llama-server.tar.gz`) + SHA-256 校验
- console httpx 回退行为修复：`except httpx.RequestError` → `except httpx.HTTPError`，4xx/5xx 响应不再逃逸降级路径

### Central Edge Model Service vLLM Migration

归档文档：`docs/superpowers/specs/2026-04-17-central-edge-model-service-vllm-design.md`（已完成签署）

达成结果：
- 改用 vLLM 的 OpenAI-compatible 接口
- 直接使用 HuggingFace 完整权重，不再依赖 `GGUF`
- 为未来 LoRA adapter 接入预留位置
- `llm-service-engineer` agent 已退役，改用 `central-edge-model-service-engineer`

### Historical / Superseded Training Route

旧的 `TrafficLLM -> GGUF -> llama.cpp` 训练与交付路线已退出当前 `docs/superpowers/` 的 active 执行集合。

当前主线结论：

- 已完成 `central-edge-model-service + vLLM + HuggingFace weights`
- 后续再决定是否以 adapter 训练方式重新引入专用模型

## 红线提醒

- 禁止原始 pcap/payload 上云
- 每个 Edge 必须可独立检测、独立查询、独立上报
- 全网综合研判必须手动触发
- console 是唯一统一控制台入口
- training 执行仍 deferred，但 correction record 和导出准备已进入架构事实

## Notes

Key concepts: **case** collaboration, evidence **retrieval**, **console** control plane, model **training** (deferred), **runtime stability hardening** (active).
