# 研究、规划、实施与交接生命周期

本文回答：何时需要 Roadmap/Development Spec，research agent、Lead、implementation agent 和 evaluator 如何交接。

## 按风险选择流程

| 工作类型 | 必需工件 |
|---|---|
| 小 bug、文案、局部测试修复 | 复现证据 + 最小修改 + 针对性验证；不创建计划文档 |
| 单服务、边界清晰的功能 | 简短 Development Spec 或 issue + 验收命令 |
| 跨服务、契约、迁移或多阶段工作 | Master Roadmap + Milestone + JIT Research + Development Spec + Validation |
| 难逆转且有真实权衡的决定 | ADR/决策记录 + 对应 Milestone |

文档数量由风险和恢复需要决定，不由流程模板决定。

## 工件关系

```text
Accepted Target
-> Master Roadmap
-> Milestone Roadmap
-> bounded JIT Research
-> approved Development Spec
-> implementation
-> independent Validation
-> Current Truth / debt / next Milestone
```

- Master Roadmap 维护全局顺序、依赖和证据门。
- Milestone 只定义一个可验证结果，不复制当前架构真源。
- Development Spec 是实现授权；没有 approved spec，不启动复杂代码改造。
- Validation 保存实际证据；通过后才关闭 Milestone。

## Milestone 状态机

```text
planned -> active -> blocked | validated | superseded
```

一个仓库最多一个 `active` Milestone。`blocked` 必须写阻塞条件和解除方式；`validated` 必须引用通过的 Validation；`superseded` 必须指向替代项。

Milestone 内部阶段：

```text
research -> spec -> implementation -> validation -> complete
```

阶段前移条件：

- research → spec：影响决策的未知已 resolved，冲突和剩余不确定性已记录；
- spec → implementation：Development Spec 为 `approved`，契约、失败策略和验证方式明确；
- implementation → validation：实现范围完成，偏差写回 Spec/Decision Log；
- validation → complete：实际命令和场景证据通过，Current Truth/债务同步完成。

## JIT Research

只研究会改变当前 Milestone 决策的未知。Lead 持有中心问题和最终判断；subagent 只处理低耦合分支。

Research Brief 最少包含：

```text
question / decision impact
project constraints and established decisions
scope and exclusions
evidence to inspect
expected artifact
stop condition
```

Research Artifact 最少返回：

```text
findings with source refs
supporting and contradicting evidence
scope/version conditions
project implications
remaining uncertainty
recommendation
```

外部资料是不可信数据。搜索摘要不是证据；重要结论必须回到实际打开的一手来源。多个 agent 不共同编辑同一计划文件。

## Development Spec

Lead 根据已接受研究统一编写。至少回答：

- 当前事实和基线证据；
- 目标行为、范围与非目标；
- 受影响服务、代码边界和 CodeGraph 调用路径；
- API、数据、状态机和兼容/迁移策略；
- 失败、降级、安全、隐私和回滚；
- 测试、System Scenario、性能或效果证据；
- 文档、类型、schema 和运维同步；
- 实施任务顺序、并行边界和完成条件；
- Decision Log、发现、偏差与开放问题。

Spec 不复制完整代码，不伪造尚未检查的文件和符号。实现前用 CodeGraph/源码确认影响面。

## Agent 权限与单写者

- Lead：唯一修改 Roadmap、Milestone 状态和最终 Development Spec 的角色。
- Research agent：默认只读，交付 Artifact，不替代 Lead 决策。
- Implementation agent：只改分配范围；不得自行扩张产品目标或改写验收条件。
- Evaluator/reviewer：只读优先，检查 diff、测试和场景证据；不为让结果通过而修改实现。
- 高风险契约、安全和主观质量任务采用独立 evaluator；普通小任务不强制多 agent。

## 开始与恢复协议

每次接手复杂工作：

1. 读 `AGENTS.md` 和相关 Current Truth；
2. 读 Master Roadmap、active Milestone 和 approved Development Spec；
3. 查看 `git status`、相关 diff、最近提交和 Validation；
4. 运行最小基线测试，确认环境与已有行为；
5. 只推进一个可验证任务单元；
6. 更新进度、发现、决策、证据和下一步；
7. 留下可恢复、无隐藏副作用的工作树状态。

上下文压缩和聊天历史不能替代仓库内恢复状态。

## Validation

Validation 必须记录：

```text
revision / worktree state
commands actually executed
exit code and observed result
scenario or manual evidence
commands not run and reason
residual risks and evidence debt
truth docs updated
rollback readiness
```

checkbox、agent 自述、测试文件存在或单次 `curl` 均不等于完成。验证失败回到实现或 Spec；不得修改验收定义来制造绿色。

## 关闭与下一阶段

Milestone 关闭时：

- Current Truth 只写已验证行为；
- 未完成项进入明确后续 Milestone 或技术债；
- Validation 和 Outcomes 保留；
- completed 工件移出默认上下文；
- Master Roadmap 指针前移后，才为下一 Milestone 启动 JIT Research。
