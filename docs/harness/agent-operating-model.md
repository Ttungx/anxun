# Agent 工作模型

本文回答：agent 如何进入探微、取得最小充分上下文、完成工作并留下可恢复状态。

详细权威规则见[文档系统](documentation-system.md)；复杂交付见[研究、规划与实施生命周期](delivery-lifecycle.md)。

## 基本原则

- 仓库是真源和跨会话记忆；聊天与 compaction 不是。
- 先建立当前事实，再应用目标决策；不得把 Roadmap 当成已实现架构。
- 只加载当前决策需要的上下文，其他内容通过引用按需展开。
- 硬约束优先进入测试、schema、类型、依赖规则或验证脚本。
- 任务规模决定流程重量；小改动不制造计划官僚。

## 接手顺序

1. 读根 `AGENTS.md`，确认入口、硬约束和验证命令。
2. 按任务进入 `docs/product|architecture|contracts|operations` 的 Current Truth。
3. 若存在复杂进行中工作，读 `docs/exec-plans/README.md`、active plan、active Milestone 和 approved Development Spec。
4. 查看 `git status`、相关 diff 和最近变更；现有改动默认属于用户。
5. 运行最小基线测试，确认环境和现状。
6. 只推进一个可验证单元；结束时记录证据、剩余风险和下一步。

## 查找事实

- 架构和契约先读对应真源，不从比赛材料、`.zread` 快照或历史计划反推当前规则。
- 涉及代码定位时，仓库存在 `.codegraph/` 则先用 CodeGraph，再读取必要源码。
- 代码符号、调用路径和依赖图动态查询，不复制进长期手写文档。
- 文档和实现冲突时报告缺陷并查证，不静默选择方便的一方。

## 按风险执行

| 任务 | 工作方式 |
|---|---|
| 小 bug | 复现 → 根因 → 最小修改 → 针对性测试 |
| 单服务功能 | 明确目标、失败策略和验收；必要时简短 Development Spec |
| 跨服务/契约/迁移 | 按 active Milestone 和 approved Development Spec 实施 |
| 架构决策 | 先研究权衡并记录决策，再进入实施计划 |

复杂任务没有 approved Development Spec 时，agent 可以调查和提出方案，不能擅自启动大范围实现。

## JIT Context 与协作

默认只 Push 目标、当前状态、硬约束、关键事实、active pointer 和可用工具；契约、调用链、历史决策、验证记录和反证按需 Pull。重要发现写回对应计划或决策记录。

subagent 只处理边界清晰、低耦合、可独立验证的分支。Lead 单写 Roadmap/Spec 并裁决冲突；具体 Research Brief、交付契约和 evaluator 条件见[交付生命周期](delivery-lifecycle.md)。

## 完成与交接

完成声明必须包括：

- 实际修改与用户可见结果；
- 实际运行的命令和结果；
- 未运行项及原因；
- 契约、类型、测试和文档同步情况；
- 残余风险、Evidence Debt 和回滚状态。

复杂任务还要更新 Milestone/Development Spec/Validation。checkbox、代码阅读或 agent 自述不能替代验证。
