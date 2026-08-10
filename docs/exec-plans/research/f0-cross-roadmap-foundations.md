---
name: msf0-cross-roadmap-foundations-research
description: 四个前置基础开发包的依赖、当前代码和低返工边界事实综合
type: research
status: resolved
updated_at: 2026-08-10
---

# MS-F0 Research Artifact：跨 Roadmap 前置基础工程

## 决策问题

MS-01 训练环境尚未完成时，MS-02～MS-07 中哪些代码可以真实开发，同时避免提前锁死 ModelPackage、Event/Incident、Graph、pi、多 Agent或学习闭环？

## Snapshot 与方法

- revision：`655eb133b863335f350023096558c5d6c704cf65`；observed_at：2026-08-10；
- worktree 已包含用户和前序 MS-00/MS-01/MS-02 文档改动，本研究不回滚它们；
- 使用 CodeGraph 后窄读 Edge scheduler/pipeline、Central storage/runner/case view/retrieval/egress、现有测试和 artifact/export 入口；
- 多个只读调查分支使用 `opencode-go/deepseek-v4-flash`、`reasoning_effort=max`；主线程复核事实与 Roadmap 边界；
- 未运行 GPU、训练、Docker、真实 pcap、真实 LLM 或现场 shadow。

## 依赖结论

Roadmap 的验收顺序仍合理，但不等于所有代码都具有相同前置依赖。可提前实现的是兼容、只读、dry-run、shadow 和离线验证原语；生产 cutover 和效果门仍严格串行。

| 包 | 当前事实 | 可提前范围 | 必须延后 |
|---|---|---|---|
| Runtime Reliability | pending-only 可不进入主循环；短流/SVM 阴性只有限计数；provider failure 使 task failed | bugfix、数量守恒、计数、boundary provenance、现有失败观测 | 完整多路径、降级路由、模型资源预算 |
| Domain Foundation | Case 状态是自由 TEXT，多处直接写；timeline 无统一 envelope；runner 通过工具直写 | 兼容 command adapter、Session additive table、Policy dry-run、audit/egress policy | 权威状态机 cutover、目标 Event/Signal 绑定 |
| Context/Eval | CaseViewBundle 已是确定性汇编器；retrieval/trace/budget 存在；无正式 ContextFrame/Case Eval | 引用模型、shadow compiler、裁剪记录、deterministic Case Eval | Graph/M0–M4、pi 晋升、真实模型效果门 |
| Artifact/Lineage | MS-00 registry 有 hash；MS-01 只在 draft 规定 ModelPackage；correction exporter manifest 过弱 | 离线 canonical manifest/hash/parents/verify、原子写 | Learning Candidate 状态、自动 promotion、训练回流 |

## FND-01 事实

- `DeepAnalysisScheduler.enqueue()` 把低置信窗口写入 `_pending_promotion`；`run_detection_pipeline` 主循环只检查 queued/inflight。
- `total_windows` 包含 pending，但 batch counters、queue depth 和日志多处不包含 pending。
- `<3` 包 flow 不进入 SVM；SVM 阴性只形成聚合计数，没有逐 flow 审计引用。
- SVM 已返回 `boundary_recall`，Edge client 原样取得 JSON，但 pipeline 未消费/传播。
- 当前 provider error 行为有测试保护；本阶段只增加可观测性，不偷改为新降级语义。

## FND-02 事实

- Central `cases.status` 无数据库约束；HTTP review、batch adjudicator 和工具路径存在重复写入逻辑。
- `resolve_case` 直接更新；timeline entry type/agent role 有枚举但写入层不统一强制。
- 当前权限主要是 intent/tool allowlist；写工具持有 store 方法。
- External LLM 已有字段、角色、消息和总大小 allowlist；策略散落在 client/security，非 JSON 字符串内容检查存在缺口。
- 无生产 `DomainCommand`、`DomainResult`、`InvestigationSession` 或 `ResolutionPolicy`。

## FND-03 事实

- `CaseViewBundle`、`RecalledEvidence`、`RelationRecord`、`MemoryFingerprint`、correlation signal 已提供引用式基础。
- `build_case_view_bundle()` 是确定性、LLM-free 汇编器；裁剪当前静默发生，没有遗漏原因和 dropped counts。
- runner 已记录 reasoning/tool trace、context budget 和 degraded；没有冻结 Case Eval 数据集与 evaluator。
- `FetchEdgeContext` 会触发 Edge 请求，不属于纯读取；shadow compiler 首版不得自动调用它。

## FND-04 事实

- MS-00 evidence registry 保存 source/hash/metadata，但不是通用 artifact manifest/registry 实现。
- MS-01 Development Spec 定义了未来 ModelPackage 字段和 `model_package.py` 目标，当前仍为 draft，不能当已实现代码。
- `export_corrections_to_training.py` 输出的 manifest 只有 profile/count/labels/source path，不能证明内容不可变、父引用或证据状态。
- 仓库没有公共 shared Python package；首版应保持离线 CLI/library，不让服务 runtime 新增跨目录依赖。

## 已接受边界

- FND-01 不改变现有 provider failure 终态；只修真实静默丢失并增加计数/provenance。
- FND-02 command layer 先适配 current status/API；Policy 首版 dry-run，Session additive。
- FND-03 只读 shadow，legacy CaseViewBundle 是回滚锚点；deterministic Case Eval 不等待 GPU。
- FND-04 只提供通用 immutable descriptor 和 verifier；ModelPackage 领域字段仍由 MS-01，Learning Candidate 证据状态仍由 MS-07。
- 用户明确授权在新会话开始上述四包开发；主 Spec 可为 `approved`。

## Evidence Debt

- 真实模型延迟、显存和 ModelPackage identity 仍等待 MS-01；
- 目标 Case/Incident 状态和 A0–A5 细则仍等待 MS-03；
- per-item trust/sensitivity 和 Graph 查询仍等待 MS-04；
- pi 收益、多 Agent净收益和学习回流均无提前证据；
- 内容级 DLP 仍是现有债务，不因 egress policy 重构自动关闭。

## Research -> Spec 决定

四个包有足够事实进入一个 `approved` Development Spec，但完成证据只能证明基础机械能力。任何原 Roadmap 产品能力仍必须在对应 Milestone 重新通过 Scenario/Shadow/成本门。

