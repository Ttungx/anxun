---
name: active-plan
description: 探微当前 Roadmap 评审入口与下一步
type: pointer
status: active
updated_at: 2026-08-05
---

# 当前执行计划

## 当前阶段

docs-harness 入口与 MS-00 实现已完成；[Master Roadmap](master-roadmap.md)已获用户确认并转为 `active`；[MS-00](roadmaps/00-contract-evidence-baseline.md)是唯一 active Milestone。[Research Artifact](research/00-contract-evidence-baseline.md)已收敛，[Development Spec](development/00-contract-evidence-baseline.md)已转为 `implemented`，[Validation](validation/00-contract-evidence-baseline.md)为 `partial`。当前执行严格限于 MS-00 WP0-WP5；不授权 MS-01 之后能力。

Current Truth 仍位于 `docs/product`、`docs/architecture`、`docs/contracts` 和 `docs/operations`。目标决策见 [architecture-deep-review.md](architecture-deep-review.md)，不得把目标状态误读为当前实现。

## 当前工作

1. 保留 WP0-WP5 实现、证据 registry、SS0-A/SS0-B、egress guard、`ack_at` 修复和 Current Truth。
2. 处理 Validation 中既有 harness/Compose 阻断并重跑全量入口。
3. 只有退出门与 Validation 通过才可把 MS-00 转为 `validated`，不得激活 MS-01。

## 完成门

- Development Spec 已明确当前基线、目标行为、兼容、失败、安全、验证和回滚，并处于 `implemented`；
- SS0-A/SS0-B 不依赖 GPU、Docker 或外部 LLM，且不冒充模型效果证据；
- Event 粒度、Signal、目标 Case/Incident/Policy/Outcome 未被提前冻结；
- 实现严格限于 MS-00 WP0-WP5，未启动 MS-01 之后能力。

## 明确不做

- 不在 Roadmap 前启动 7/8B、Risk Router、pi kernel 或领域契约重构；
- 不把比赛文档、`.zread` 快照或旧 active plan 当工程真源；
- 不启用运行时自动 training；持续学习仍是 deferred future scope。

## 验证证据

- `python -m pytest tests/test_harness_contracts.py -q`：32 passed；harness 已改为断言 `CLAUDE.md` 默认不存在；
- `python -m pytest services/central-agent/tests/test_contract_governance.py -q`：19 passed；
- `python -m pytest tests/system_scenarios/test_ms00_baseline.py -q`：1 passed；
- `git diff --check`：exit 0，仅有 `scripts/test.ps1` 的 LF→CRLF 提示；
- 受影响服务：central-agent 295、edge-agent 202、SVM 32、console backend 72、central-edge model service 24 passed；frontend 140 tests/24 files 和 build 通过；
- `.\scripts\test.ps1`：exit 1；SS0 通过，根测试 121 passed、1 failed，唯一失败为既有 `TD-020`。

上述结果已绑定当前 Validation 的 revision/worktree；模型评估、Docker 场景、真实 External LLM 和 SS0-C 仍未运行。

## 下一步

MS-00 实现已完成。下一步只能解决 Validation 中已登记阻断并重跑验证；Validation 通过后才更新 Current Truth、债务和 Milestone 状态为关闭。本文件始终只做当前工作指针，不与 active Milestone 争夺状态。
