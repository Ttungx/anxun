---
name: architecture-deep-review
description: 探微已接受上层架构方向的短入口
type: decision-record
status: converged-draft
updated_at: 2026-08-13
---

# 上层架构深审结论

完整研究过程只保留在 Git history 与本地归档，不再进入默认仓库上下文。当前执行顺序以 [Master Roadmap](master-roadmap.md) 为准，当前行为以 `docs/product`、`docs/architecture`、`docs/contracts`、`docs/operations` 为准。

保留的方向约束：

- 产品主链是 Observation → Signal → Event → Case → Incident → Action/Outcome；模型标签不直接拥有安全事实。
- Edge 保持本地闭环；Central 负责跨事件调查；原始流量默认不进入 Central 或外部 LLM。
- 模型、工具和 agent 输出必须保留 provenance、不确定性、失败与回滚。
- 单 Central Investigator 为默认；多 Agent 与持续学习只能按证据逐阶段晋升。
- Current Truth、Accepted Target、Execution、Debt 与历史快照不得互相冒充。
