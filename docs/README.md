# 文档中心

`AGENTS.md` 是仓库级导航入口，`docs/` 承载长期有效的架构与契约知识。

## 结构

```
docs/
├── design-docs/
│   └── architecture.md      # 架构、核心信仰、端云契约、流量分词（合并真源）
├── references/
│   ├── api_specs.md         # API 与契约
│   └── deployment.md        # 部署与运行依赖
├── exec-plans/
│   ├── active-plan.md       # 当前执行计划
│   └── tech-debt.md         # 技术债务追踪
└── 比赛文档/                # 竞赛交付物（面向人类，不进版本控制）
```

## 阅读路径

| 场景 | 起点 |
|------|------|
| 了解仓库 | `AGENTS.md` → `design-docs/architecture.md` |
| 改架构或跨服务 | `design-docs/architecture.md` |
| 改 API 契约 | `references/api_specs.md` |
| 改部署和容器 | `references/deployment.md` |
| SVM 特征工程 | `services/svm-filter-service/feature_extractor.py` |

## 规则

1. AI 不可见即不存在，重要决策必须落在 repo 中。
2. 行为改变时，`architecture.md` / `api_specs.md` / `deployment.md` 必须同步。
3. 技术债记录在 `exec-plans/tech-debt.md`，不隐藏在对话里。
4. `docs/README.md` 必须与实际目录结构一致。
