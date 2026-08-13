---
name: active-plan
description: 探微 MS-07 选择性多 Agent 入口
type: pointer
status: active
updated_at: 2026-08-13
---

# 当前执行计划

MS-00～MS-06 已关闭（MS-03 cutover=TD-031；MS-04 状态机=TD-032；MS-05 Graph=TD-033；MS-06 pi-agent-core=TD-034）。[MS-07](roadmaps/07-selective-multi-agent.md) 是唯一 active Milestone。

## 当前门

- 默认单 Investigator；不得设置覆盖所有 Case 的全局多 Agent 开关。
- 未通过 Delegation Gate 不得创建 sub-agent。
- 不共享完整对话，不靠多数投票解决事实冲突。
- 不在 Edge 热路径引入认知型多 Agent。

## 下一步

WP0：默认拒绝的 Delegation Gate（纯函数，默认 deny），不创建 sub-agent，不改 runner 生产路径。
