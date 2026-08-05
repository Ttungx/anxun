# 文档系统与权威边界

本文回答：agent 面对冲突、过期或不同用途的文档时，应相信什么、把新信息写到哪里。

## 设计目标

- 用短入口定位真源，不把整个项目塞进上下文。
- 让当前事实、目标决策、执行状态和历史材料互不冒充。
- 让复杂工作跨会话恢复；让小任务保持轻量。
- 把关键边界落实为测试、schema、类型或可执行验证。

## 五类工件

| 类别 | 回答的问题 | 位置 | 权威范围 |
|---|---|---|---|
| Current Truth | 系统现在承诺什么、如何运行 | `product/`、`architecture/`、`contracts/`、`operations/` | 当前产品、架构、契约和运行真源 |
| Accepted Target | 为什么改变、目标方向是什么 | 已接受 ADR、收敛架构决策稿 | 目标约束；不描述当前实现 |
| Execution | 先做什么、做到哪里、如何验收 | `exec-plans/` | 工作授权与恢复状态；不是真实运行契约 |
| Debt | 已知缺口和漂移 | `exec-plans/tech-debt.md` | 跨 milestone 队列；不决定优先级 |
| Historical / Generated | 过去如何描述、面向用户如何解释 | archive、比赛材料、`.zread/wiki`、兼容索引 | 背景或快照；默认不是工程真源 |

## 冲突处理

1. 当前行为由运行代码、配置和可重复测试建立；规范承诺由 Current Truth 与契约测试共同建立。
2. 代码、测试和 Current Truth 冲突时，视为缺陷；不得静默选择对当前任务最方便的一方。
3. Accepted Target 与当前实现不同是正常迁移状态，必须由 Milestone 和 Development Spec 承接。
4. Execution 文档不得提前把目标 API、字段或能力写成已上线事实。
5. Historical / Generated 内容与核心文档冲突时，只能作为历史证据，不反向支配工程。

## 单一真源

- 一个事实只在一个职责目录定义；其他文件用链接引用，不复制整段。
- API shape、状态机和禁止字段进入 `docs/contracts/`，并由类型或测试保护。
- 服务职责、信任边界和失败策略进入 `docs/architecture/`。
- 验证入口、部署和故障处理进入 `docs/operations/`。
- 计划只记录目标、顺序、进度、发现、决策和验证证据。
- 符号、调用链和代码拓扑优先从 CodeGraph/源码动态获取，不手写百科。

## 文档状态

`docs/exec-plans` 中除索引和 archive 外的工作工件必须有 frontmatter：

```yaml
---
name: stable-name
description: one-line purpose
type: pointer | roadmap | milestone | research | development-spec | validation | debt | decision-record
status: type-specific status
updated_at: YYYY-MM-DD
---
```

类型与状态矩阵：

| type | allowed status |
|---|---|
| `pointer` | `active` |
| `roadmap` | `draft`、`active`、`completed`、`superseded` |
| `milestone` | `planned`、`active`、`blocked`、`validated`、`superseded` |
| `research` | `open`、`resolved`、`superseded` |
| `development-spec` | `draft`、`approved`、`implemented`、`superseded` |
| `validation` | `pending`、`passed`、`failed`、`partial` |
| `debt` | `active`、`completed` |
| `decision-record` | `draft`、`converged-draft`、`accepted`、`superseded` |

`active-plan.md` 永远是 `pointer`，不计入 active Milestone 数量。状态改变必须同时更新 `updated_at`、进度、证据和下一步，不能只改标签。

## 晋升与替代

- Research 结论先进入当前 Milestone；接受后才进入 Development Spec 或 ADR。
- Development Spec 只授权一个 Milestone 的实现；实现和验证通过后，稳定内容晋升到 Current Truth。
- 已接受的重大决策不原地改写原因；新决策通过 `supersedes` 或决策日志明确替代。
- 已完成或被替代的计划移出默认阅读路径，保留恢复与审计价值。
- 长期 `active`、断链、旧路径和重复真源属于文档债务。

## 大小与渐进披露

- `AGENTS.md` 保持入口地图和最小硬约束。
- 活跃真源优先控制在约 160 行；超过时按主要问题拆分，不为满足行数机械切割。
- 长研究记录和历史过程不进入默认上下文；保留索引、结论和稳定引用。
- 复杂 Case/任务按需展开引用，不预加载全部文档。

## 机械保护边界

优先自动检查：

- 入口文件和必需真源存在；
- 本地链接可解析；
- Execution frontmatter 与状态合法；
- 最多一个 active Milestone；
- 验证脚本覆盖声明的服务；
- 兼容索引保持短且不重新承载真源；
- 架构红线可由依赖、schema、类型或契约测试验证。

机器检查负责发现漂移，不负责自动裁决产品事实。语义冲突仍由 Lead 根据证据修正对应真源。

## 研究依据

- [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/)：短入口、结构化仓库真源、执行计划与机械约束。
- [OpenAI Exec Plans](https://developers.openai.com/cookbook/articles/codex_exec_plans)：可恢复、自包含、持续更新的长任务计划。
- [Anthropic Long-running Agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)：跨会话进度、基线测试和结构化交接。
- [Anthropic Context Engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)：JIT context、引用、压缩和外化状态。
- [Google Conductor](https://developers.googleblog.com/en/conductor-introducing-context-driven-development-for-gemini-cli/)：把 spec、plan、进度移出聊天并版本化。
- [Martin Fowler ADR](https://martinfowler.com/bliki/ArchitectureDecisionRecord.html)：短决策记录和显式 supersession。
