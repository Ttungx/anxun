---
name: active-plan
description: 当前执行计划（P7 交付验收已收口，项目进入维护阶段）
type: project
status: completed
updated_at: 2026-05-12
---

# 探微 (Tanwei) - 当前执行计划

## 状态：项目已完成

端云协同多 Agent 升级计划已推进到 P7 交付验收阶段并成功收口。后续工作以缺陷修复和部署环境校准为主。

维护期仍需守住 case collaboration、context retrieval、console 统一入口等已完成契约；training 流水线继续作为 deferred operational work，不并入默认演示路径。

执行资料：

- API Reference: `docs/references/api_specs.md`
- Deployment Reference: `docs/references/deployment.md`

回归验证：

- `./scripts/test.sh`

## 最近完成

| Workstream | 完成日期 | 核心改动 |
|-----------|----------|----------|
| P7 Production Handoff Acceptance | 2026-05-10 | Demo Day Checklist 机械化、`p7_acceptance_check.py`、P7 handoff runbook、acceptance JSON 报告 |
| P6 Performance, Stability, Demo Polish | 2026-05-10 | 协同态势 readiness gate、central/console observability summary、`/metrics`、demo walkthrough、readiness checklist |
| P5 Correction and Training Feedback | 2026-05-10 | 人工 review、`correction_recorded`、correction 导出、adapter retrain wrapper、adapter toggle 文档 |
| P4 Scenario Runner and Demo Library | 2026-05-10 | `apt-lateral`、`evidence-thin`、`false-positive` 三套剧情与 scenario runner dry-run 校验 |
| P3 Agent Collaboration Cockpit | 2026-05-10 | case timeline、agent role、runtime metadata、decision trace、action ledger、correction summary |
| P2 Edge Action Implementation | 2026-05-05 | `edge-agent` context API 与 ObservationPolicy 动作真实生效，统一测试通过 |
| Streaming Windowed Workflow | 2026-04-20 | 六阶段执行模型、Post-SVM 窗口重组、有界深度分析调度器 |
| Runtime Stability Hardening | 2026-04-18 | 失败路径测试、代理层加固、契约测试 |
| Phase 2 Multi-Edge Collaboration | 2026-04-15 | WP-8 至 WP-11 多 Edge 拓扑、验证、关联、控制面 |
| Phase 1 Edge/Central Collaboration | 2026-04-13 | Event package 上报、case review loop、central-to-edge actions |

## 红线提醒

- 禁止原始 pcap/payload 上云
- 每个 Edge 必须可独立检测、独立查询、独立上报
- 全网综合研判必须手动触发
- console 是唯一统一控制台入口
