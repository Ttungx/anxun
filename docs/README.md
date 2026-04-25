# 探微 (Tanwei) 文档中心

本目录是 Tanwei 项目的文档中心与事实来源。`CLAUDE.md` 负责仓库级导航，`docs/` 承载长期有效的架构、契约、计划与参考知识。

## 文档结构

```text
docs/
├── design-docs/             # 架构、边界、核心原则
│   ├── core-beliefs.md      # 架构信仰、资源约束、技术栈红线
│   ├── architecture.md      # 端云边界与服务拓扑
│   ├── traffic-tokenization.md  # 流量分词与处理
│   └── agent-operating-model.md # 协作模型索引（指向 agent-harness）
├── exec-plans/              # 执行计划、归档占位、技术债
│   ├── active-plan.md       # 当前执行计划
│   ├── completed/           # 已完成计划的本地归档目录占位（git 仅保留 .gitkeep）
│   └── tech-debt.md         # 技术债务追踪
├── questions/               # 技术选型调研与决策记录（面向人类）
│   └── why-svm-for-traffic-filtering.md
├── references/              # 可直接给 agent 消费的参考手册
│   ├── api_specs.md         # API 与契约
│   ├── deployment.md        # 部署与运行依赖
│   ├── dataset-feature-engineering.md  # 特征工程
│   ├── agent-harness.md     # Agent 路由、ownership、协作规则
│   └── 项目约束.md          # 当前会话/执行约束补充
├── superpowers/             # 当前在用的 spec / plan 执行资料
│   ├── plans/               # 可执行计划
│   └── specs/               # 设计依据
└── 比赛文档/                # 竞赛交付物（默认面向人类，除非人类明确要求）
    ├── 网络技术挑战赛相关/
    │   ├── AGENTS.md
    │   └── 资格赛/赛项材料
    └── 计算机设计大赛相关/
        └── README.md
```

`docs/superpowers/` 当前仍在使用，承载需要按 spec/plan 执行的任务资料。只有在相关计划彻底沉淀进常规文档后，才应考虑删除或归档。

## Read Paths

| 场景 | 推荐起点 |
|------|----------|
| 新 agent 或新成员了解仓库 | `CLAUDE.md` -> `design-docs/core-beliefs.md` |
| 改架构或跨服务任务 | `design-docs/architecture.md` |
| 了解 agent 协作规则 | `references/agent-harness.md` |
| 查看当前执行边界或会话约束 | `references/项目约束.md` |
| 改流量处理和分词 | `design-docs/traffic-tokenization.md` |
| 改训练、特征或评估 | `references/dataset-feature-engineering.md` |
| 改部署和容器 | `references/deployment.md` |
| 了解已完成的工作 | `docs/exec-plans/active-plan.md` (最近完成表格) |
| 按 spec / plan 执行中的任务 | `docs/superpowers/specs/` + `docs/superpowers/plans/` |
| 了解技术选型决策（人类阅读） | `questions/why-svm-for-traffic-filtering.md` |

## Documentation Rules

1. AI 不可见即不存在，重要决策必须落在 repo 中。
2. `CLAUDE.md` 是地图，不是巨型操作手册。
3. 行为改变时，相关文档必须同步更新。
4. 技术债应被记录，而不是隐藏在对话里。
5. `questions/` 目录是技术选型调研报告，面向人类读者；agent 除非被明确指定否则不读取。
6. 已完成的详细计划文档如需本地归档，可放入 `exec-plans/completed/`；版本库中只保留必要占位与摘要。
7. 保持文档系统的整洁，不能引入过于臃肿的对项目理解无用的内容，同时要及时删除过时或已经完成的内容。
8. `docs/README.md` 必须与实际目录结构保持一致；新增或删除顶层文档类别时，应同步更新此入口。

## Maintenance Loop

- 目录结构变化时，同步更新本文件。
- 架构、API、部署行为变化时，同步更新 `design-docs/` 或 `references/`。
- 临时执行资料优先落在 `docs/superpowers/`，沉淀后再回收进常规文档。
- 定期清理失效入口、漂移描述和已过时的状态说明。
