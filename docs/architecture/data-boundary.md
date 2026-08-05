# 数据边界

## 默认允许

`edge-agent -> central-agent` 默认只传结构化情报：

- event identity、edge_id、flow_id、session_id、reported_at
- 五元组、协议、包数、字节数、时间摘要
- edge 标签、置信度、SVM/LLM 摘要、规则命中、模型版本
- 轻量证据摘要、token、IOC、行为摘要、结构化统计
- `local_context` 中的行为融合标量和 refined label
- `retrieval_handle`（retrieval handle），用于 central 按需回拉结构化补证

## 默认禁止

任意层级均禁止默认进入 central event package：

- 原始 pcap/pcapng 二进制
- 原始 payload
- raw bytes
- packet hex / 完整十六进制包
- 完整 L7 内容
- prompt、模型完整输出、异常栈、本地路径、环境变量、API key

## central-to-edge

central 只能通过 allowlist 请求结构化补证：

- `summary_plus`
- `evidence_plus`
- `correlated_flows`

禁止回拉 raw packet window。

## Central-to-external-LLM

External LLM 只接收结构化消息。请求顶层 allowlist 为：
`model`、`temperature`、`messages`、`tools`、`response_format`；消息角色和字段
也有 allowlist。默认单消息上限为 16 KiB，总 payload 上限为 64 KiB，超限返回
`EXTERNAL_LLM_EGRESS_REJECTED`，不会发出网络请求。
