# 执行计划索引

本目录保存路线、当前授权、验证和债务，不替代 Current Truth。生命周期见[文档系统](../harness/documentation-system.md)与[交付生命周期](../harness/delivery-lifecycle.md)。

## 当前入口

| 工件 | 状态 | 用途 |
|---|---|---|
| [active-plan.md](active-plan.md) | active pointer | 唯一恢复入口；不计入 active Milestone |
| [master-roadmap.md](master-roadmap.md) | active | 总体顺序、依赖和证据门 |
| [MS-02 Roadmap](roadmaps/02-edge-model-runtime-integration.md) | validated | 已关闭的旁路接入 Milestone |
| [MS-02 Research](research/02-edge-model-runtime-integration.md) | resolved | 已核验 package、服务和证据边界 |
| [MS-02 Development Spec](development/02-edge-model-runtime-integration.md) | implemented | 已落实的实现授权 |
| [MS-02 Validation](validation/02-edge-model-runtime-integration.md) | passed | 旁路接入与隔离证据 |
| [MS-03 Roadmap](roadmaps/03-edge-multipath-runtime.md) | validated | 脚手架关闭；cutover 为 TD-031 |
| [MS-03 Research](research/03-edge-multipath-runtime.md) | resolved | 硬级联与记账边界 |
| [MS-03 Development Spec](development/03-edge-multipath-runtime.md) | implemented | WP0–WP3 已落实 |
| [MS-03 Validation](validation/03-edge-multipath-runtime.md) | passed | 记账/shadow/策略；cutover 未晋升 |
| [MS-04 Roadmap](roadmaps/04-central-domain-kernel.md) | validated | Policy enforce 门；完整状态机未晋升 |
| [MS-04 Research](research/04-central-domain-kernel.md) | resolved | Policy enforce 与 DomainResult.ok |
| [MS-04 Development Spec](development/04-central-domain-kernel.md) | implemented | WP0 已落实 |
| [MS-04 Validation](validation/04-central-domain-kernel.md) | passed | enforce 默认关；deny 不写 Case |
| [MS-05 Roadmap](roadmaps/05-investigation-context-substrate.md) | validated | JIT 隔离；Graph 未晋升（TD-033） |
| [MS-05 Research](research/05-investigation-context-substrate.md) | resolved | JIT 复用 compiler，不建 Graph |
| [MS-05 Development Spec](development/05-investigation-context-substrate.md) | implemented | WP0–WP2 已落实 |
| [MS-05 Validation](validation/05-investigation-context-substrate.md) | passed | 可重建 + shadow pull + item 契约 |
| [MS-06 Roadmap](roadmaps/06-central-agentic-runtime.md) | validated | shadow-eval 脚手架；pi-agent-core 未晋升（TD-034） |
| [MS-06 Research](research/06-central-agentic-runtime.md) | resolved | 复用 runner + JIT，不引入 pi-agent-core |
| [MS-06 Development Spec](development/06-central-agentic-runtime.md) | implemented | WP0–WP2 已落实 |
| [MS-06 Validation](validation/06-central-agentic-runtime.md) | passed | 默认关闭 + 账本 + 首末对照 |
| [MS-07 Roadmap](roadmaps/07-selective-multi-agent.md) | validated | 默认拒绝 Gate；真实委派未晋升（TD-035） |
| [MS-07 Research](research/07-selective-multi-agent.md) | resolved | 未证明净收益则机械拒绝 |
| [MS-07 Development Spec](development/07-selective-multi-agent.md) | implemented | WP0 Delegation Gate 已落实 |
| [MS-07 Validation](validation/07-selective-multi-agent.md) | passed | 默认关；开启后仍 deny |
| [MS-08 Roadmap](roadmaps/08-controlled-learning-scaffolding.md) | planned | 激活条件未满足；不自动训练 |
| [MS-01 Validation](validation/01-edge-model-baseline.md) | passed | 模型训练、离线包、资源与证据限制 |
| [tech-debt.md](tech-debt.md) | active | 跨 Milestone 债务队列 |
| [system-optimization.md](system-optimization.md) | draft | 代码卫生与分层优化决策稿；不是 Current Truth |

MS-00、MS-F0、MS-01 和完整架构深审已移出默认上下文；历史细节只保留在 Git history 与本地归档。未来 planned Milestone 仍在 [`roadmaps/`](roadmaps/)；不提前为它们创建 Development Spec。

## 工件职责

```text
master-roadmap.md            全局顺序
roadmaps/NN-name.md          单阶段结果与退出门
research/NN-name.md          当前决策所需事实
development/NN-name.md       实现授权
validation/NN-name.md        实际证据
archive/                     已关闭或被替代工件
```

计划可以描述目标差异，但不得把未来能力写成当前行为。只有 Validation 通过、Current Truth 与债务同步后，Milestone 才能关闭。
