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
| [MS-00](roadmaps/00-contract-evidence-baseline.md) | validated | 契约与证据基线已通过 Validation；证据等级仍为 Mechanics-Only |
| [MS-00 Research](research/00-contract-evidence-baseline.md) | resolved | 领域、评估资产和机械边界的事实综合 |
| [MS-00 Development Spec](development/00-contract-evidence-baseline.md) | implemented | WP0-WP5 已完成；严格限于 MS-00 |
| [MS-00 Validation](validation/00-contract-evidence-baseline.md) | passed | adapter 默认策略收敛后 Windows 全量入口通过 |
| [MS-01](roadmaps/01-edge-model-baseline.md) | active milestone | D-79～D-82 已接受；V2 Spec approved，进入 WP0，A10 仍暂停 |
| [MS-01 Research](research/01-edge-model-baseline.md) | resolved | TrafficLLM、数据隔离、资源与 ModelPackage 事实综合 |
| [MS-01 TrafficLLM Alignment Review](research/01a-trafficllm-alignment-review.md) | resolved | R1 accepted；D-77 固定 Representation v2 与 group resplit 先于 A10 |
| [MS-01 Representation / Task Boundary Review](research/01b-traffic-representation-task-boundaries.md) | resolved | D-79～D-82 已接受；R6 移交 MS-02 激活前裁决 |
| [MS-01 Development Spec v1](development/01-edge-model-baseline.md) | superseded | 保留旧 G0 审计；未实施授权已撤销 |
| [MS-01 Development Spec v2](development/01-edge-model-baseline-v2.md) | approved | USTC-first WP0～WP8 实施合同；E0～E4 通过前禁止 A10 |
| [MS-01 Validation](validation/01-edge-model-baseline.md) | partial | G0 mechanics passed；不构成五字段表示或模型质量证据 |
| [MS-F0](roadmaps/f0-cross-roadmap-foundations.md) | validated | 四个低返工前置基础包已关闭 |
| [MS-F0 Research](research/f0-cross-roadmap-foundations.md) | resolved | Runtime、Domain、Context/Eval、Artifact 依赖和代码事实 |
| [MS-F0 Development Spec](development/f0-cross-roadmap-foundations.md) | approved | 四个子包的统一实施授权和边界 |
| [FND-01 Runtime Reliability](development/f0-runtime-reliability.md) | approved | pending 修复、数量守恒和低成本路径观测 |
| [FND-02 Central Domain Foundation](development/f1-central-domain-foundation.md) | approved | 兼容 command、Session、Policy dry-run、audit/egress |
| [FND-03 Context/Eval Foundation](development/f2-context-evaluation-foundation.md) | approved | read-only Context shadow 与 deterministic Case Eval |
| [FND-04 Artifact/Lineage](development/f3-artifact-lineage-primitives.md) | approved | offline immutable manifest/hash/parents/verify |
| [MS-F0 Validation](validation/f0-cross-roadmap-foundations.md) | passed | 四包 targeted/full Validation 已通过 |
| [MS-02](roadmaps/02-edge-multipath-runtime.md) | planned | 未激活；等待 MS-01 accepted ModelPackage 与实测运行包络 |
| [MS-02 Research](research/02-edge-multipath-runtime.md) | resolved | 前瞻性硬级联、多路径、审计、降级和兼容迁移事实综合 |
| [MS-02 Development Spec](development/02-edge-multipath-runtime.md) | draft | 前瞻性实现草案；仅供评审，不授权修改生产检测路径 |
| [tech-debt.md](tech-debt.md) | active | 跨 Milestone 技术债队列 |

9 个 Milestone Roadmap 位于 [`roadmaps/`](roadmaps/)。MS-01 是唯一 active Milestone；MS-F0 已关闭。MS-01 只授权可信 Edge 模型基线，不构成 MS-02～MS-07 整体提前实施。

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
