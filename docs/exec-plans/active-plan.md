---
name: active-plan
description: 当前执行计划（Demo Classification Credibility 规划中）
type: project
status: pending
---

# 探微 (Tanwei) - 当前执行计划

## 状态：下一阶段规划中

Phase 1（Edge/Central 协作闭环第一阶段）已于 `2026-04-13` 完成归档，覆盖 `WP-1` 至 `WP-7`。

Phase 2（Multi-Edge Collaboration & Ops）已于 `2026-04-15` 完成归档，覆盖 `WP-8` 至 `WP-11`。

Dependency-Slimming（依赖瘦身与交付修复）已于 `2026-04-15` 完成，覆盖 llm-service 可复现构建与 console httpx 回退行为修复。

Container-Slimming（容器构建优化）已于 `2026-04-16` 完成，覆盖镜像源配置优化。

## 下一阶段规划

### Demo Classification Credibility（演示可信分类）

规划文档：
- 设计规范：`docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md`
- 实现计划：`docs/superpowers/plans/2026-04-16-demo-classification-credibility-plan.md`

目标：将当前"链路可跑但分类不可信"的检测结果升级为"首屏结论可信、可讲述、可演示"。

核心改动范围：
- `edge-agent/app/classification_contract.py` - 结构化 LLM 输出契约
- `edge-agent/app/classification_guardrails.py` - 最小 guardrail 策略
- `edge-agent/app/incident_aggregator.py` - 事件级聚合
- `console/backend/app/edge_routing.py` - 边缘路由与单 Edge 目标语义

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

规划文档：`docs/exec-plans/2026-04-15-dependency-slimming-acceptance-fix-plan.md`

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
