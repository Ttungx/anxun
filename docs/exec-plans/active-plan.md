---
name: active-plan
description: 探微 MS-03 Edge 多路径检测闭环入口
type: pointer
status: active
updated_at: 2026-08-13
---

# 当前执行计划

MS-00、MS-F0、MS-01、MS-02 已关闭。MS-02 旁路接入证据见 [Validation](validation/02-edge-model-runtime-integration.md)。

[MS-03](roadmaps/03-edge-multipath-runtime.md) 是唯一 active Milestone。先做 bounded JIT Research，再写 Development Spec；旧多路径草案只作历史输入。

## 当前门

- 不把未校准 SEQ_CLS softmax 当成生产置信度。
- EventPackageIn v1 与 raw-traffic 边界保持不变。
- 单一 producer 不得静默永久丢弃观察。
- 未精判、故障或过载不得改写成 `Normal`。

## 下一步

WP0 补完 short_flow / provider_failed / conservation 快照。下一增量才是 Behavior 前移（shadow）。不把 SEQ_CLS 分数当生产置信度。
