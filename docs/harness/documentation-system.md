# 文档系统与权威边界

仓库文档面向 agent 决策，不是项目纪念册。每个默认加载的 token 必须帮助 agent 判断：系统现在怎样、什么不能做、下一步允许做什么、需要什么证据。

## 真源

| 工件 | 回答的问题 | 位置 |
|---|---|---|
| Current Truth | 当前承诺、边界、运行与契约 | `product/`、`architecture/`、`contracts/`、`operations/` |
| Master Roadmap | 全局阶段关系与剩余证据门 | `exec-plans/master-roadmap.md` |
| Active Pointer | 当前唯一授权入口 | `exec-plans/active-plan.md` |
| Debt | 尚未解决且会改变工程判断的缺口 | `exec-plans/tech-debt.md` |
| Live Execution | 活跃阶段的 research、spec、validation | `exec-plans/`，仅在需要恢复时存在 |
| Historical | 过去的过程和讨论 | Git history；默认不保留仓库副本 |

`.zread/wiki`、比赛材料和用户快照不是工程真源。

## 单一真源

- 产品承诺进入 `product/`。
- 服务职责、信任边界和降级进入 `architecture/`。
- API、数据、状态机与禁止字段进入 `contracts/`，由类型/schema/测试保护。
- 命令、部署、回滚和验证入口进入 `operations/`。
- 全局顺序进入 Master Roadmap；未解决门进入 debt。
- 代码拓扑、调用者和文件清单由 CodeGraph/源码获取，不写成长期文档。

代码、测试和 Current Truth 冲突时是缺陷或 evidence gap，不能通过改写文档掩盖。

## Agent 效用门

保留一段内容前必须回答：

1. 它会改变 agent 的实现、禁止项、证据要求或下一步吗？
2. 它是否已由更权威的真源、测试、schema、CodeGraph 或 Git history覆盖？
3. 删除后，agent 是否仍能安全行动并恢复必要事实？

三个答案依次为“否 / 是 / 是”时，删除。仅说明“已完成”、重复测试计数、过程叙事、历史 KPI 和文件拓扑都不具备默认上下文价值。

## Execution 生命周期

阶段工件的产生、恢复与退出只由[交付生命周期](delivery-lifecycle.md)定义。Historical 默认由 Git history 承担，不在仓库另建 archive 副本。

## 状态

frontmatter 只服务活跃执行和机械校验。允许类型：`pointer`、`roadmap`、`milestone`、`research`、`development-spec`、`validation`、`debt`、`decision-record`。

- `active-plan.md` 固定 `pointer / active`，不代表存在 active Milestone。
- 仓库最多一个 `milestone / active`。
- 状态只在 frontmatter、Active Pointer 或 Master Roadmap 定义一次；正文不重复“已完成/implemented/passed”叙事。
- 日期表示内容变更，不证明事实或验证结果。

## 机械保护

自动检查入口、链接、frontmatter、唯一 active Milestone、服务验证覆盖和架构红线。测试保护稳定契约，不锁定临时项目管理措辞。
