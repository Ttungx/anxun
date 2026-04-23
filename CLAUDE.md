# 探微 (Tanwei) - Console + Edge-Agent + Central-Agent

> `CLAUDE.md` 是导航图，不是巨型说明书。详细知识在 `docs/`，agent 角色在 `.claude/agents/`。

## Start Here

执行任何任务前，按需阅读：

| 场景 | 必读文档 |
|------|----------|
| 任何跨服务任务 | `docs/references/agent-harness.md` |
| 架构与边界判断 | `docs/design-docs/architecture.md` |
| 架构红线与资源约束 | `docs/design-docs/core-beliefs.md` |
| 处理流量重组/分词 | `docs/design-docs/traffic-tokenization.md` |
| 调整 API 或提示词契约 | `docs/references/api_specs.md` |
| 调整部署与容器 | `docs/references/deployment.md` |
| 查看当前执行重点 | `docs/exec-plans/active-plan.md` |
| 查看已完成的工作 | `docs/exec-plans/active-plan.md` (最近完成表格) |

## Core Constraints

1. 拓扑方向：
   - `console -> edge-agent -> svm-filter-service / central-edge-model-service`
   - `console -> central-agent`
   - `edge-agent -> central-agent`（仅结构化情报）
   - `central-agent -> edge-agent`（按需回拉 context + 下发 `increase_observation` / `track_entity` 动作）
2. 禁止 `console` 绕过 `edge-agent` 直接调用 `svm-filter-service` / `central-edge-model-service`
3. `central-agent` 不能本地加载巨型模型；仅允许通过环境变量配置外部 LLM
4. `central-agent` 不可用时，不得阻断 `edge-agent` 本地检测闭环

## Documentation System

- `docs/design-docs/`: 架构、边界、核心原则
- `docs/exec-plans/`: 当前计划、归档计划、技术债
- `docs/references/`: 给 agent 直接消费的手册
- `docs/references/项目约束.md`: 执行前必读的项目文档
- `docs/superpowers`: superpowers相关文档

## Feedback Loops

- 行为变化必须同步更新 architecture / api / deployment / harness 文档
- 不要无限重试同一失败；超过合理次数应补脚本、harness 或计划
- 发现 AI slop、坏模式或未完成设计，记录到 `docs/exec-plans/tech-debt.md`

## Key Paths

```text
TrafficLLM tokenizer: /root/anxun/TrafficLLM-master
Base model:          /root/anxun/model/qwen3.5-0.8b
```
