# Central 架构

## 职责

`central-agent` 是中心认知层，不是边缘检测服务。它接收结构化 event package，维护 case/memory/correlation，并通过 LLM tool loop 做调查、复核和动作编排。

Loop：

```text
ingest -> assign -> remember -> correlate -> investigate -> adjudicate -> advise -> resolve
```

`CentralAgentRunner` 按 intent 选择工具白名单和循环上限。

| 阶段 | 说明 |
|------|------|
| `ingest` | 校验并存储 event package |
| `assign` | 判断新建、attach 或 merge case |
| `remember` | 写入 cases、case_events、case_timeline、corrections |
| `correlate` | 基于 host、IOC、五元组、时间窗口、edge 分布建立关联 |
| `investigate` | 只读工具读取 posture、history、correlation、edge context |
| `adjudicate` | confirm/correct/request_more_context，必要时 action dispatch |
| `advise` | 面向 console chat 的只读态势问答 |
| `resolve` | 写入最终标签、置信度、理由和 correction |

Event ingest 使用递归 raw-field guard 和 `EventPackageIn` 结构校验；重复
`event_id` 返回冲突且不重复写入。Case 查询提供 detail、timeline、action ledger
和 correction 记录。

## 记忆策略

central 不依赖单次长 prompt 记忆历史。跨调用连续性来自数据库：

- `cases`
- `case_events`
- `case_timeline`
- `corrections`
- report archive

LLM 上下文由 retrieval/correlation/case view bundle 组装。长上下文模型可以容纳更完整的 bundle，但结构化 memory 才是系统真源。

External LLM 未配置时显式返回 unavailable/degraded；已配置时只允许
`model`、`temperature`、`messages`、`tools`、`response_format` 出境，单消息默认
上限 16 KiB，总 payload 默认上限 64 KiB。

## 审计事件

关键 timeline 类型包括：

- `event_ingested`
- `tool_executed`
- `context_requested`
- `edge_action_dispatched`
- `case_reviewed`
