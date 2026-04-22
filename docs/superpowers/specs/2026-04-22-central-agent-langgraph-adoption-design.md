# Central-Agent LangGraph Adoption Design

## Summary

本设计回答两个问题：

1. `central-agent` 是否适合引入现成 agent framework？
2. 如果适合，引入后是否会比继续手写 `ReviewLoop` 更优？

结论是：适合，但应限定在 `central-agent` 的案件工作流层，而不是把整个服务重写成自由多代理对话系统。推荐方案是引入 `LangGraph` 作为案件编排 runtime，首批仅覆盖 `POST /api/v1/cases/{case_id}/review`，保留现有 API 契约、SQLite 业务真源和 `case_timeline` 审计语义不变。

`OpenAI Agents SDK` 可在后续作为局部 specialist/tool runtime 使用，但不适合先做主干。`AutoGen` 更不适合当前阶段作为主框架。

## Current Context

当前 `central-agent` 的运行时能力主要由以下组件构成：

- `app/main.py`
  - 暴露 `cases`、`corrections`、`review`、`edge analyze`、`network analyze` 等 API。
- `app/review_loop.py`
  - 以单个 `ReviewLoop.review_case()` 函数实现 `request_more_context -> llm_review -> resolve_case -> dispatch_action` 的顺序逻辑。
- `app/storage.py`
  - 使用 SQLite 存储 `cases`、`case_events`、`case_timeline`、`corrections`。
- `app/llm_client.py`
  - 直接调用外部 OpenAI-compatible API。

这套实现已经具备“案件状态 + 审计日志 + 动作下发”的基本形态，但仍有几个明显限制：

- 流程分支越多，`ReviewLoop` 里的条件分支会越快膨胀。
- 缺少 runtime 级 checkpoint；故障后只能依赖业务表复构，而不是从执行状态恢复。
- 缺少可中断、可恢复的人审节点。
- 复杂调查流程只能继续往 `review_case()` 里塞逻辑，缺少显式 graph/state 边界。
- `case_timeline` 是业务审计日志，但不是执行状态快照；对“卡在第几步、为什么停住、如何恢复”支持有限。

## Architecture Constraints

引入框架时必须保持以下红线不变：

- `central-agent` 只消费结构化情报，不接收 raw `pcap/payload`。
- `central-agent` 不接管 `edge-agent` 主检测链。
- `central-agent -> edge-agent` 只能下发白名单动作。
- `console` 仍通过既有 API 与 `central-agent` 交互，不能因框架引入破坏既有前端入口和路由契约。
- `case_timeline`、`corrections`、`cases` 仍是业务真源；不能把业务真相藏在框架私有状态里。

## Options Considered

### Option A: Continue extending custom `ReviewLoop`

做法：

- 保持当前 `ReviewLoop` 结构。
- 逐步拆小函数、补更多测试、继续手工管理状态。

优点：

- 变更面最小。
- 无需引入新依赖或新的运行时概念。
- 对当前简单的 `confirm / correct / request_more_context` 逻辑足够。

缺点：

- 随着补证、跨 edge 关联、审批、回放、重试等能力增长，逻辑会重新收敛回“大函数 + 条件分支”。
- 缺少 durable execution / interrupt / resume。
- 难以把案件工作流与 LLM/tool 调用分离成可观测、可测试的节点图。

结论：

- 适合短期修修补补，不适合作为中期演进基座。

### Option B: Use OpenAI Agents SDK as the primary runtime

做法：

- 把 `review_case`、`network_analyze` 等入口改造成 agent + tools + handoffs。
- 由 agent 负责调用 edge retrieval、case store、LLM analyze、action dispatch。

优点：

- 对工具调用和 specialist agent 拆分友好。
- 如果后续真的需要“分析 agent / 关联 agent / 取证 agent”这类角色化能力，扩展路径自然。

缺点：

- 当前 `central-agent` 更像案件状态机，不像持续对话系统。
- 业务核心是 `case_id`、`timeline`、`correction`、`action`，不是 chat session。
- 如果把主干直接建在 handoff/swarm 语义上，状态持久化、审批和审计会比 graph 型 runtime 更别扭。

