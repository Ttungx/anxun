---
name: ms00-contract-evidence-development
description: MS-00 领域、证据、场景与机械边界的实现记录
type: development-spec
status: implemented
updated_at: 2026-08-05
---

# MS-00 Development Spec：契约与证据基线

## 状态与授权

本 Spec 由已 resolved 的 [MS-00 Research Artifact](../research/00-contract-evidence-baseline.md) 约束。当前状态为 `implemented`：已获用户明确批准，并已按 WP0-WP5 完成实现。实现不得扩大到 MS-01 之后能力；Validation 结果见 [MS-00 Validation](../validation/00-contract-evidence-baseline.md)。

## 可验证结果

在不更换 Edge 模型、不改变检测热路径的前提下，建立一个可重放、不可越级宣传的 MS-00 基线：

- 当前领域对象与目标语言的兼容关系可执行；
- 数据、模型、配置、切分和报告可绑定到不可变证据；
- SS0-A/SS0-B 在无 GPU、无外部 LLM 条件下重复通过；
- raw/sensitive data、Central 不可用、重复 event、失败/未知和 action 字段漂移有明确机械结果；
- 后续 MS-01 可以引用同一证据协议比较模型，而不用重新发明指标和声明规则。

## 当前基线

- 当前 Edge `Incident` 是多 threat 聚合对象；当前 Central `Event` 是每任务一个、以首个 threat 为主体的 event package。两者不能直接改名。
- Central Case、action、timeline、correction 和 relation 已持久化，但目标 Signal/Incident/Outcome/Policy 尚不存在。
- raw-field ingest 有递归键名 deny-list；External LLM 没有独立、统一的 egress allowlist。
- Central 上报失败不阻断 Edge 结果，状态写入 `meta.central_reporting`。
- 数据与评估资产存在配置漂移、行级切分、缺失评估报告和不可重放模型工件。
- demo pcap 与训练家族重叠，只能提供 mechanics 证据。

## 范围

### 1. 领域兼容契约

新增一份 Current Truth 契约，定义：

- 当前对象：edge threat/incident、event package、case、case action、correction；
- 目标语言：Observation → Signal → Event → Case → Incident → Action/Outcome；
- 当前到目标的责任映射、未实现项和 owner Milestone；
- Model raw label → guardrail/final label → behavior refined label → Central adjudication 的 provenance；
- 当前 Case/action 状态基线及兼容要求，不把它们宣称为目标状态机。

不得新增生产 Signal/Incident/Outcome schema，不得改 event 粒度或 ID。

### 2. Evidence Claim 契约

定义统一证据记录：

```text
claim_id / capability
evidence_level
dataset_snapshot / sample_provenance
split_unit / overlap_register
model_package / config_hash / code_revision
scenario_id / command / environment
metrics / uncertainty / failures
known_limits / evidence_debt
```

证据等级至少区分：

- `Contract`：schema、类型、状态和边界测试；
- `Mechanics-Only`：链路运行，不证明检测质量；
- `Dataset-Reproduced`：冻结数据集上的可重放指标；
- `Lab-Generalized`：独立 capture/session/来源上的实验泛化；
- `Scenario-Validated`：接近目标部署场景的系统证据；
- `Shadow-Validated`：真实环境 shadow 对照。

任何报告必须声明“能证明什么、不能证明什么”。等级只能由证据满足，不由文案选择。

### 3. System Scenario v0

建立 SS0-A/SS0-B 的单一场景入口。实现可复用现有构造器和临时 SQLite，不依赖 Docker、GPU 或外部 LLM。

SS0-A 主路径：

```text
synthetic edge result
-> build_event_package
-> EventPackageIn validation
-> Central ingest / Case assignment
-> Case detail / timeline / action or correction record
-> evidence report
```

SS0-B 失败矩阵：

- nested forbidden key 被拒绝；
- duplicate event 返回冲突且不重复写入；
- Central 不可达时 Edge 检测结果仍完成，并记录 reporting failure；
- External LLM 未配置时返回明确 unavailable/degraded，不伪装正常结论；
- action response 使用后端真实字段 `ack_at`，前端类型和显示一致；
- parse failure 保留 provenance，即使 fail-closed label 为 `Suspicious`。

