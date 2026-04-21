---
name: active-plan
description: 当前执行计划（所有已知 workstream 已完成，等待新任务）
type: project
status: idle
updated_at: 2026-04-21
---

# 探微 (Tanwei) - 当前执行计划

## 状态：所有已知 Workstream 已完成

### 最近完成

**Streaming Windowed Workflow + Strict Streaming Runtime**（2026-04-20 完成，2026-04-21 归档）

核心改动已实现：
- `edge-agent` 六阶段执行模型：`packet_intake -> flow_sketch -> svm_prefilter -> windowed_reassembly -> deep_analysis -> archive_report`
- Post-SVM 混合窗口重组（`windowing.py`）与有界深度分析调度器（`deep_analysis_scheduler.py`）
- `console/backend` 生命周期感知：`stalled` 状态替代超时即失败、真实进度透传
- `console/frontend` 任务恢复与重连语义：刷新后自动恢复最近未完成任务
- 运行时驱动的进度展示：真实阶段进度与计数器取代固定映射值

归档文档：
- `docs/exec-plans/completed/superpowers-specs/2026-04-20-streaming-windowed-workflow-design.md`
- `docs/exec-plans/completed/superpowers-specs/2026-04-20-strict-streaming-runtime-and-task-recovery-design.md`
- `docs/exec-plans/completed/superpowers-plans/2026-04-20-streaming-windowed-workflow-plan.md`

**Console Single-Edge Workflow Reliability Repair**（2026-04-19 完成）

核心改动已实现：
- `console/backend` 移除硬编码 `edge2/edge3` 默认地址，`EDGE_URL_MAP` 默认仅含 `edge1`
- edge 不可达时任务明确失败，不再生成 mock result
- `/api/edges` 过滤为仅返回当前可路由 edge
- `edge-agent` 标签归一化：`Botnet -> Malware`、`C&C -> C2`、`Other -> Suspicious`

（注：原始设计/计划文档已在 commit 9ac48aa 中被移除，因为其功能已被 4-20 的更全面设计包含并取代）

---

## 已完成阶段

Phase 1（Edge/Central 协作闭环第一阶段）已于 `2026-04-13` 完成归档，覆盖 `WP-1` 至 `WP-7`。

Phase 2（Multi-Edge Collaboration & Ops）已于 `2026-04-15` 完成归档，覆盖 `WP-8` 至 `WP-11`。

Dependency-Slimming（依赖瘦身与交付修复）已于 `2026-04-15` 完成，覆盖已退役旧 edge 运行时的可复现构建与 console httpx 回退行为修复。

Container-Slimming（容器构建优化）已于 `2026-04-16` 完成，覆盖镜像源配置优化。

Central Edge Model Service vLLM Migration 已于 `2026-04-17` 完成，edge 分类运行时已从 `llm-service + llama.cpp + GGUF` 切换为 `central-edge-model-service + vLLM + HuggingFace weights`。

Runtime Stability Hardening 已于 `2026-04-18` 完成，覆盖 edge 模型客户端失败路径测试、central-edge-model-service 代理层边界加固、运行契约与防回退测试。

Console CPA-Inspired Mid Redesign 已于 `2026-04-18` 完成，console frontend 重构为三页明确分工（系统总览、检测工作台、威胁归档）。

## 已完成工作流

| Workstream | 状态 | 设计文档 | 实施计划 |
|-----------|------|---------|----------|
| A: Edge Classification Contract | 完成 | `docs/exec-plans/completed/superpowers-specs/2026-04-17-edge-classification-contract-design.md` | `docs/exec-plans/completed/superpowers-plans/2026-04-17-edge-classification-contract-plan.md` |
| B: Edge Guardrail + Aggregation | 完成 | `docs/exec-plans/completed/superpowers-specs/2026-04-17-edge-guardrail-aggregation-design.md` | `docs/exec-plans/completed/superpowers-plans/2026-04-17-edge-guardrail-aggregation-plan.md` |
| C: Multi-Edge Routing | 完成 | `docs/exec-plans/completed/superpowers-specs/2026-04-17-multi-edge-routing-design.md` | `docs/exec-plans/completed/superpowers-plans/2026-04-17-multi-edge-routing-plan.md` |
| D: Central/Console Presentation | 已归入比赛文档 | - | - |
| E: Single-Edge Workflow Reliability Repair | 完成（4-20 取代） | - | - |
| F: Streaming Windowed Workflow | 完成 | `docs/exec-plans/completed/superpowers-specs/2026-04-20-streaming-windowed-workflow-design.md` | `docs/exec-plans/completed/superpowers-plans/2026-04-20-streaming-windowed-workflow-plan.md` |
| G: Strict Streaming Runtime + Task Recovery | 完成 | `docs/exec-plans/completed/superpowers-specs/2026-04-20-strict-streaming-runtime-and-task-recovery-design.md` | - |

### 已移出当前执行集合的工作流

central / console presentation 旧文档已从 `docs/superpowers/` 当前执行集合移除。已实现的 central incident 支持、console incident-first 渲染保留为代码事实；比赛文档作为独立交付物维护。

`docs/superpowers/` 目录已于 2026-04-21 清理，所有已完成文档归档至 `docs/exec-plans/completed/superpowers-specs/` 和 `docs/exec-plans/completed/superpowers-plans/`。

### Console CPA-Inspired Mid Redesign

归档文档：`docs/exec-plans/completed/superpowers-specs/2026-04-18-console-cpa-inspired-mid-redesign-design.md`

达成结果：
- console frontend 重构为三页明确分工（系统总览、检测工作台、威胁归档）
- 采用 CPA 风格布局节奏和非 sticky 页头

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

归档文档：`docs/exec-plans/completed/superpowers-specs/2026-04-17-central-edge-model-service-vllm-design.md`

达成结果：
- 改用 vLLM 的 OpenAI-compatible 接口
- 直接使用 HuggingFace 完整权重，不再依赖 `GGUF`
- 为未来 LoRA adapter 接入预留位置
- `llm-service-engineer` agent 已退役，改用 `central-edge-model-service-engineer`

### Runtime Stability Hardening

归档文档：`docs/exec-plans/completed/superpowers-specs/2026-04-18-runtime-stability-hardening-design.md`

达成结果：
- `edge-agent` 模型客户端失败路径测试完备（缺失内容、非字符串内容、连接错误、超时等）
- `central-edge-model-service` 代理层边界加固（无效 JSON、上游超时、HTTP 错误映射）
- 运行契约与防回退测试（adapter 默认关闭、multi-edge 共享模型服务、central-agent 配置隔离）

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

Key concepts: **case** collaboration, evidence **retrieval**, **console** control plane, model **training** (deferred), **runtime stability hardening** (completed).
