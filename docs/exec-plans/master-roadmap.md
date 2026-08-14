---
name: tanwei-master-roadmap
description: 探微工程演进的全局阶段、现有边界与下一证据门
type: roadmap
status: active
updated_at: 2026-08-14
---

# 探微 Master Roadmap

本文件只提供全局路径，不保存实施过程。当前行为读 `docs/product`、`docs/architecture`、`docs/contracts`、`docs/operations`；可继续工作的缺口读 [tech-debt.md](tech-debt.md)。

## 不变量

- Edge 在 Central 不可用时仍完成本地检测闭环。
- raw pcap、payload、raw bytes 和完整 packet hex 默认不进入 Central 或外部 LLM。
- 模型只产生受限 prediction；确定性 runtime 拥有 Signal、Event、Policy 和 provenance。
- 调查失败、证据缺失和未精判样本不得改写成确定结论或 `Normal`。
- 生产模型不在线自更新；Correction 和 agent 产物默认是不可信候选。
- 声明不得超过实际取得的 Method / Lab / Scenario / Shadow 证据等级。

## 阶段路径

| 阶段 | 当前保留的工程边界 | 下一证据门 |
|---|---|---|
| MS-00 | 领域、出境、失败与证据契约 | 契约变化时同步 schema、类型和测试 |
| MS-01 | MiniCPM5-1B USTC immutable offline challenger | capture-isolated / external holdout / production evidence |
| MS-02 | 默认关闭的独立 SEQ_CLS provider 与不可裁决 Signal | 真实 GPU p99 与现场资源证据（TD-021） |
| MS-03 | Observation ledger、Behavior/Route/Fusion shadow；生产仍硬级联 | 同输入 Scenario、降级、canary、cutover（TD-031） |
| MS-04 | 默认关闭的 Policy enforce 门 | 完整状态机、Session 恢复、A0–A5（TD-032） |
| MS-05 | 默认关闭的 JIT Context 只读隔离 | Graph、memory tier、runner JIT 对照（TD-033） |
| MS-06 | 默认关闭的 runner shadow-eval sidecar | Agent Kernel 净收益与替换决定（TD-034） |
| MS-07 | 默认拒绝的 Delegation Gate | 真实委派、Artifact 与场景净收益（TD-035） |
| MS-08 | [受控学习路线](roadmaps/08-controlled-learning-scaffolding.md) | 回流数据边界、lineage、污染隔离和人工 promotion gate |

## 使用规则

- 表中“当前边界”只是导航摘要，不替代 Current Truth。
- MS-08 的激活条件未满足；不得开启自动训练。
- 新工作必须来自明确 debt、[系统优化候选](system-optimization.md)或新的用户决定；不要恢复已删除的过程文档。
- Git history 保存历史研究、Spec、Validation 和决策过程。
