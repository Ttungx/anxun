---
name: active-plan
description: 探微 MS-04 Central Domain / Policy Kernel 入口
type: pointer
status: active
updated_at: 2026-08-13
---

# 当前执行计划

MS-00、MS-F0、MS-01、MS-02 已关闭。MS-03 以脚手架验证关闭，cutover 未晋升，见 [Validation](validation/03-edge-multipath-runtime.md) 与 TD-031。

[MS-04](roadmaps/04-central-domain-kernel.md) 是唯一 active Milestone。F0 DomainCommand / Policy dry-run / audit seam 是起点。

## 当前门

- 一个事实写入真源；Policy 默认不阻断现网路径，除非显式 enforce。
- Agent/LLM 不能直接写权威 Case 状态。
- 出境仍走现有 deny-list。

## 下一步

WP0 Policy enforce 已落地：默认关闭；开启后 deny 不写 Case。HTTP/agent 检查 `DomainResult.ok`。下一步补 Validation 后进入 MS-05。
