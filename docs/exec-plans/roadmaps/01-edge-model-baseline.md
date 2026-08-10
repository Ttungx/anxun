---
name: ms01-edge-model-baseline
description: 建立 TrafficLLM-aligned MiniCPM5-1B Edge 模型与 ModelPackage 基线
type: milestone
status: blocked
updated_at: 2026-08-10
---

# MS-01：Edge MiniCPM5-1B 可信模型基线

## 当前状态

- MS-00 已通过 Validation；本 Milestone 于 2026-08-09 激活。
- bounded JIT Research 已完成事实综合；Development Spec 为 `draft`，未授权训练或部署切换。
- adapter 默认禁用；只有经验证 ModelPackage 可显式启用。
- 2026-08-10 转为 `blocked`：用户正在手动探索 ModelScope A10 环境，仓库侧缺少持久目录、resume、quota、镜像/包锁和实际 preflight 证据。
- 解除方式：用户回填环境事实并完成 Development Spec approval blockers；MS-F0 关闭或由 Lead 显式切换 active Milestone 后恢复。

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
