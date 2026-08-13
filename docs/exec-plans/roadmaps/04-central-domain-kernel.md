---
name: ms04-central-domain-policy-kernel
description: 建立拥有事实、状态、权限、出境和审计的 Central Security Domain Kernel
type: milestone
status: validated
updated_at: 2026-08-13
---

# MS-04：Central Domain / Policy Kernel

## 关闭范围（2026-08-13）

本 Milestone 以 **WP0 Policy enforce 门** 关闭，不是完整 Domain Kernel。

已验证：`CENTRAL_DOMAIN_POLICY_ENFORCE` 默认 false；enforce 且 deny 时不写 store；HTTP/agent 检查 `DomainResult.ok`。

未晋升（[TD-032](../tech-debt.md)）：完整 Case/Incident 状态机、Investigation Session 跨进程恢复、A0–A5 权限矩阵、Policy 默认 enforce。

产品退出门仍有效。后续不得把本次关闭写成「Domain 已替换 current runner」。

## 可验证结果

Central 的事实、Case/Incident 生命周期、Investigation Session、Resolution Policy、动作授权和数据出境由确定性领域内核管理，为当前 runner 与未来 Agent runtime 提供稳定边界。

## 依赖

- MS-00 的领域、威胁、证据与权限语义；
- MS-03 的类型化 Event、Signal provenance 和 EvidenceRequest；
- MS-F0 的兼容 DomainCommand、Session、Policy dry-run、audit/egress seam；
- 当前 Central case、memory、correlation、action 和 audit 基线。

## 范围

- Observation/Signal/Event/Case/Incident/Action/Outcome 的权威生命周期；
- Investigation Session 的计划、假设、引用、预算、checkpoint 与终止原因；
- Resolution Policy、A0–A5 权限和确定性 Policy Engine；
- 外部 LLM 出境、敏感度、trust 与 provenance 契约；
- 失败、重试、幂等、审计和恢复状态。

## 非目标

- 不在本阶段替换 current runner；
- 不在本阶段引入 Graph 存储或完整 JIT Context；
- Agent/LLM 不能直接写权威事实或越过状态机；
- Policy Engine 不负责模型推理或调查规划。

## JIT Research 问题

- 当前 case/correlation/action schema 如何迁移而不丢审计历史？
- Resolution Policy 需要哪些证据、反证和字段完备性门？
- A0–A5 如何映射现有动作且保持默认最小权限？
- 外部 API 调用前后的出境过滤和引用回连在哪里强制？

## 退出门

- Case/Incident 状态只能通过受控领域命令与 Policy 转换；
- Investigation Session 可跨 LLM 调用和进程失败恢复；
- 外部 LLM 无法获得禁止原始数据，所有出境内容可审计；
- A3 以内自动化与 A4/A5 授权边界通过负向测试；
- 现有 Central 用户路径在迁移期保持兼容且有明确回滚。

## 风险与回滚

最大风险是把数据库重构和 Policy 一次性切换。Development Spec 必须按领域状态、Session、策略分可验证切片；旧读取路径可短期兼容，但只允许一个事实写入真源。

## 晋升位置

通过后更新 Central 架构、Case/Incident/Session、action/policy、外部出境和运维契约。
