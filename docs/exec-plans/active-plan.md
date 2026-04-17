---
name: active-plan
description: 当前执行计划（Demo Classification Credibility 部分完成，下一阶段规划中）
type: project
status: in_progress
---

# 探微 (Tanwei) - 当前执行计划

## 状态：Demo Classification Credibility 部分完成

Phase 1（Edge/Central 协作闭环第一阶段）已于 `2026-04-13` 完成归档，覆盖 `WP-1` 至 `WP-7`。

Phase 2（Multi-Edge Collaboration & Ops）已于 `2026-04-15` 完成归档，覆盖 `WP-8` 至 `WP-11`。

Dependency-Slimming（依赖瘦身与交付修复）已于 `2026-04-15` 完成，覆盖 llm-service 可复现构建与 console httpx 回退行为修复。

Container-Slimming（容器构建优化）已于 `2026-04-16` 完成，覆盖镜像源配置优化。

## 当前进度：Demo Classification Credibility

### 已完成工作流

| Workstream | 状态 | 实现位置 |
|-----------|------|---------|
| A: Edge Classification Contract | 完成 | `edge-agent/app/classification_contract.py` |
| B: Edge Guardrail + Aggregation | 完成 | `edge-agent/app/classification_guardrails.py`, `edge-agent/app/incident_aggregator.py` |
| C: Multi-Edge Routing | 完成 | `console/backend/app/edge_routing.py` |
| D: Central/Console Presentation | 待实施 | - |

### 待完成工作流

**Workstream D: Central, Console, and Competition Presentation**

目标：让 `central-agent`、`console` 和 `docs/比赛文档` 一起讲述同一个可信的风险故事。

设计文档：`docs/superpowers/specs/2026-04-17-central-console-demo-presentation-design.md`

实施计划：`docs/superpowers/plans/2026-04-17-central-console-demo-presentation-plan.md`

核心任务：
- `central-agent` 的结果契约兼容（`incidents` 字段）
- `console` 的 incident-first 呈现
- `docs/比赛文档` 下的人读材料交付

## 下一阶段规划

### Central Edge Model Service vLLM Migration

将当前 edge 侧本地 `llm-service + llama.cpp + GGUF` 分类链路重构为中心部署的 `central-edge-model-service + vLLM`。

设计文档：`docs/superpowers/specs/2026-04-17-central-edge-model-service-vllm-design.md`

实施计划：`docs/superpowers/plans/2026-04-17-central-edge-model-service-vllm-plan.md`

目标：
- 改用 vLLM 的 OpenAI-compatible 接口
- 直接使用 HuggingFace 完整权重，不再依赖 `GGUF`
- 为未来 LoRA adapter 接入预留位置

### TrafficLLM Qwen Edge GGUF Training Pipeline

状态：待实施（长期规划）

设计文档：`docs/superpowers/specs/2026-04-09-trafficllm-qwen-edge-gguf-design.md`

目标：训练专用威胁分类模型，替换当前通用 Qwen 模型。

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
- llm-service 可复现构建：pinned artifact (`llama-server.tar.gz`) + SHA-256 校验，clean checkout 即可构建
- console httpx 回退行为修复：`except httpx.RequestError` → `except httpx.HTTPError`，4xx/5xx 响应不再逃逸降级路径

## 红线提醒

- 禁止原始 pcap/payload 上云
- 每个 Edge 必须可独立检测、独立查询、独立上报
- 全网综合研判必须手动触发
- console 是唯一统一控制台入口
- training 执行仍 deferred，但 correction record 和导出准备已进入架构事实

## Notes

Key concepts: **case** collaboration, evidence **retrieval**, **console** control plane, model **training** (deferred).
