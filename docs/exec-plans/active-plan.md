---
name: active-plan
description: 当前执行计划（所有已知 workstream 已完成，等待新任务）
type: project
status: idle
updated_at: 2026-04-22
---

# 探微 (Tanwei) - 当前执行计划

## 状态：空闲

所有已知常规 workstream 已完成。当前如有按 spec/plan 执行的临时任务，优先查看 `docs/superpowers/`；长期沉淀内容仍以 `exec-plans/` 和常规参考文档为准。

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

## 红线提醒

- 禁止原始 pcap/payload 上云
- 每个 Edge 必须可独立检测、独立查询、独立上报
- 全网综合研判必须手动触发
- console 是唯一统一控制台入口

## Key Concepts

**case** collaboration, evidence **retrieval**, **console** control plane, model **training** (deferred), **runtime stability** (completed).
