---
name: ms03-edge-multipath-runtime-development
description: MS-03 多路径检测闭环实现授权
type: development-spec
status: approved
updated_at: 2026-08-13
---

# MS-03 Development Spec：Edge 多路径检测闭环

本 Spec 由已 resolved 的 [Research](../research/03-edge-multipath-runtime.md) 约束。用户已授权按 MS-02→MS-08 持续推进。旧 [v1 草案](../archive/ms02/development-v1.md) 只作历史输入。

## 本阶段授权

先落实 Observation 记账与 typed Signal，不改变 EventPackageIn v1、不把 SEQ_CLS 分数当生产置信度、不 cutover。

## WP0（当前，补完中）

- 每个可评估 Observation 进入 ledger：short_flow / svm_negative / svm_positive / provider_failed。
- SVM 阴性留下 producer-specific Signal，`admission_eligible=false`，不改生产 Event。
- 守恒：observed = short + negative + positive + failed + still-open。守恒失败只记入 `meta.observation_ledger.conservation`，不让任务失败。
- 失败任务在 `stage_counters.observation_ledger` 保留快照。
- `normal_flows_dropped` 语义不变，只增加新计数。

## 后续 WP（未在本提交完成）

WP1 Behavior 前移；WP2 RoutePolicy；WP3 Fusion + v1 adapter；WP4 降级；WP5 shadow/canary。

## 不变量

Edge 本地闭环、raw 边界、无伪 Normal、SEQ_CLS 保持 shadow_only。
