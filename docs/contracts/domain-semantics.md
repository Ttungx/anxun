# Domain semantics and compatibility contract

本文是当前已实现行为的契约，不把未来目标对象写成生产 schema。目标语言和迁移顺序见 MS-00 Development Spec。

## Current → target mapping

| 当前实现 | 当前责任 | 目标语言关系 | MS-00 约束 |
|---|---|---|---|
| Edge flow/threat | Edge 对流和模型结果的本地结构化表示 | `Observation` 的输入证据 | 保留 model provenance，不创建独立 Observation 表 |
| Edge `Incident` | 按 `final_label`、目标端口/IP 聚合多个 threat 的行为/展示对象 | 未来 `Incident` 候选 | 不改名、不改变聚合粒度和 ID |
| Central event package / `EventPackageIn` | 一次检测任务上报的单主 threat 结构化包 | 当前兼容 `Event` | 不改变 `event_id`、每任务构造规则或 409 幂等 |
| Central `Case` | 持久化事件集合、状态、timeline、action 和 correction | `Case` | 当前状态基线不是目标状态机 |
| Central timeline/review/correction | 调查、裁决、纠正和动作审计 | `Incident` adjudication / `Outcome` provenance | 继续由 Case/Correction 真源记录 |
| Edge/Central action | Central 派发、Edge 执行和确认 | `Action` | Central action 集合必须是 Edge 支持集合的子集 |

`Signal`、目标生产 `Incident`、`Outcome` 和分级 `Policy` 尚未作为独立生产对象实现。MS-00 只固定兼容关系、证据边界和 owner，不提前创建这些 schema。

## Label provenance

Edge event package 的 `event.edge_assessment` 保留以下当前字段：

- `llm_raw_label`：模型返回并经分类契约归一化的 label；
- `final_label`：guardrail 前/后的当前最终 label；
- `parse_status`、`guardrail_candidate`、`guardrail_adjusted`、`final_reason`：解析和 guardrail provenance；
- `edge_label`：现有兼容字段，继续作为当前 Edge assessment label；
- `event.local_context.refined_label`、`refined_confidence`、`classification_reason`：行为规则 refinement；
- Central adjudication：由 Case 的 `final_label`、`final_confidence`、`resolution_reason`、review timeline 和 correction record 记录，不回写成 Edge 模型事实。

解析失败可以 fail-closed 为 `Suspicious`，但 `parse_status` 和失败原因必须保留；失败不得被解释为“已证明恶意”。

## Compatibility invariants

- Edge `Incident` 与 Central `Event` 粒度不同，不能机械改名。
- 当前 Event package 仍只允许结构化情报；raw pcap、payload、raw bytes、完整 packet hex 和完整 L7 内容默认禁止。
- Central 不重跑 Edge 检测；它消费 Event、Case、timeline、correlation 和按需结构化补证。
- `ack_at` 是当前 action wire field；前端不得重新引入 `acknowledged_at`。
- MS-00 不创建生产 Signal/Incident/Outcome schema，不改变自动合案行为，不引入 Policy Engine 或在线学习。