结论：

- 适合作为局部能力层，不适合作为第一阶段主运行时。

### Option C: Use LangGraph as the case workflow runtime

做法：

- 用 `StateGraph` 显式建模 `load_case -> maybe_request_context -> llm_review -> resolve_case -> maybe_dispatch_tracking`。
- 让 `case_id` 成为 graph thread 标识。
- 保留现有 `ReportStore` 作为业务真源，新增 LangGraph checkpoint 仅服务执行状态恢复。
- 用 feature flag 控制 `legacy` 与 `langgraph` 两条 review runtime 共存。

优点：

- 与现有 `ReviewLoop` 的本质形态最贴合。
- 支持 checkpoint、interrupt、resume、subgraph 拆分。
- 可以把“业务审计日志”和“执行快照”分层，而不是混在一起。
- 节点天然适合单元测试和端到端回归。

缺点：

- 需要引入新依赖、新状态模型和新运行时抽象。
- 若范围控制不好，容易把简单问题过度框架化。

结论：

- 这是推荐方案，但必须限制首批范围。

## Recommendation

推荐采用 Option C：`LangGraph` 混合式引入。

关键原则：

- 只替换案件 review/investigation 主干，不改 `cases`/`corrections`/`timeline` 的业务真源地位。
- 不碰 `edge-agent` 主链，不改变 `console` 现有入口。
- 首批只迁移 `POST /api/v1/cases/{case_id}/review`。
- `analyze_edge` / `analyze_network` 暂不 graph 化，等明确需要多步调查后再进入第二阶段。

## Why This Is Better

“更优”在这里不指模型本身更聪明，而指系统形态更适合当前和未来的案件编排需求。

### 1. Workflow extensibility becomes materially better

当前 `ReviewLoop` 只有几条分支时还算清晰，但后续只要加入以下任一能力，复杂度都会明显上升：

- 多轮 context retrieval
- 跨 edge 证据补充
- 人工审批
- 失败重试与恢复
- 不同类型案件走不同调查路径

Graph runtime 比继续堆条件分支更适合承载这些变化。

### 2. Recovery and long-running execution become first-class

当前 `case_timeline` 可追溯业务事件，但不能直接表示“执行走到哪个节点、暂停在哪、恢复从哪继续”。LangGraph checkpoint 可以承担这部分职责，而业务事实仍写回 SQLite 表。

这会显著改善：

- LLM 请求失败后的恢复
- edge retrieval 超时后的重试
- 未来人审后的恢复执行

### 3. Human-in-the-loop becomes achievable without inventing a custom protocol

当前 central 已经会对 edge 下发 `increase_observation`、`track_entity`。这些动作虽然风险不高，但仍属于系统侧自动行为。把动作前审批建成 graph interrupt，比继续把审批状态塞进 `timeline` payload 更清晰。

### 4. Testability and observability improve

现有测试已经围绕 `timeline`、`review_case`、`contracts` 建了基础防线。引入 graph 后，可以把测试层级拆成：

- 节点级测试
- graph 路由测试
- API 兼容性测试
- feature-flag 双运行时对照测试

这比继续只测函数结果更有利于长期演进。

## Why This Is Not “Framework For Everything”

引入框架不会自动提升以下方面：

- 单次 LLM 结果质量
- 简单 `edge analyze` / `network analyze` 的即时效果
- 数据契约治理本身

如果把所有 central 功能都强行 graph 化，收益会下降：

- `analyze_edge` / `analyze_network` 当前只是一次归档总结，先不值得 graph 化。
- `cases` 查询、`corrections` 查询本质是 CRUD，不应被 agent runtime 包住。

因此本设计明确要求“局部引入、边界清晰”。

## Target Design

### Runtime Boundary

新增一个 review runtime abstraction：

- `legacy`
  - 使用当前 `ReviewLoop`
- `langgraph`
  - 使用新的 graph workflow

