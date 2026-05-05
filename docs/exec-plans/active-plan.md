---
name: active-plan
description: 当前执行计划（P3 协同驾驶舱实施中）
type: project
status: active
updated_at: 2026-05-05
---

# 探微 (Tanwei) - 当前执行计划

## 状态：P3 协同驾驶舱实施中

当前工作流为 P3 Collaboration Cockpit：在现有 `console/frontend/src/components/CaseReviewPanel.tsx` 上扩展 case-level 协同驾驶舱，展示 case timeline、agent role、review runtime、decision trace、action ledger 和 correction summary。

执行资料：

- Spec: `docs/superpowers/specs/2026-05-05-p3-collaboration-cockpit-design.md`
- Plan: `docs/superpowers/plans/2026-05-05-p3-collaboration-cockpit-implementation-plan.md`

执行方式：按 plan 使用 subagent-driven development，保持 TDD RED/GREEN，每个任务完成后运行对应 frontend test；最终运行 `./scripts/test.sh`。

## 最近完成

| Workstream | 完成日期 | 核心改动 |
|-----------|----------|----------|
| Streaming Windowed Workflow | 2026-04-20 | 六阶段执行模型、Post-SVM 窗口重组、有界深度分析调度器 |
| Strict Streaming Runtime + Task Recovery | 2026-04-20 | 任务恢复、重连语义、运行时驱动进度展示 |
| Runtime Stability Hardening | 2026-04-18 | 失败路径测试、代理层加固、契约测试 |
| Console CPA-Inspired Redesign | 2026-04-18 | 三页结构、非 sticky 页头 |
| Central Edge Model Service vLLM Migration | 2026-04-17 | vLLM + HuggingFace weights 取代 llama.cpp + GGUF |
| Phase 2 Multi-Edge Collaboration | 2026-04-15 | WP-8 至 WP-11 多 Edge 拓扑、验证、关联、控制面 |
| Phase 1 Edge/Central Collaboration | 2026-04-13 | Event package 上报、case review loop、central-to-edge actions |
| P2 Edge Action Implementation | 2026-05-05 | `edge-agent` context API 与 ObservationPolicy 动作真实生效，统一测试通过 |

## 红线提醒

- 禁止原始 pcap/payload 上云
- 每个 Edge 必须可独立检测、独立查询、独立上报
- 全网综合研判必须手动触发
- console 是唯一统一控制台入口

## Key Concepts

**case** collaboration, evidence **retrieval**, **console** control plane, model **training** (deferred), **runtime stability** (completed).
