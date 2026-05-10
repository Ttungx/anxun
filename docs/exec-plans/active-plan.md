---
name: active-plan
description: 当前执行计划（P7 交付验收已收口）
type: project
status: completed
updated_at: 2026-05-10
---

# 探微 (Tanwei) - 当前执行计划

## 状态：P7 交付验收已收口

当前端云协同多 Agent 升级计划已推进到 P7 交付验收阶段：P6 协作能力与演示打磨已经完成，P7 将 Demo Day Checklist 机械化为可重复运行的 acceptance gate。后续工作应以缺陷修复、答辩演练和部署环境校准为主，不再在本计划内扩展新功能面。

执行资料：

- Master Plan: `/root/.windsurf/plans/agent-collab-end-cloud-upgrade-7c1678.md`
- Demo Walkthrough: `docs/demo/agent-collaboration-walkthrough.md`
- P6 Readiness Checklist: `docs/demo/p6-readiness-checklist.md`
- P7 Acceptance Runbook: `docs/demo/p7-acceptance-runbook.md`
- API Reference: `docs/references/api_specs.md`
- Deployment Reference: `docs/references/deployment.md`

收口验证：

- `python3 scripts/p6_readiness_check.py --scenario-iterations 5`
- `python3 scripts/p7_acceptance_check.py --scenario-iterations 5`
- `./scripts/test.sh`

## 最近完成

| Workstream | 完成日期 | 核心改动 |
|-----------|----------|----------|
| P7 Production Handoff Acceptance | 2026-05-10 | Demo Day Checklist 机械化、`p7_acceptance_check.py`、P7 handoff runbook、acceptance JSON 报告 |
| P6 Performance, Stability, Demo Polish | 2026-05-10 | scenario dry-run pressure gate、central/console observability summary、`/metrics`、demo walkthrough、readiness checklist |
| P5 Correction and Training Feedback | 2026-05-10 | 人工 review、`correction_recorded`、correction 导出、adapter retrain wrapper、adapter toggle 文档 |
| P4 Scenario Runner and Demo Library | 2026-05-10 | `apt-lateral`、`evidence-thin`、`false-positive` 三套剧情与 scenario runner dry-run 校验 |
| P3 Agent Collaboration Cockpit | 2026-05-10 | case timeline、agent role、runtime metadata、decision trace、action ledger、correction summary、P6 observability overview |
| P2 Edge Action Implementation | 2026-05-05 | `edge-agent` context API 与 ObservationPolicy 动作真实生效，统一测试通过 |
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
