---
name: ms00-contract-evidence-baseline
description: 固化领域契约、威胁覆盖和可执行评估基线
type: milestone
status: validated
updated_at: 2026-08-09
---

# MS-00：契约与证据基线

## 当前状态

- WP0-WP5 实现、Current Truth 和机械保护已完成。
- Development Spec 为 `implemented`；[Validation](../validation/00-contract-evidence-baseline.md) 为 `passed`。
- 2026-08-09 Windows 全量入口通过；MS-00 转为 `validated`。
- 证据等级仍为 `Mechanics-Only`；模型效果和真实环境证据没有随状态关闭而提升。

## 可验证结果

在不改变生产检测路径的前提下，把目标领域语言、能力声明和效果评估转成可执行基线，使后续模型或架构改造不能靠模糊指标宣布成功。

## 为什么先做

当前主要工程问题不是缺少新组件，而是缺少能区分“模型跑通”“实验有效”“系统有效”的证据边界。先改模型再定义场景和契约，会让后续结果不可比较。

## 范围

- Observation → Signal → Event → Case → Incident → Action/Outcome 的目标语义与兼容迁移规则；
- Model Label、Signal Claim、Incident Classification 三层边界；
- 统一双威胁面和四种可观测类型；
- 证据等级、指标组合、Evidence Debt 和能力声明规则；
- System Scenario v0、基线样本登记和当前系统基线报告；
- Edge/Central 数据边界、失败语义和验证资产约定。

## 非目标

- 不更换 Edge 模型；
- 不引入 Risk Router 或新 Central runtime；
- 不宣称已经取得真实环境有效性；
- 不把全部未来字段一次性加入生产 API。

## JIT Research 问题

- 当前对象、字段、状态机和数据库命名与目标领域语义的真实冲突面是什么？
- 哪些 System Scenario 能以现有数据构造，哪些必须保留为 External Evidence Debt？
- 哪些架构红线能直接转为 schema、契约测试和场景测试？
- 基线指标如何同时覆盖安全覆盖、运营负担、证据质量和工程成本？

## 退出门

- 目标领域契约与兼容策略经过审查，Current Truth 与 Target 明确分离；
- 至少有一个可重复的 System Scenario v0 和当前基线结果；
- 模型、服务、场景和系统级证据不能越级宣传；
- 数据出境、失败/弃权和 raw-traffic 禁止边界有机械保护；
- MS-01 可据此编写明确的数据、模型、评估和回滚 Development Spec。

## 风险与回滚

最大风险是过度设计未来契约。控制方式：只冻结跨 Milestone 稳定语义，具体字段延迟到对应 Spec；兼容层必须有删除条件。该阶段应主要增加文档与验证资产，生产行为保持不变。

## 晋升位置

验证通过后，稳定内容进入 `docs/product`、`docs/architecture`、`docs/contracts` 和 `docs/operations`；研究过程与基线证据保留在本 Milestone 的 Research/Validation 工件。
