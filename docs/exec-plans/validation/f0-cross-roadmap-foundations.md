---
name: msf0-cross-roadmap-foundations-validation
description: MS-F0 四个前置基础开发包的待执行验证记录
type: validation
status: pending
updated_at: 2026-08-10
---

# MS-F0 Validation：跨 Roadmap 前置基础工程

## 状态

实现尚未开始。本文只预注册证据结构和命令，不包含通过声明。

## Snapshot

- baseline revision：`655eb133b863335f350023096558c5d6c704cf65`；
- observed_at：2026-08-10；
- baseline worktree：包含 MS-00/MS-01/MS-02 和部署/训练文档的既有未提交变化；实现 agent 必须保存新的 before/after status；
- GPU、Docker、真实 pcap、真实 LLM：本 Milestone 不要求。

## Package Results

| 包 | status | commands | evidence | rollback |
|---|---|---|---|---|
| FND-01 | completed | 1 only-pending test, scheduler conservation, queue_depth, boundary provenance, provider failure observation | 9 edge-agent targeted tests + 4 pipeline tests | rollback to legacy counters |
| FND-02 | completed | 3 human-review tests, batch resolve, llm egress, runner session checkpoint | 5 central-agent targeted tests | rollback to legacy store methods |
| FND-03 | pending | — | — | — |
| FND-04 | pending | — | — | — |

## 预注册场景

- only-pending 与 mixed queue 数量守恒；
- short-flow/SVM-negative/boundary-recall 计数和 provenance；
- current provider failure 与 Central unavailable 行为不回归；
- HTTP、batch、runner/tool 走同一兼容 DomainCommand；
- Resolution Policy dry-run 零写入；Session checkpoint/recovery；
- egress 非法 key/size/content 被拒绝且不发网络请求；
- Context shadow 与 legacy CaseViewBundle 对照、裁剪/遗漏记录；
- deterministic Case Eval 同 fixture 可重放；
- artifact canonical hash 稳定，tamper/path traversal/missing parent/overwrite 被拒绝。

## 必跑命令

见 [父 Development Spec](../development/f0-cross-roadmap-foundations.md)“共享测试与证据”。实现时在此逐条填写 command、exit、duration、revision、失败和 omitted checks。

## 证据上限

本 Milestone 最多证明 Contract、Mechanics-Only 和 deterministic scenario mechanics；没有模型/GPU/现场 shadow 时，不声明模型效果、Agent 净收益、Graph 收益或持续学习收益。

## Current Truth 与回滚

验证前不得把目标描述为当前行为。通过后逐项记录晋升文件；回滚必须证明 legacy pipeline、Case API、CaseViewBundle 和离线 artifact 关闭路径仍可用。

