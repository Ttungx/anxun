# 文档中心

本文档系统按 harness engineering 原则维护：入口短、真源分层、约束可测试、旧文档不反向支配当前系统。

## 结构

```text
docs/
├── product/                  # 面向谁、解决什么、成功标准
├── architecture/             # 服务职责、数据流、边界
├── contracts/                # API 与跨服务数据契约
├── operations/               # 开发、验证、部署、云端训练
├── harness/                  # agent 工作方式与文档维护规则
├── exec-plans/               # Roadmap、当前工作、验证与技术债
├── design-docs/              # 兼容索引，不再是长篇真源
├── references/               # 兼容索引，不再是长篇真源
└── 比赛文档/                 # 展示材料，默认不作为工程约束
```

## 阅读路径

| 场景 | 起点 |
|------|------|
| 新 agent 接手 | `AGENTS.md` -> `harness/agent-operating-model.md` |
| 判断产品方向 | `product/positioning.md` |
| 改系统边界 | `architecture/overview.md` + `architecture/data-boundary.md` |
| 改 edge | `architecture/edge.md` |
| 改 central | `architecture/central.md` |
| 改 API | `contracts/api.md` + 相关契约文件 |
| 改运行环境 | `operations/windows-dev.md` + `operations/verification.md` |
| 执行 ModelScope A10 训练 | `operations/modelscope-a10-training.md` |
| 接手复杂工作 | `harness/agent-operating-model.md` + `exec-plans/README.md` |
| 研究/规划/实施交接 | `harness/delivery-lifecycle.md` |
| 判断文档权威 | `harness/documentation-system.md` |
| 维护文档 | `harness/doc-gardening.md` |

## 维护规则

1. 一个 Markdown 文件只回答一个主要问题。
2. 入口文件只做导航和硬约束，不堆实现细节。
3. 旧路径文档只做兼容索引；新增事实写入新分层目录。
4. 行为变化必须同步测试、类型和契约文档。
5. 历史计划、比赛材料和旧 KPI 不能覆盖当前代码与测试。
6. Roadmap/Development Spec 描述目标与授权，不冒充当前实现；权威冲突按 `harness/documentation-system.md` 处理。
