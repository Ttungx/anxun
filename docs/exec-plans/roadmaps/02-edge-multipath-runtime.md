---
name: ms02-edge-multipath-runtime
description: 把 Edge 硬级联迁移为保留证据的多路径检测闭环
type: milestone
status: planned
updated_at: 2026-08-10
---

# MS-02：Edge 多路径检测闭环

## 前瞻规划状态

[Research Artifact](../research/02-edge-multipath-runtime.md)已完成，[Development Spec](../development/02-edge-multipath-runtime.md)为 `draft`。本 Roadmap 仍为 `planned`。[MS-F0](f0-cross-roadmap-foundations.md)只获准修复 pending 缺陷、补可靠性/观测和公共基础；完整 Risk Router、Signal/Fusion、降级队列、模型接入和 cutover 仍等待 MS-01 accepted ModelPackage、实测运行包络和本 Spec 批准。

## 可验证结果

Edge 不再让 SVM 或单一模型拥有静默永久丢弃权；规则/IOC、廉价评分、Novelty/OOD、行为聚合和合格 ModelPackage 精判通过确定性 RoutePolicy 分配资源，融合为可审计 Event。

## 依赖

- MS-00 的 Signal/Event、失败和评估契约；
- MS-01 的受限 ModelPrediction 与可回滚 ModelPackage；
- MS-F0 的 runtime reliability 与 artifact 基础（FND-01/FND-04）；
- 当前 Edge 本地闭环和证据缓存基线。

## 范围

- 类型化 Signal、producer-specific score 与 calibration reference；
- Risk Router、版本化 RoutePolicy 和独立审计采样；
- 过滤前 Behavior Aggregator、Novelty/OOD 与规则/IOC 信号；
- 保留来源、分歧和不确定性的 Signal Fusion；
- edge `Incident` 到 `Event` 的兼容迁移；
- 模型、provider、Central、资源过载和超时的显式降级；
- 类型化 EvidenceRequest 与 Edge 的资源、隐私、TTL 和拒绝权。

## 非目标

- Risk Router 不裁决安全事实，不与 Central Policy Engine 合并；
- Signal Fusion 不输出最终 Incident Classification；
- 不要求所有流量都进入高成本模型精判；
- 不为提高吞吐把未精判样本改写为 `Normal`。

## JIT Research 问题

- 当前硬过滤的假阴性路径和可恢复采样点在哪里？
- 五类 producer 的最小 Signal 契约与分数语义是什么？
- RoutePolicy 的资源预算、优先级、采样和过载策略如何验证？
- 行为窗口和实体聚合如何避免只覆盖精判后流量？
- Event 迁移怎样兼容现有 Central、Console 和历史数据？

## 退出门

- System Scenario 对照显示相对硬级联获得明确覆盖或证据收益；
- 审计采样可估计被低成本路径遗漏的风险；
- 任一 provider 故障或过载时状态可观察、可恢复且无伪 `Normal`；
- Central 不可用时本地检测、归档和延迟上报成立；
- raw-traffic 边界、EvidenceRequest 和 Event 契约通过跨服务测试；
- 新增资源成本在已声明预算内，且可回滚到上一 Edge 基线。

## 风险与回滚

主要风险是路径组合爆炸和延迟失控。RoutePolicy 必须可版本化、可解释、可禁用单个 provider；保留 MS-01 模型路径和现有稳定闭环作为回滚锚点。

## 晋升位置

通过后更新 Edge 架构、Event/Signal/EvidenceRequest 契约、验证和部署文档；旧 `Incident` 术语只保留兼容说明。
