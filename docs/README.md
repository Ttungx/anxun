# 探微 (Tanwei) 文档中心

本目录是 Tanwei 项目的文档中心与事实来源。`CLAUDE.md` 负责仓库级导航，`docs/` 承载长期有效的架构、契约与参考知识。

## 文档结构

```text
docs/
├── design-docs/             # 架构、边界、核心原则
│   ├── core-beliefs.md      # 架构信仰、资源约束、技术栈红线
│   ├── architecture.md      # 端云边界与服务拓扑
│   ├── traffic-tokenization.md  # 流量分词与处理
│   └── agent-operating-model.md # 协作模型索引（指向 agent-harness）
├── exec-plans/              # 执行计划与技术债
│   ├── active-plan.md       # 当前执行计划
│   └── tech-debt.md         # 技术债务追踪
├── questions/               # 技术选型调研与决策记录（面向人类）
│   └── why-svm-for-traffic-filtering.md
├── references/              # 可直接给 agent 消费的参考手册
│   ├── api_specs.md         # API 与契约
│   ├── deployment.md        # 部署与运行依赖
│   └── dataset-feature-engineering.md  # 特征工程
└── 比赛文档/                # 竞赛交付物（面向人类）
    ├── 网络技术挑战赛相关/
    └── 计算机设计大赛相关/
```

## Read Paths

| 场景 | 推荐起点 |
|------|----------|
| 新 agent 或新成员了解仓库 | `CLAUDE.md` -> `design-docs/core-beliefs.md` |
| 改架构或跨服务任务 | `design-docs/architecture.md` |
| 改流量处理和分词 | `design-docs/traffic-tokenization.md` |
| 改训练、特征或评估 | `references/dataset-feature-engineering.md` |
| 改部署和容器 | `references/deployment.md` |
| 了解技术选型决策（人类阅读） | `questions/why-svm-for-traffic-filtering.md` |

## Documentation Rules

1. AI 不可见即不存在，重要决策必须落在 repo 中。
2. `CLAUDE.md` 是地图，不是巨型操作手册。
3. 行为改变时，相关文档必须同步更新。
4. 技术债应被记录，而不是隐藏在对话里。
5. `questions/` 目录是技术选型调研报告，面向人类读者；agent 除非被明确指定否则不读取。
6. 保持文档系统的整洁，定期清理过时或已完成的内容。
7. `docs/README.md` 必须与实际目录结构保持一致。

## Maintenance Loop

- 目录结构变化时，同步更新本文件。
- 架构、API、部署行为变化时，同步更新 `design-docs/` 或 `references/`。
- 定期清理失效入口、漂移描述和已过时的状态说明。