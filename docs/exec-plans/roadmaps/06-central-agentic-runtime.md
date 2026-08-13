---
name: ms06-central-agentic-runtime
description: 以 Shadow 对照建立可恢复、假设驱动的 Central Agentic Runtime
type: milestone
status: validated
updated_at: 2026-08-13
---

# MS-06：Central Agentic Runtime

## 关闭范围（2026-08-13）

本 Milestone 以 **shadow-eval 脚手架** 关闭，不是 pi-agent-core 替换。

已验证：默认关闭的 runner shadow-eval、JSONL 对照账本、同案首末对照报告。

未晋升（[TD-034](../tech-debt.md)）：pi-agent-core、净收益对照、hypothesis/abstain/resume 语义。

后续不得把本次关闭写成「Agent Kernel 已替换 current runner」。

## 可验证结果

建立不拥有领域真源的 Agent Execution Kernel，使 Investigator 能主动形成假设、识别信息缺口、选择工具、渐进补证、外化发现、重规划和安全停止；通过 Shadow 对照后明确决定是否以 pi-agent-core 替换 current runner。

## 依赖

- MS-04 的 Security Domain Kernel、Investigation Session、Policy 和审计；
- MS-05 的分层记忆、Graph 查询、Context Compiler 和 Evidence Capsule；
- 稳定的 Case Eval、场景证据与外部 LLM 出境边界；
- MS-F0 的 frozen Case Eval mechanics、trace normalizer 和 artifact identity；
- pi-agent-core 的当前能力、集成成本和许可事实经 JIT Research 复核。

## 范围

- TypeScript pi-agent-core Shadow Investigator；
- 调查语义 capability catalog 与类型化工具；
- pi Session 与 Investigation Session 的 checkpoint/ref 关联；
- Context Compiler、ContextFrame、Reference Map 和 Evidence Capsule；
- JIT bootstrap/pull、M2 investigation memory 写回、compaction 与 Context Metabolism；
- hypothesis、support/refute、budget、abstain、resume 和 terminate；
- current runner 与 shadow runner 的同 Case Eval 对照；
- 通过门后的单向迁移或未通过时的明确停止决定。

## 非目标

- pi runtime 不拥有 Case、事实、Policy 或动作权限；
- 不接入完整 pi-coding-agent 或通用编码工具；
- 不永久维护 RPC 双 runner；
- 不以工具调用次数、轨迹长度或“看起来像 agent”作为成功指标。

## JIT Research 问题

- pi-agent-core 相对当前 runner 带来的实际执行、恢复和维护收益是什么？
- TS/Python 边界、进程模型、故障域和观测契约如何最小化？
- ContextFrame 的预算、引用展开和驱逐策略如何建立基线？
- Case Eval 如何允许多条正确轨迹，又能评估证据、停止、安全和成本？
- 哪些失败应恢复、弃权、降级或终止？

## 退出门

- Shadow Investigator 在冻结 Case Eval 上相对 current runner 有明确净收益；
- 事实写入、状态转换、动作和出境仍只能经 Domain Kernel；
- 中断、超时、模型失败、工具失败和 context 压缩后可恢复；
- 结果包含证据引用、反证检查、完整性和终止原因；
- 成本、延迟和外部 API 风险在已批准预算内；
- 作出“晋升 pi”或“保留 current runner”的单一决定，不留下永久双内核执行路径。

## 风险与回滚

若 pi 只增加框架复杂度而无效果收益，Milestone 仍可用“不晋升”结论验证完成。Shadow 路径不得改变生产 Case；晋升采用可逆流量切换和旧 runner 回滚窗口。

## 晋升位置

通过后更新 Central agent runtime、工具、context、session、failure/recovery、评估和部署真源；框架对照材料保留在 Validation。