API 层仍保持：

- `POST /api/v1/cases/{case_id}/review`

不变。

### State Model

新增 `ReviewGraphState`，只存执行所需的最小状态，例如：

- `case_id`
- `decision`
- `case_snapshot`
- `events`
- `correlation`
- `primary_event`
- `retrieval_ready`
- `context_pending`
- `retrieved_context`
- `llm_analysis`
- `final_review`
- `pending_edge_action`
- `error_code`

原则：

- 业务真相仍落 SQLite。
- graph state 只保存执行过程与中间态。

### Node Layout

首批图节点建议如下：

1. `load_case_snapshot`
2. `evaluate_context_need`
3. `request_context`
4. `review_with_llm`
5. `persist_resolution`
6. `dispatch_followup_action`
7. `build_api_response`

首批不做子图嵌套；先用单图把 review 主干跑通。

### Persistence Model

采用双层持久化：

- 业务持久化：继续使用 `ReportStore` 的 SQLite 表
- 执行持久化：新增 LangGraph SQLite checkpointer

这样做的原因：

- 不破坏已有业务查询和契约
- 不把 graph 内部状态强绑到业务表结构
- 出问题时可直接切回 `legacy`

### Human Review Readiness

第一阶段不开放前端审批 UI，但要在 graph 设计上预留 interrupt 点，位置建议在：

- 下发 `track_entity` 前
- 未来扩展到更高风险动作前

第一阶段可以先不启用 interrupt，只保留节点边界和状态结构。

### Compatibility

以下行为必须保持兼容：

- `CaseReviewResponse` JSON 结构不变
- `case_timeline` 中 `context_requested`、`edge_action_dispatched`、`case_reviewed` 语义不变
- `corrections` 记录结构不变
- `console` 无需改动即可继续调用 central review API

## Risks

### 1. Double-source confusion

如果 graph checkpoint 和 `case_timeline` 都被当成业务真源，会导致排查困难。

缓解：

- 明确规定：`cases` / `case_timeline` / `corrections` 是业务真源；graph checkpoint 只服务执行恢复。

### 2. Over-scoping

如果第一轮就把 `network_analyze`、多 agent specialist、审批 UI 一起做，复杂度会失控。

缓解：

- 首批只做 `review_case` 主干迁移。

### 3. Operational dependency growth

新增 `langgraph` 和 checkpoint 包会增加依赖面。

缓解：

- 先使用 SQLite checkpointer，避免第一阶段再引入额外基础设施。

## Success Criteria

第一阶段成功的标准是：

- `POST /api/v1/cases/{case_id}/review` 在 `legacy` 和 `langgraph` 两种 runtime 下返回同契约结果。
- 既有 central-agent 测试通过，并新增 graph runtime 测试。
- 新增 runtime 开关，默认仍可保持 `legacy`。
- `console` 无需变更即可继续展示 review 结果。
- `case_timeline` / `corrections` / `cases` 的业务语义未被破坏。

## Implementation Scope

本次计划仅覆盖：

- `central-agent` review runtime
- 依赖、配置、测试、文档、灰度开关

明确不覆盖：

- `edge-agent`
- `console` UI
- `network_analyze` graph 化
- 真正的前端审批界面
- 将整个服务迁移到 LangGraph Agent Server

## References

- LangGraph overview: https://docs.langchain.com/oss/python/langgraph/overview
- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence
- LangGraph human-in-the-loop: https://docs.langchain.com/oss/python/langgraph/human-in-the-loop
- LangGraph checkpointer integrations: https://docs.langchain.com/oss/python/integrations/checkpointers
- OpenAI Agents SDK multi-agent orchestration: https://openai.github.io/openai-agents-python/multi_agent/
- OpenAI Agents SDK handoffs: https://openai.github.io/openai-agents-python/handoffs/
- AutoGen Swarm: https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/swarm.html
- AutoGen GraphFlow: https://microsoft.github.io/autogen/dev/user-guide/agentchat-user-guide/graph-flow.html
