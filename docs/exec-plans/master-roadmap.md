---
name: tanwei-master-roadmap
description: 探微从当前基线迁移到端云协同自主调查与响应系统的总路线
type: roadmap
status: active
updated_at: 2026-08-11
---

# 探微 Master Roadmap

## 目标与边界

本路线把[架构深审](architecture-deep-review.md)转为可验证迁移顺序。目标不是一次性重写系统，而是在持续可运行、可回滚、声明不超过证据的前提下，逐步建立：可信 Edge 检测、Central 领域内核、自主调查、选择性多 Agent 和受控学习脚手架。

本文件只决定阶段结果、依赖和证据门。每个 Milestone 进入执行窗口后，才进行 bounded JIT Research 并编写 Development Spec。

## 全局不变量

- Edge 在 Central 不可用时仍完成本地检测闭环。
- 原始 pcap、payload、raw bytes 和完整 packet hex 默认不进入 Central 或外部 LLM。
- MiniCPM5-1B Edge 模型只产生 ModelPrediction；确定性 runtime 负责 Signal、Event、路由和 provenance。
- Central Agent Execution Kernel 不拥有安全事实、Case 状态或动作权限。
- 调查失败、工具失败和证据缺失必须显式保留，不能改写成 `Normal` 或确定结论。
- 生产模型禁止在线自更新；Correction 和 agent 产物默认是不可信 Learning Candidate。
- Current Truth 只描述已验证行为；目标能力在 Milestone 通过后才晋升。

## 证据门

每个 Milestone 必须同时回答：

1. 相对上一可运行基线新增了什么可观察能力？
2. 契约、故障、降级、隐私和回滚是否成立？
3. 哪一级证据已经取得，哪些仍是 Evidence Debt？
4. 收益是否覆盖新增的延迟、资源、复杂度和运营负担？
5. 是否存在更简单方案达到同一结果？

证据语义沿用：Method-Reproduced → Lab-Generalized → Scenario-Validated → Shadow-Validated。没有现场环境时，最高只能声明实际取得的等级，不用理论成果代替生产证据。

## 依赖图

```text
MS-00 契约与证据基线（validated）
  |-> MS-01 Edge MiniCPM5-1B 可信模型基线（当前 active）
  `-> MS-F0 跨 Roadmap 前置基础工程（validated）

MS-01 + MS-F0/FND-01,FND-04
  -> MS-02 Edge 多路径检测闭环
    + MS-F0/FND-02
      -> MS-03 Central Domain / Policy Kernel
        + MS-F0/FND-03
          -> MS-04 Investigation Memory / Graph / Context
            + MS-F0/FND-03
              -> MS-05 Central Agentic Runtime
                + MS-F0/FND-04
                  -> MS-06 选择性多 Agent
                    + MS-F0/FND-04
                      -> MS-07 受控学习脚手架（条件激活）
```

迁移验收顺序仍保持 Edge 效果优先。MS-F0 只抽取不依赖模型产物、默认兼容/dry-run/read-only/shadow/offline 的低返工基础；它不提前关闭 MS-02～MS-07 的产品证据门。仓库同一时间最多一个 active Milestone；Milestone 内部可并行委托写集独立的实现分支。

## Milestone 总表

| ID | Milestone | 可验证结果 | 主要放行证据 |
|---|---|---|---|
| MS-00 | [契约与证据基线](roadmaps/00-contract-evidence-baseline.md) | 领域语义、威胁覆盖、评估资产和迁移边界可执行 | 契约测试 + System Scenario v0 + 当前基线报告 |
| MS-01 | [Edge MiniCPM5-1B 可信模型基线](roadmaps/01-edge-model-baseline.md) | TrafficLLM-aligned MiniCPM5-1B ModelPackage 可复现、可比较、可回滚 | 方法复现 + 隔离数据评估 + 成本基线 |
| MS-F0 | [跨 Roadmap 前置基础工程](roadmaps/f0-cross-roadmap-foundations.md) | 运行时可靠性、兼容 Domain seam、Context/Eval shadow 与 artifact lineage 可机械验证 | 单元/契约/场景 mechanics + 回滚 |
| MS-02 | [Edge 多路径检测闭环](roadmaps/02-edge-multipath-runtime.md) | 单一硬过滤改为保留证据的多路径 Event 生成 | Scenario 对照 + 故障/过载降级 + 本地闭环 |
| MS-03 | [Central Domain / Policy Kernel](roadmaps/03-central-domain-kernel.md) | Case/Incident、Session、策略和出境边界成为确定性领域真源 | 状态机/权限/出境测试 + 恢复与审计 |
| MS-04 | [Investigation Memory / Graph / Context](roadmaps/04-investigation-context-substrate.md) | 分层记忆、双图投影和 JIT 查询成为可重建调查基座 | 重建/隔离/检索测试 + current runner 场景 |
| MS-05 | [Central Agentic Runtime](roadmaps/05-central-agentic-runtime.md) | 自主调查 runtime 经 Shadow 对照后作出明确晋升决定 | Agent Eval + 恢复/安全/成本对照 |
| MS-06 | [选择性多 Agent](roadmaps/06-selective-multi-agent.md) | 仅在证明净收益的 Case 场景启用受限 sub-agent | 单/多 Agent 对照 + Delegation/Artifact 审计 |
| MS-07 | [受控学习脚手架](roadmaps/07-controlled-learning-scaffolding.md) | 回流、lineage、challenger 和晋升/回滚契约可用但不自动训练 | lineage 重放 + 污染隔离 + promotion 演练 |

## 全局停止条件

出现以下任一情况，不进入下一 Milestone：

- 关键结论只能由同源训练/测试数据支撑；
- 新架构降低安全覆盖却无法从审计采样中发现；
- 数据出境、动作权限或事实写入边界不可机械验证；
- 新能力无法在模型/外部 API/Central 故障时安全降级；
- 没有可执行的回滚路径，或兼容层没有删除条件；
- 复杂度增长没有可测量的效果、成本或运营收益。

Milestone 可以以“候选方案未晋升”完成验证；失败证据属于有效结果，不得为了维持路线叙事强行上线。

## Roadmap 治理

- 本 Roadmap 已于 2026-08-05 获用户确认并转为 `active`；MS-00 于 2026-08-09 验证关闭。
- 2026-08-10 用户继续手动探索 MS-01 外部训练环境；MS-01 转 `blocked`，解除条件是回填环境事实和 approval blockers。
- 2026-08-10 用户批准四个低返工前置开发包；MS-F0 成为当前唯一 active Milestone。
- 2026-08-11 MS-F0 Validation 关闭；用户确认 ModelScope A10 环境并授权本地最小训练验证，MS-01 恢复为当前唯一 active Milestone。
- 只允许通过显式 Decision Log 调整顺序、拆分或合并 Milestone。
- Milestone 退出时必须保存 Validation、更新 Current Truth、登记 Evidence Debt，并前移 active pointer。
- MS-07 是未来范围；只有 MS-00–MS-06 稳定且回流数据边界可验证时才激活。
- Roadmap 完成表示迁移证据闭环完成，不表示系统已覆盖所有网络威胁。

## Decision Log

- `2026-08-10`：把“验收顺序”与“代码硬依赖”拆开；新增 MS-F0，但不改变 MS-02～MS-07 的最终退出门。
- `2026-08-10`：MS-F0 完成后优先恢复 MS-01；若用户已取得环境证据，可通过新的显式决定调整恢复时点。
- `2026-08-11`：MS-F0 完成后按原顺序恢复 MS-01；G0 本地 1-step harness smoke 通过后进入 A10 G1 pilot。
