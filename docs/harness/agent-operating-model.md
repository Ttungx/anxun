# Agent 工作模型

本仓库按 harness engineering 思路组织：把 agent 需要的上下文版本化到 repo，把入口保持短，把约束做成测试。

参考：[OpenAI Harness engineering](https://openai.com/index/harness-engineering/)

## 工作顺序

1. 读 `AGENTS.md`，确认硬约束。
2. 按任务进入对应真源文档。
3. 用测试和代码确认当前事实。
4. 修改最小必要文件。
5. 跑局部验证，必要时跑 `.\scripts\test.ps1`。
6. 更新受影响文档和契约测试。

## 文档读取原则

- `AGENTS.md` 是地图，不是完整说明书。
- `docs/product` 回答为什么做。
- `docs/architecture` 回答系统如何分层。
- `docs/contracts` 回答服务之间传什么。
- `docs/operations` 回答怎么运行和验证。
- `docs/harness` 回答 agent 如何协作和维护上下文。

## 输出原则

- 不把历史假设当事实。
- 不靠单次长 prompt 承载系统记忆。
- 不把大段背景塞进入口文件。
- 重要约束要能被测试或代码契约保护。
