# 探微 (Tanwei) 文档中心

本目录是 Tanwei EdgeAgent 项目的事实来源。文档系统按 Harness Engineering 思路组织：`CLAUDE.md` 负责导航，`docs/` 负责承载可执行知识。

## 文档结构

```text
docs/
├── design-docs/             # 架构、边界、核心原则
│   ├── core-beliefs.md
│   ├── architecture.md
│   ├── traffic-tokenization.md
│   └── agent-operating-model.md
├── exec-plans/              # 当前计划、归档、技术债
│   ├── active-plan.md
│   ├── completed/           # 已归档计划（Phase 1、Phase 2 详细文档）
│   │   ├── superpowers-plans/    # WP 实施计划归档
│   │   └── superpowers-specs/   # 设计规格文档归档
│   └── tech-debt.md
├── questions/               # 技术选型调研与决策记录（面向人类，agent 默认不读取）
│   └── why-svm-for-traffic-filtering.md
├── references/              # 可直接给 agent 消费的参考手册
│   ├── api_specs.md
│   ├── deployment.md
│   ├── dataset-feature-engineering.md
│   ├── harness-engineering.md
│   └── agent-harness.md
└── 比赛文档/                # 竞赛交付物（白皮书、答辩材料等）
    ├── README.md
    ├── 项目概览.md
    ├── 系统架构与部署说明.md
    ├── GPU运行环境与启动排障说明.md
    └── 演示与测试数据说明.md
```

**注**：`docs/superpowers/` 目录已于 2026-04-21 清理，所有已完成的 superpowers 文档归档至 `docs/exec-plans/completed/superpowers-specs/` 和 `docs/exec-plans/completed/superpowers-plans/`。

## Read Paths

| 场景 | 推荐起点 |
|------|----------|
| 新 agent 或新成员了解仓库 | `CLAUDE.md` -> `design-docs/agent-operating-model.md` |
| 改架构或跨服务任务 | `design-docs/architecture.md` |
| 改流量处理和分词 | `design-docs/traffic-tokenization.md` |
| 改训练、特征或评估 | `references/dataset-feature-engineering.md` |
| 改部署和容器 | `references/deployment.md` |
| 了解 agent 协作方式 | `references/agent-harness.md` |
| 了解技术选型决策（人类阅读） | `questions/why-svm-for-traffic-filtering.md` |

## Documentation Rules

1. AI 不可见即不存在，重要决策必须落在 repo 中。
2. `CLAUDE.md` 是地图，不是巨型操作手册。
3. 行为改变时，相关文档必须同步更新。
4. 技术债应被记录，而不是隐藏在对话里。
5. `questions/` 目录是技术选型调研报告，面向人类读者；agent 除非被明确指定否则不读取。

## Maintenance Loop

- `lead-agent` 维护控制面和派工方式
- `evaluator-agent` 做独立验收
- `doc-gardener` 清理漂移、更新计划和知识库
- `brainstorm-architect` 定期扫描并提出优化建议
