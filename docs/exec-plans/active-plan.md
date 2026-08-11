---
name: active-plan
description: 探微 MS-F0 四个跨 Roadmap 前置基础开发包实施入口
type: pointer
status: active
updated_at: 2026-08-11
---

# 当前执行计划

## 当前阶段

docs-harness 与 [MS-00](roadmaps/00-contract-evidence-baseline.md) 已完成；[MS-00 Validation](validation/00-contract-evidence-baseline.md) 为 `passed`。

[MS-01](roadmaps/01-edge-model-baseline.md)因用户手动探索 ModelScope A10 环境、仓库尚缺实际 preflight 与 approval blocker 事实，转为 `blocked`；它没有完成或被替代。

[MS-F0](roadmaps/f0-cross-roadmap-foundations.md)是唯一 active Milestone；[Research](research/f0-cross-roadmap-foundations.md)为 `resolved`，[Development Spec](development/f0-cross-roadmap-foundations.md)为 `approved`，[Validation](validation/f0-cross-roadmap-foundations.md)为 `passed`。

Current Truth 仍位于 `docs/product`、`docs/architecture`、`docs/contracts` 和 `docs/operations`。目标决策见 [architecture-deep-review.md](architecture-deep-review.md)，不得把目标状态误读为当前实现。

## 当前工作

1. ~~实施 [FND-01 Runtime Reliability](development/f0-runtime-reliability.md)~~ — **completed**。
2. ~~实施 [FND-02 Central Domain Foundation](development/f1-central-domain-foundation.md)~~ — **completed**（含 SS0-B egress re-export 补齐）。
3. ~~实施 [FND-03 Context and Evaluation Foundation](development/f2-context-evaluation-foundation.md)~~ — **completed**（payload 结构化容器策略对齐）。
4. ~~实施 [FND-04 Artifact and Lineage Primitives](development/f3-artifact-lineage-primitives.md)~~ — **completed**。
5. ~~targeted validation + `scripts\test.ps1` 全量入口~~ — **passed**（2026-08-11）。

MS-F0 四包验证通过；遗留 dirty worktree 为验收修复（context_compiler/case_eval/llm_client），尚未提交。下一步可结合用户的 MS-01 A10 环境证据恢复 MS-01，或按 Master Roadmap 前移 MS-02。

用户可并行继续探索 MS-01 外部环境，但实现 agent 不接触训练、模型下载、GPU 或 adapter。

## 完成门

- pending-only/mixed queue 无静默遗漏，window/flow 计数可守恒；
- Central 写路径有兼容 command seam，Session/Policy dry-run/audit/egress 可机械验证；
- Context shadow 只读、可关闭、引用/裁剪/预算可审计，Case Eval mechanics 可重放；
- artifact manifest/hash/path/lineage verifier 可重放且不拥有 promotion 权限；
- legacy Event/API/CaseViewBundle/current runner 和本地闭环保持；
- targeted/full Validation 与 rollback 通过。

## 明确不做

- 不训练、下载、部署或启用 MiniCPM5-1B/adapter；
- 不实现完整 Risk Router/Signal Fusion、Domain cutover、Graph、pi、多 Agent 或学习闭环；
- 不把 MS-F0 mechanics 证据宣传为 MS-02～MS-07 产品能力通过；
- 不把比赛文档、`.zread` 快照或旧 active plan 当工程真源；
- 不启用运行时自动 training；持续学习仍是 deferred future scope。

## 历史基线证据

- 2026-08-09 `.\scripts\test.ps1`：exit 0；SS0 通过，root 122、central 295、edge 202、SVM 32、console backend 72、model service 24、frontend 140 和 build 全部通过；
- `python -m pytest tests/test_container_slimming_contracts.py -q`：19 passed；
- `python -m pytest tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py -q`：10 passed；
- 当前未运行 GPU、Docker、vLLM、真实 pcap 或真实 External LLM；没有产生模型效果证据。

上述结果是 2026-08-09 历史基线，绑定 revision `655eb133b863335f350023096558c5d6c704cf65` 与当时工作树；不得当成 MS-F0 当前通过证据。2026-08-11 重跑 `.\scripts\test.ps1` 全量通过（SS0-B egress 场景已由 FND-02 re-export 修复）；MS-F0 四包 Validation 关闭。MS-00 关闭不提升任何模型证据等级。

## 下一步

MS-F0 四包已完成并通过验证。结合用户提供的 A10 环境事实恢复 MS-01；若要提前切回 MS-02，必须先通过 Master Roadmap Decision Log 显式切换 active Milestone。
