---
name: ms01-edge-model-baseline
description: 建立 TrafficLLM-aligned MiniCPM5-1B Edge 模型与 ModelPackage 基线
type: milestone
status: active
updated_at: 2026-08-12
---

# MS-01：Edge MiniCPM5-1B 可信模型基线

## 当前状态

- MS-00 已通过 Validation；本 Milestone 于 2026-08-09 激活。
- 原 bounded JIT Research 与 [TrafficLLM Alignment Review](../research/01a-trafficllm-alignment-review.md) 均已 `resolved`；用户接受 R1，D-77 固定 Representation v2 与 group resplit 先于 A10。
- adapter 默认禁用；只有经验证 ModelPackage 可显式启用。
- 2026-08-11 用户确认 ModelScope A10 24GB 环境并授权本地最小训练验证后恢复；MS-F0 已关闭。
- G0 本地 harness smoke 已通过，但只证明旧链路 mechanics；初版 Spec 已被 [Development Spec v2](../development/01-edge-model-baseline-v2.md) 取代。V2 已 `approved`，当前进入 WP0；A10 G1 pilot 继续暂停。尚无模型质量或部署通过证据。
- 用户已接受 D-78 对 D-29 的重新定义；[表示与任务边界复审](../research/01b-traffic-representation-task-boundaries.md)为 `open`，O1 不再是二选一单标签/`verdict+signals`，须先裁决 canonical observation、task-scoped prediction 与数据可监督边界。
- R2 已接受并形成 D-79：一个 Tanwei canonical observation 派生多个 deterministic provider views；当前 blocker 前移到 R3 ModelPrediction/verdict 责任边界。
- R3 已接受并形成 D-80：adapter 只输出 task-scoped ModelPrediction，Signal/verdict 分属 mapping/fusion；当前 blocker 前移到 R4 adapter topology 与数据纳入边界。
- R4 已接受并形成 D-81：共享基座，按 USTC malware → Botnet → DoH 渐进增加任务 LoRA；当前 blocker 前移到 R5 representation owner 与兼容迁移。
- R5 已接受并形成 D-82：独立轻量 Python 共享包拥有 canonical observation 与 provider views；当前只剩 R6 roadmap 依赖处置与 V2 Spec 重写。
- R6 已移交 MS-02 激活前裁决，不阻塞 MS-01；01b 已 `resolved`，当前进入 V2 Spec 重写与批准。
- V2 Spec 已按 D-79～D-82 重写并批准；WP0～WP4 / E0～E4 已通过，下一门为 ModelScope A10 environment/quota preflight 与 100-step USTC pilot。

## 可验证结果

得到一个可复现、可部署、可比较、可回滚的 MiniCPM5-1B ModelPackage，并明确 TrafficLLM 方法中哪些组件被复现、哪些项目适配产生增益、哪些仍无生产证据。

## 依赖

- MS-00 的证据语义、数据隔离规则和 System Scenario v0；
- TrafficLLM 论文、项目文档和当前训练资产；
- ModelScope A10 24GB Notebook 训练环境，以及本机 RTX 4060 8GB BF16 base + 独立 LoRA 部署环境。

## 范围

- Reproduction、Adaptation、Production 三条证据轨；
- TrafficLLM-aligned 五维保真清单；
- exact-revision MiniCPM5-1B 共享基座、独立 contract adapter 和受限 ModelPrediction；
- capture/session 隔离的数据切分与训练/推理输入一致性；
- tokenizer、双阶段训练、PEFT 等方法组件的复现与必要消融；
- 不可变 ModelPackage、版本、校准、成本、晋升和回滚元数据；
- 与当前 0.8B 和简单基线的公平对照。

## 非目标

- 不在本阶段实现 Risk Router、多路径融合或最终 Incident 判断；
- 不在同一 Milestone 并行筛选其他尺寸或模型家族；MiniCPM5-1B 失败时先记录拒绝证据并重新打开规格决策；
- 不用训练集或同源随机切分证明生产有效；
- 不因“遵循 TrafficLLM”而免除项目数据上的消融。

## JIT Research 问题

- 当前训练和推理表示与 TrafficLLM 的真实偏离是什么？
- 可用数据能支持哪一级隔离，泄漏路径有哪些？
- MiniCPM5-1B 在 A10 24GB 上的训练吞吐/恢复边界，以及本机 BF16 vLLM 的 context、并发、显存和延迟边界是什么？
- 哪些 adapter 拓扑和校准方法值得进入最小实验矩阵？
- ModelPackage 应包含哪些足以重放和回滚的不可变材料？

## 退出门

- faithful baseline 可从固定输入和版本材料重复生成；
- 数据切分无已知 capture/session 泄漏，限制被明确记录；
- MiniCPM5-1B 相对 0.8B/简单基线的效果与成本对照可复现；
- runtime 只消费受限 ModelPrediction，不依赖自由文本安全结论；
- 至少达到 Method-Reproduced；未达到更高等级时明确保留 Evidence Debt；
- ModelPackage 可晋升、拒绝和回滚，不要求覆盖式部署。

## 风险与回滚

若 MiniCPM5-1B 不满足资源、收益、契约或回滚门，保留当前模型服务作为基线，记录失败证据并重新打开规格决策。任何训练产物不得直接覆盖生产包。

## 晋升位置

通过后更新 Edge 模型职责、模型服务契约、训练/评估运维真源；实验矩阵和失败结果留在 Research/Validation。
