---
name: active-plan
description: 探微 MS-06 Central Agentic Runtime 入口
type: pointer
status: active
updated_at: 2026-08-13
---

# 当前执行计划

MS-00～MS-05 已关闭（MS-03 cutover=TD-031；MS-04 状态机=TD-032；MS-05 Graph/runner JIT=TD-033）。[MS-06](roadmaps/06-central-agentic-runtime.md) 是唯一 active Milestone。

## 当前门

- Agent runtime 不拥有 Case、事实、Policy 或动作权限。
- 不替换 current runner，除非 Shadow 对照通过。
- 不引入 pi-agent-core，除非 JIT Research 证明净收益。
- 不把 JIT frame 偷偷塞进生产裁决载荷。

## 已完成（本 Milestone 内）

- WP0：`CENTRAL_AGENTIC_SHADOW_ENABLED` 默认关闭；开启时在 runner 终态附加 `shadow_eval`（JIT frame + mechanics）。
- WP1：同案 shadow_eval 写入 JSONL sidecar，可按 hash 对照；不写 timeline，不改 HTTP。

## 下一步

WP2：用账本做同案前后对照报告（仍默认关闭），不引入 pi-agent-core，不改 HTTP 契约。
