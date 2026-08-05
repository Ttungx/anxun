# 执行计划索引

本目录保存目标路线、进行中工作、验证证据和技术债。它回答“准备做什么、做到哪里”，不替代当前产品、架构、契约和运维真源。

生命周期规则见：

- [文档系统与权威边界](../harness/documentation-system.md)
- [研究、规划、实施与交接生命周期](../harness/delivery-lifecycle.md)

## 当前状态

| 工件 | 状态 | 用途 |
|---|---|---|
| [active-plan.md](active-plan.md) | active pointer | 当前工作入口；不计入 active Milestone |
| [architecture-deep-review.md](architecture-deep-review.md) | converged-draft | 已确认目标决策记录；不是当前实现说明 |
| [master-roadmap.md](master-roadmap.md) | active | 总体迁移顺序、全局不变量和证据门 |
| [MS-00](roadmaps/00-contract-evidence-baseline.md) | active milestone | Development Spec implemented；Validation partial；未满足关闭门 |
| [MS-00 Research](research/00-contract-evidence-baseline.md) | resolved | 领域、评估资产和机械边界的事实综合 |
| [MS-00 Development Spec](development/00-contract-evidence-baseline.md) | implemented | WP0-WP5 已完成；严格限于 MS-00 |
| [MS-00 Validation](validation/00-contract-evidence-baseline.md) | partial | 受影响验证通过；全量入口被既有阻断 |
| [tech-debt.md](tech-debt.md) | active | 跨 Milestone 技术债队列 |

8 个 Milestone Roadmap 位于 [`roadmaps/`](roadmaps/)。MS-00 是唯一 active Milestone；当前处于 validation-partial 阶段，不得启动 MS-01 之后能力。

## 计划工件

采用：

```text
master-roadmap.md
roadmaps/NN-name.md
development/NN-name.md
validation/NN-name.md
archive/
```

- Master Roadmap：全局依赖、顺序、状态和证据门。
- Milestone Roadmap：一个可验证阶段的结果、范围、依赖和退出条件。
- Development Spec：当前 Milestone 的具体实现授权。
- Validation：实际命令、结果、场景证据、残余风险和回滚状态。
- archive：完成或被替代的计划；不进入默认上下文。

不为所有未来 Milestone 提前编写 Development Spec。每个 Milestone 进入执行窗口后，先做 bounded JIT Research，再由 Lead 编写并批准 Spec。

## 权威限制

- 计划可以描述目标差异，但不得把未来 API/字段写成当前已上线契约。
- Current Truth 与计划冲突时，先报告迁移差异；不得静默覆盖。
- 只有 Validation 通过并完成真源同步后，Milestone 才能关闭。
- 技术债不是 Roadmap，不自动获得优先级。
