---
name: ms05-investigation-context-substrate
description: 建立分层记忆、双平面图和 JIT Context 调查基座
type: milestone
status: validated
updated_at: 2026-08-13
---

# MS-05：Investigation Memory / Graph / Context

## 关闭范围（2026-08-13）

本 Milestone 以 **JIT Context 隔离** 关闭，不是双图或 memory tier。

已验证：可重建的 timeline 展开、默认关闭的 shadow pull、item 级 trust/sensitivity/completeness。

未晋升（[TD-033](../tech-debt.md)）：Factual/Hypothesis Graph、M0–M4、current runner JIT 对照。

后续不得把本次关闭写成「调查图已上线」。

## 可验证结果

在不替换 current runner 的前提下，建立可重建、可引用、可隔离事实与假设的调查知识基座，使当前和未来 Investigator 都能按需检索而非预装完整 Case 上下文。

## 依赖

- MS-04 的权威领域真源、Investigation Session、出境策略和审计；
- MS-03 的 Event/Signal provenance 与 Edge EvidenceRequest；
- MS-F0 的只读 Context/Eval shadow、引用对象和 artifact manifest 基础；
- 当前 memory/correlation/CaseViewBundle 的行为和性能基线。

## 范围

- memory tier M0–M4 的分层、写入权限、过期和晋升边界；
- 可重建 Factual Graph 与隔离 Hypothesis Graph；
- Derived Claim、support/refute、valid time、recorded time、NetworkIdentity 与 Asset；
- 稳定类型化 Graph/Memory 查询，不绑定具体图存储技术；
- Context Compiler、ContextFrame、Reference Map 和 Evidence Capsule；
- trust、sensitivity、egress、completeness、budget 和裁剪记录；
- current runner 对 JIT bootstrap/pull 的兼容接入与对照。

## 非目标

- Graph 不成为第二事实库，删除投影必须可从领域真源重建；
- Agent 不能通过写图绕过领域状态机；
- 不在本阶段引入 pi-agent-core 或多 Agent；
- 不把 memory tier M2 调查记忆自动晋升为 M3 Institutional Knowledge。

## JIT Research 问题

- 当前 memory/correlation 数据中哪些是事实、Derived Claim 或展示缓存？
- 哪些关系值得投影，何时用关系表/索引已足够而无需图数据库？
- 类型化查询怎样覆盖身份、时间、关联、反证和证据引用？
- ContextFrame 的最小 bootstrap、展开轴、预算和裁剪语义是什么？
- 如何以 current runner 验证 JIT Context 收益，避免把框架收益与模型收益混淆？

## 退出门

- Factual/Hypothesis 边界、写入权限和 Derived Claim 隔离有负向测试；
- 投影可重建，身份绑定和双时间查询结果可审计；
- ContextFrame 每项内容具有引用、trust、sensitivity 和 completeness；
- current runner 在同 Case 场景中可用 JIT pull 获得所需证据，且上下文/成本不劣于预装基线；
- 存储技术可替换而不改变领域查询契约；
- 失败时可退回 MS-04 的权威领域视图，不损坏事实状态。

## 风险与回滚

最大风险是为“图”而图和过早优化 token。先验证查询与投影语义，再选择最简单存储；JIT 路径以 shadow/feature gate 接入，保留现有 CaseViewBundle 回滚窗口。

## 晋升位置

通过后更新 memory、graph、context、retrieval、identity/time 和出境审计真源；存储对照和 token 实验留在 Research/Validation。
