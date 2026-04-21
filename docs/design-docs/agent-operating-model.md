---
name: agent-operating-model
description: Tanwei 协作模型索引 -- 指向 agent-harness 和 core-beliefs 的唯一补充
type: project
---

# Agent Operating Model

> 本文档的角色已合并至以下两份文档：
> - **路由、ownership、协作规则**: `docs/references/agent-harness.md`
> - **架构红线与资源约束**: `docs/design-docs/core-beliefs.md`
>
> 本文件仅保留两者未覆盖的补充说明。

## Default Workflow

1. 用户任务默认先进入 `lead-agent`
2. `lead-agent` 明确 `task / scope / constraints / acceptance`
3. 方案不稳或需求发散时，先调用 `brainstorm-architect`
4. 派发到对应执行 agent
5. 实现完成后交给 `evaluator-agent`
6. 通过后由 `doc-gardener` 更新知识库与计划状态

See also: `docs/references/agent-harness.md` sections 3-5 for full routing and ownership details.
