# Domain semantics and compatibility contract

本文只定义生产域语义和兼容边界，不把未来目标对象写成生产 schema。

## Current → target mapping

| 当前对象 | 当前责任 | 目标语言关系 | 兼容约束 |
|---|---|---|---|
| Edge flow/threat | Edge 对流和模型结果的本地结构化表示 | `Observation` 的输入证据 | 保留 model provenance，不创建独立 Observation 表 |
| Edge `Incident` | 按 `final_label`、目标端口/IP 聚合多个 threat 的行为/展示对象 | 未来 `Incident` 候选 | 不改名、不改变聚合粒度和 ID |
| Central event package / `EventPackageIn` | 一次检测任务上报的单主 threat 结构化包 | 当前兼容 `Event` | 不改变 `event_id`、每任务构造规则或 409 幂等 |
| Central `Case` | 持久化事件集合、状态、timeline、action 和 correction | `Case` | 当前状态基线不是目标状态机 |
| Central timeline/review/correction | 调查、裁决、纠正和动作审计 | `Incident` adjudication / `Outcome` provenance | 继续由 Case/Correction 真源记录 |
| Edge/Central action | Central 派发、Edge 执行和确认 | `Action` | Central action 集合必须是 Edge 支持集合的子集 |

`Signal` 目前只在 SEQ_CLS 与多路径脚手架中以 `shadow_only` 本地记录存在，不进入生产 Event admission 或 Central。Central 已有默认关闭的 Policy enforce 门，但完整 Case/Incident 状态机、`Incident`、`Outcome` 和 A0–A5 分级 Policy 仍未实现。

## Label provenance

Edge assessment 字段、解析失败与 guardrail 语义由 [Event Package 契约](event-package.md)定义。Central adjudication 由 Case 的 final label/confidence/reason、review timeline 和 correction 记录，不回写成 Edge 模型事实。

## Compatibility invariants

- Edge `Incident` 与 Central `Event` 粒度不同，不能机械改名。
- 当前 Event package 仍只允许结构化情报；具体禁止字段见[数据边界](../architecture/data-boundary.md)。
- Central 不重跑 Edge 检测；它消费 Event、Case、timeline、correlation 和按需结构化补证。
- `ack_at` 是当前 action wire field；前端不得重新引入 `acknowledged_at`。
- 生产边界不包含 Signal/Incident/Outcome schema 迁移、自动合案行为变更、Policy Engine 或在线学习。
