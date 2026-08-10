---
name: msf0-cross-roadmap-foundations
description: 在 MS-01 外部训练环境探索期间落实低返工的运行时、领域、Context/Eval 与 artifact 基础
type: milestone
status: active
updated_at: 2026-08-10
---

# MS-F0：跨 Roadmap 前置基础工程

## 当前状态

- 用户于 2026-08-10 明确要求把四个可提前开发包整理为工程文档，并在新会话启动实现。
- [MS-01](01-edge-model-baseline.md) 因 ModelScope A10 环境事实和 approval blockers 仍由用户手动探索，转为 `blocked`；它没有完成、取消或被本阶段替代。
- 本 Milestone 是当前唯一 active Milestone；[Development Spec](../development/f0-cross-roadmap-foundations.md)为 `approved`。
- 本阶段只抽取 MS-02～MS-07 中不依赖 accepted ModelPackage、领域 cutover、Graph、pi、多 Agent或学习闭环的低返工基础。

## 可验证结果

形成四个可独立验收、默认兼容/只读/shadow 的基础包：

1. Runtime Reliability：消除 pending 窗口静默遗漏，建立数量守恒和关键路径可观测性；
2. Central Domain Foundation：统一兼容命令入口、持久 Investigation Session、Resolution Policy dry-run、审计 envelope 与确定性出境策略；
3. Context and Evaluation Foundation：建立引用式 Context shadow compiler、裁剪记录和冻结 Case Eval 脚手架；
4. Artifact and Lineage Primitives：建立不可变 manifest、内容 hash、父子 lineage 和离线验证原语。

完成后，当前生产路径仍可回滚到进入本 Milestone 前的行为；没有任何未验收模型、Agent、Graph 或 Learning Candidate 获得生产权限。

## 依赖

- MS-00 已验证的证据语义、Current/Target 边界和 System Scenario v0；
- 当前 Edge/Central/Console 兼容契约和测试；
- MS-02 Research 对硬级联、pending 缺陷和兼容边界的事实综合；
- 已确认的目标职责：确定性 runtime、Domain Kernel、引用式 Context 和隔离 artifact。

不依赖：MS-01 训练完成、MiniCPM5-1B 权重、accepted adapter、GPU、vLLM 或真实 External LLM。

## 范围

- [FND-01 Runtime Reliability](../development/f0-runtime-reliability.md)；
- [FND-02 Central Domain Foundation](../development/f1-central-domain-foundation.md)；
- [FND-03 Context and Evaluation Foundation](../development/f2-context-evaluation-foundation.md)；
- [FND-04 Artifact and Lineage Primitives](../development/f3-artifact-lineage-primitives.md)；
- 对应单元、契约、迁移、回滚和机器可读 Validation 证据。

## 非目标

- 不训练、下载、部署或切换 MiniCPM5-1B/adapter；
- 不实现完整 Risk Router、Signal Fusion、审计漏报率估计或多路径 cutover；
- 不把 MS-03 目标 Case/Incident 状态机切为生产唯一写路径；
- 不建 Graph 数据库、M0–M4 正式存储或长期行为画像；
- 不接入或晋升 pi-agent-core，不替换 current runner；
- 不实现 sub-agent orchestration、Learning Candidate 晋升、训练回流或自动 promotion；
- 不改变 EventPackageIn v1 粒度、`event_id`、409 幂等和 raw-traffic 边界。

## 实施顺序

```text
FND-01 Runtime Reliability
  -> FND-02 Domain compatibility foundation
  -> FND-03 read-only Context/Eval shadow
  -> FND-04 artifact manifest/lineage primitives
  -> integrated validation
```

FND-01 与 FND-04 可并行；FND-03 只在 FND-02 的最小引用/audit 语义稳定后接线。不得让多个实现 agent 共同编辑同一文件。

## 退出门

- pending-only 与 mixed queue 场景无静默窗口丢失，窗口终态数量守恒；
- 新 runtime 统计不重解释 `Normal`，不改变模型/provider 现有失败语义；
- Central 的 runner、HTTP review 和 batch review 可通过同一兼容命令入口，legacy API/Wire 结果保持；
- Investigation Session 可在无 LLM/GPU 条件下持久化、checkpoint 和恢复；Resolution Policy dry-run 不写事实；
- Context compiler 只读运行，所有引用、裁剪、遗漏和预算可审计，关闭 feature gate 后回到 CaseViewBundle；
- 冻结 Case Eval 能在 deterministic fixtures 上比较 current/shadow 输出，不宣称模型效果；
- artifact manifest 可稳定 canonicalize/hash/verify，损坏、路径越界、父引用缺失和覆盖写被拒绝；
- raw、egress、action vocabulary、Event 409 和 Edge 本地闭环机械保护继续通过；
- `python -m pytest tests/test_harness_contracts.py -q`、各包 targeted tests、`git diff --check` 和 `./scripts/test.ps1` 通过；
- [Validation](../validation/f0-cross-roadmap-foundations.md)记录命令、revision、遗漏测试、残余风险和回滚状态。

## 风险与回滚

主要风险是借“基础工程”提前实现后续产品能力。控制方式：所有新入口默认兼容、dry-run、read-only 或 feature-off；数据库迁移仅 additive；Event/API 旧路径保留；artifact 工具不被生产 runtime 自动调用。

回滚时关闭新 feature gate，恢复 legacy command/case-view 路径，忽略 additive 表/列，保留审计和测试资产。任何无法通过关闭开关恢复的破坏性迁移不进入本 Milestone。

## 晋升位置

通过后只把实际验证的可靠性、兼容命令、Session、shadow Context/Eval 和 artifact 工具行为晋升到对应 Current Truth。完整 MS-02～MS-07 能力继续由原 Milestone 验收。

