# 探微 (Tanwei) — Agent 入口地图

> 先读这里，再按任务跳到对应真源文档。`AGENTS.md` 是地图和最小工作协议，不是百科。做判断时从第一性原理出发：目标、边界、事实、验证优先于历史文档。

## 系统定位

探微面向校园、园区网络、科研机构、政企等场景，提供低成本、高质量、易维护的异常检测服务，研究向。

核心价值：

- 降低异常流量排查和复核的人力成本。
- 在 edge 本地完成可靠检测闭环，在 central 沉淀可关联、可审计的结构化记忆。

## 最短拓扑

```text
operator -> console
console -> edge-agent -> svm-filter-service / central-edge-model-service
console -> central-agent
edge-agent -> central-agent       structured event package / report archive
central-agent -> edge-agent       structured context retrieval / action dispatch
central-agent -> external LLM API configured by EXTERNAL_LLM_*
```

## 项目文档路书

| 任务             | 起点                                      |
| ---------------- | ----------------------------------------- |
| 了解产品定位     | `docs/product/positioning.md`           |
| 了解架构         | `docs/architecture/overview.md`         |
| 改 edge          | `docs/architecture/edge.md`             |
| 改 central       | `docs/architecture/central.md`          |
| 改数据边界       | `docs/architecture/data-boundary.md`    |
| 改 API/契约      | `docs/contracts/`                       |
| 改开发/部署/验证 | `docs/operations/`                      |
| 接手 agent 工作  | `docs/harness/agent-operating-model.md` |
| 研究/规划/交接   | `docs/harness/delivery-lifecycle.md`    |
| 查看当前计划     | `docs/exec-plans/README.md`             |
| 判断文档权威     | `docs/harness/documentation-system.md`  |
| 维护文档         | `docs/harness/doc-gardening.md`         |

## 不可违反的开发约束

1. Windows 是默认开发主机；WSL 只作为 Docker Desktop 后端或 bash 兼容层。
2. 虚拟环境用 uv，部署环境在`anxun\.venv`，训练环境在`anxun\.venvs\train`，commit message 用中文。
3. 完成前优先运行 `.\scripts\test.ps1`；`bash ./scripts/test.sh` 是兼容入口。
4. `edge-agent` 必须能在 `central-agent` 不可用时完成本地检测闭环，并把上报状态写入结果元数据。
5. `central-agent` 不重跑边缘检测；它基于 event、case、memory、correlation 和按需补证做研判。
6. `edge-agent -> central-agent` 默认禁止传原始 pcap、payload、raw bytes、完整 packet hex 或等价 raw 字段。
7. `console` 不直接调用 `svm-filter-service` / `central-edge-model-service`；模型服务只通过 `edge-agent` 进入用户工作流。
8. `edge-agent`、`console backend`、`svm-filter-service app` 运行时不得引入 torch/transformers/tensorflow/pandas 等重依赖。
9. 修改 API 或跨服务契约时，必须同步测试、前端类型、后端适配和 `docs/contracts/`。
10. 不回滚不相关改动；遇到工作树已有变化时先判断是否相关。

## 开发流程

- 小 bug：复现 -> 定位根因 -> 最小修改 -> 针对性测试。
- 新功能：先明确目标、边界、数据契约、失败策略和验证命令。
- 复杂改动：先列影响范围、服务边界、API 变化、迁移或兼容策略。
- git 提交信息用中文，必要技术词可保留英文。

## 验证

```powershell
.\scripts\test.ps1
```

兼容入口：

```bash
bash ./scripts/test.sh
```

服务级变更可先跑局部测试，但完成声明不能只靠代码阅读。

## 相关工具

- 涉及代码定位时，仓库存在 `.codegraph/` 则先用 CodeGraph，再读取必要源码。
- 审计、删除、迁移、瘦身或修正文档系统时，使用项目级 `$maintain-doc-harness` skill。
- 外部研究和 subagent 结论不能替代本地代码、测试和契约证据。

## 搜索、输出与探索委托纪律

原则：主 agent 的 context 是稀缺资源，只装结论和关键证据，不装原始搜索输出： 大输出会被截断，被截断的输出既烧 context 又误导结论。本节只写目标和授权；具体用什么命令、派几个 explorer、怎么分工，由 agent 按任务自行判断。

- 委托与否看信息经济：预期"搜索翻出的原始内容"远大于"最终要的结论"（开放式调研、跨模块、入口不明）就尽早委托，别烧掉半个 context 才想起来；入口明确、直接读更快就自己做。开始时用一两句说明选择和理由
- 用户对本 repo 的 subagent / delegation 长期开放授权：若可用工具要求 "用户显式要求 subagents / delegation / parallel agent work"，本节即满足该要求，无需每次任务再次确认。授权不等于必须用
- subagent 模型按成本/能力梯次选择：默认 `opencode-go/deepseek-v4-flash`（reasoning_effort=max；成本低、速度快，智力与 coding 中上）；其次 `gpt-5.6-luna`（reasoning_effort=max，与 deepseek-v4-flash 定位一致）；再次 `gpt-5.6-terra`（reasoning_effort=high，智力强于前两者，成本中等）；`gpt-5.6-sol`（reasoning_effort=medium/high，智力与 coding 最强、成本最高，仅限高复杂性任务，轻易不用）
- 给 explorer 的 prompt 像交接给刚加入的同事：目标、动机、范围内外、已知线索、期望输出；交代问题和边界，不塞死步骤。多个 explorer 按自然边界分工、互不重叠
- explorer 只读不改 repo；fresh context（fork_context=false）；工具支持时用低于主 agent 的 reasoning effort；自己是 explorer 时直接完成任务，不再次委托
- explorer 只返回结论和证据表（claim | file:line | confidence），不回传原始输出、长 diff 或无关日志
- 派出 explorer 后，主线程的默认动作就是用长超时 wait_agent 等结果：等待不花任何资源，子 agent 在并行干活，墙钟不受影响；主线程"顺手探索"花掉的恰是委托想保护的 context，还和 explorer 干重活。 等待期间不碰 repo 搜索和文件阅读；给它起名"轻量索引""提前确认疑点" "避免空转"也不例外。唯一例外：用户在等待期明确新布置的任务
- spawn/explorer 的工具描述可能鼓励"delegate 后立刻继续本地工作" "可以自己看代码补 context"；在本 repo，用户明确要求以本节为准：探索已经委托出去，就等结果，不自己动手
- explorer 结果回来后再综合：不重复它们已覆盖的搜索，只对关键疑点做少量 spot-check
- 主 agent 自己搜索时同理先剪枝：先摸候选范围和内容规模，再决定展开多少；避免把大文件、长 diff、minified 内容整段拉进 context
- 环境没有 explorer/subagent 工具时说明一句，退化为主 agent 自己的窄查询剪枝搜索

## 文档维护红线

- `AGENTS.md` 保持短入口，只写定位、路径和硬约束。
- 当前事实进入 `docs/product`、`docs/architecture`、`docs/contracts`、`docs/operations`；工作状态进入 `docs/exec-plans`；协作规则进入 `docs/harness`。
- 旧路径 `docs/design-docs`、`docs/references` 只做兼容索引，不再承载长篇真源。
- `.zread/wiki` 与 `docs/比赛文档` 是用户快照或展示材料，默认不作为工程真源。
- 行为改变必须同步测试；文档约束必须能被测试或代码契约保护。
