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

## 下一步

WP0：默认关闭的 shadow investigation 脚手架，复用现有 runner / JIT pull，不引入 pi-agent-core。