场景输出 JSON 必须记录 revision、命令、耗时、每步结果、失败注入和 evidence level。

### 4. 数据与评估登记

建立机器可读 registry，不复制数据集本体：

- 数据文件/目录 hash、来源、license/provenance、capture/session 标识可用性；
- dataset plan/profile hash 和 label mapping；
- 跨数据集家族/label 冲突表，至少覆盖 Virut/Neris；
- demo pcap SHA256、来源和 `Mechanics-Only` 限制；
- SVM/LLM ModelPackage 引用、训练命令、运行环境和评估报告位置；
- full manifest 与当前 plan 的差异必须先解释，不能静默覆盖旧工件。

MS-00 不重训模型。若现有 SVM baseline 可在不覆盖工件的临时输出目录中重放，则保存 MB0-SVM；否则记录阻塞。MB0-LLM 在 GPU/vLLM 和冻结 eval snapshot 可用前保持 blocked evidence row。

### 5. 机械边界

新增或补强测试，但不提前实现后续领域模型：

- event/report/correction 的 forbidden-key guard 与结构化 retrieval allowlist；
- External LLM chat/analyze 出境字段和大小上限；
- action type 集合满足 Central 可派发集合是 Edge 支持集合的子集；
- Case/action 当前状态与前后端字段一致；
- Edge reporting failure 不改变本地检测 terminal state；
- evidence report schema、证据等级和数据 registry 可解析；
- `scripts/test.ps1` 纳入 SS0-A/SS0-B 的无外部依赖入口。

内容级 payload 检测、API 身份认证、分级 Policy Engine 和 CI 平台接入不在本 Spec 实现范围；相应缺口必须保留为 Evidence Debt。

## 非目标

- 不替换或训练 SVM、0.8B、7/8B 模型；
- 不改 Edge 多路径路由、Event 粒度或自动合案逻辑；
- 不创建目标 Signal/Incident/Outcome 生产对象；
- 不引入 pi、Central agentic runtime 或多 Agent；
- 不宣称真实环境有效、跨数据集泛化、Scan/DDoS 覆盖；
- 不自动上传忽略的数据、pcap、模型权重或私有训练资产；
- 不把 `draft` Spec 当作实现授权。

## 受影响边界

已检查的现有锚点：

- `services/edge-agent/app/report_mapper.py:202`：当前 event package；
- `services/edge-agent/app/main.py:395`：Central 上报和本地状态；
- `services/central-agent/app/models.py:126`：EventPackageIn；
- `services/central-agent/app/security.py:32`：结构化 intel 校验；
- `services/central-agent/app/storage.py:21`：Case/action/correction 持久化；
- `services/central-agent/app/main.py:983`：analyze 出境路径；
- `services/console/frontend/src/types/api.ts:263`：CaseActionRecord；
- `training/train/edge_trafficllm_vllm/configs/dataset_plan.json`：当前 label mapping；
- `training/tanwei-adapter-tran-log/processed_data/manifest.json`：现有 full run manifest；
- `scripts/test.ps1`：主验证入口。

计划新增路径在实现开始前由 CodeGraph/目录约束复核，暂定：

- `docs/contracts/domain-semantics.md`；
- `docs/contracts/evidence-claims.md`；
- `docs/operations/evaluation.md`；
- `data/test_traffic/provenance.json` 或等价不含原始数据的 registry；
- `tests/system_scenarios/test_ms00_baseline.py`；
- `docs/exec-plans/validation/00-contract-evidence-baseline.md`。

路径可在实现中调整，但职责不能合并成新的重复真源。

## 兼容与迁移策略

- 保留当前 API、`event_id`、`incident_id`、Case 状态和 action endpoint；MS-00 只记录并测试当前语义。
- 不在 MS-00 执行 Incident→Event 改名；契约只声明未来 owner 与不可机械改名原因。
- `ack_at` 作为当前后端 wire field；前端改为消费该字段，若需兼容 `acknowledged_at`，兼容层必须有删除条件。
- 新 evidence/registry 工件必须能引用现有历史结果，但历史结果缺少 hash、split 或报告时只能标 `unverified-history`。
- ignored 本地资产只登记 hash/provenance，不自动纳入 Git。

