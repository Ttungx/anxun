---
name: ms03-edge-multipath-runtime
description: 把 Edge 硬级联迁移为保留证据的多路径检测闭环
type: milestone
status: validated
updated_at: 2026-08-13
---

# MS-03：Edge 多路径检测闭环

## 当前状态

[Research](../research/03-edge-multipath-runtime.md) 已 resolved。[Development Spec](../development/03-edge-multipath-runtime.md) 已批准 WP0。Observation ledger 已接入 SVM 阴/阳计数，生产 Event wire 未改。

## 可验证结果

规则/IOC、廉价评分、Novelty/OOD、行为聚合和已接入模型通过确定性 RoutePolicy 分配资源，融合为可审计 Event；单一 producer 不再拥有静默永久丢弃权。

## 依赖

- MS-00 的 Signal/Event、失败和评估契约；
- MS-02 的 task-scoped provider、不可裁决 Signal 与实测运行包络；
- MS-F0 的 runtime reliability 与 artifact 基础；
- 当前 Edge 本地闭环和证据缓存基线。

## 范围

- typed Signal、Risk Router、版本化 RoutePolicy 与独立审计采样；
- 过滤前 Behavior Aggregator、Novelty/OOD 和规则/IOC 信号；
- Signal Fusion、EdgeEventCandidate 与 EventPackageIn v1 compatibility adapter；
- 过载/故障降级、EvidenceRequest、shadow、canary、cutover 和 rollback。

## 非目标

- Router 不裁决安全事实，Fusion 不输出最终 Incident Classification；
- 不要求所有流量进入模型精判；
- 不把未精判、失败或弃权样本改写为 `Normal`。

## JIT Research 问题

- 五类 producer 的 score/calibration 与 admission 契约是什么？
- queue、审计采样、exploration 和资源预算如何由 bounded replay 定标？
- 过滤前行为窗口如何验证，Event v1 如何无损兼容？
- 哪些 capture/scenario 资产足以支持 shadow 与 cutover？

## 退出门

- 同输入 Scenario 对照证明相对硬级联获得覆盖或证据收益；
- provider 故障/过载可观察、可恢复且无伪 `Normal`；
- Central 不可用时本地检测、归档和延迟上报成立；
- raw-traffic、EvidenceRequest 和 Event 契约通过跨服务测试；
- 成本在预注册预算内，且可回滚到 MS-02/现有 Edge 基线。

## 风险与回滚

主要风险是路径组合爆炸、延迟失控和未校准信号被误用。RoutePolicy 必须版本化并可单独关闭 producer；保留 MS-02 旁路和原有 Edge 闭环作为两级回滚锚点。

## 激活约束

MS-02 已关闭。本阶段于 2026-08-13 激活。先做 bounded JIT Research 再写 Development Spec；旧多路径草案只作历史输入，不是实现授权。