## 失败、降级与安全

- SS0-A/SS0-B 任一步失败必须在报告中保留，不得用后续步骤成功覆盖。
- GPU、vLLM、Docker 或外部 LLM 缺失只阻塞对应证据行，不阻塞无外部依赖的契约场景。
- raw/sensitive data 测试只能使用合成标记值，不读取或上传真实 payload。
- 模型重放只能写临时/新输出目录，禁止覆盖当前 `svm_model.pkl`、adapter 或 manifest。
- registry 不包含 API key、本地绝对私密路径、完整 prompt/response 或 raw packet bytes。

## 实施任务与并行边界

1. **WP0 基线清点**：固化当前字段、状态、数据/模型/config hash 和 Evidence Debt；不得改行为。
2. **WP1 契约**：编写 domain semantics、evidence claims、evaluation Current Truth 草案与对应解析测试。
3. **WP2 SS0-A/SS0-B**：实现无外部依赖场景和 JSON report。依赖 WP1。
4. **WP3 数据 registry**：登记数据、demo、label conflict、manifest drift、模型工件。可与 WP2 并行，写集不重叠。
5. **WP4 边界保护**：补 egress/action/field/provenance 契约测试，修复 `ack_at` 前端漂移。依赖 WP1。
6. **WP5 基线与 Validation**：运行场景、针对性测试和全量入口，保存实际结果，更新 Current Truth/债务。依赖 WP2-WP4。

Implementation agent 不能自行扩大到模型训练、Event 重构、Case Policy 或 CI 平台。

## 验证门

最低命令：

```powershell
python -m pytest tests/test_harness_contracts.py -q
python -m pytest services/central-agent/tests/test_contract_governance.py -q
python -m pytest tests/system_scenarios/test_ms00_baseline.py -q
git diff --check
```

完成声明还需运行：

```powershell
.\scripts\test.ps1
```

Validation 必须附：worktree/revision、命令和 exit code、SS0 报告、未运行证据行及原因、残余 Evidence Debt、Current Truth 更新、回滚状态。

## 回滚

- 契约/场景/registry 变更可按新增工件和测试逐项回滚；不得删除历史 manifest 或模型产物。
- 前端 `ack_at` 修复若回滚，必须同时回滚对应类型/fixture/契约测试，避免再次形成静默字段漂移。
- egress guard 若导致已允许结构化字段被拒绝，回滚到已记录的当前 shape，并把冲突写入 Validation；不得放宽 raw 边界制造绿色。

## 完成条件

- SS0-A/SS0-B 可重复运行并产生归档报告；
- 当前/目标领域语义和不可冻结面有单一契约 owner；
- 数据/模型/config/报告 registry 可解析，manifest 漂移和同家族标签冲突显式可见；
- raw/egress/failure/action/field 边界有机械检查；
- 证据等级不能由报告文案越级；
- 全量验证结果和残余债务进入 Validation；
- 用户批准后的实现范围没有扩张到 MS-01 之后能力。

## Decision Log

- `2026-08-05`：Research → Spec 门通过；只创建 `draft`，不授权实现。
- `2026-08-05`：SS0-A/SS0-B 定为无 GPU/外部 LLM 的首要场景；demo 与模型评估作为独立证据行。
- `2026-08-05`：Incident→Event、Signal schema、目标 Case/Policy/Outcome 明确延后，不在 MS-00 冻结。
- `2026-08-05`：用户明确批准当前 MS-00 Spec；Spec 转为 `approved`，授权按 WP0-WP5 实施。不得编写下一 Milestone Development Spec，不得实施 MS-01 之后能力。
- `2026-08-05`：WP0-WP5 实现、受影响测试和 Current Truth 同步完成；Development Spec 转为 `implemented`。全量入口仍被既有 harness/Compose 阻断，Validation 保持 `partial`，MS-00 保持 `active`。
