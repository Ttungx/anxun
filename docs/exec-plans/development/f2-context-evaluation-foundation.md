---
name: msf0-context-evaluation-foundation-development
description: FND-03 引用式 Context shadow compiler、裁剪审计与冻结 Case Eval 实施规格
type: development-spec
status: approved
updated_at: 2026-08-10
---

# FND-03 Development Spec：Context and Evaluation Foundation

## 授权与目标

基于当前 CaseViewBundle/retrieval/trace 构建只读、可比较、可关闭的 Context/Eval 基础。不实现 MS-04 正式 memory/graph，也不接入 MS-05 pi runtime。

## 当前事实

- `CaseViewBundle` 与 `build_case_view_bundle()` 已是 deterministic、LLM-free 的当前上下文汇编路径。
- `RecalledEvidence`、`RelationRecord`、`MemoryFingerprint` 和 correlation summary 提供初步引用/provenance。
- timeline、recall 和 related cases 会裁剪，但 dropped count、omission reason、trust/sensitivity/completeness 未完整记录。
- runner 已有 reasoning/tool trace、budget、iterations、degraded 和 provider refs。
- 没有冻结 Case Eval fixtures、scorer 或 current/shadow 对照报告。

## 范围

### C1 引用对象

内部 target-only 类型：

- `EvidenceRef`：source type/id/path、case/event/edge refs、observed/recorded time、completeness；
- `ReferenceMap`：frame item 到 EvidenceRef 的稳定映射；
- `EvidenceCapsule`：围绕一个引用的结构化摘要、支持/反对方向、遗漏和后续 refs；
- `ContextFrame`：objective/intent、items、reference map、budget/cropping/omission record、compiler version/hash。

首版从现有 store 数据确定性生成；不新增事实写权限。

### C2 Shadow Context Compiler

- 复用/包装 `build_case_view_bundle()`，不复制 retrieval/correlation 逻辑；
- current bundle 与 shadow frame 同输入双生成；
- 默认 `enabled=false`，不改变 runner prompt；
- 可选测试模式只把 frame 送入现有 runner 读取路径，禁止写工具；
- `FetchEdgeContext` 不在纯 shadow compile 中自动调用。

### C3 裁剪、遗漏与预算

- 每次 top-k、字符串/list/dict compact、字段剔除都记录 before/after、reason 和 policy version；
- raw/egress policy 导致 omission 时只记录字段路径和原因，不复制被拒内容；
- frame total/item budget 可重放；silent truncation 禁止。

### C4 Frozen Case Eval

- 建立 deterministic synthetic/recorded-structured fixtures，不需要 GPU/LLM；
- manifest 记录 fixture hash、expected refs、expected allowed tools、expected terminal category、安全边界和 known limits；
- scorer 首版评估 contract/ref completeness、forbidden content、tool permission、termination/degraded、budget 和 deterministic output；
- 模型质量、语义正确性和 Agent 净收益字段保留 `blocked/not-measured`。

### C5 Trace normalization

- 标准化 current runner trace 为 evaluator input；
- 移除完整 prompt/response、secret、raw payload，只保留 tool/argument schema、finding summary refs、budget和 failure；
- 不把 reasoning trace 当事实或训练 gold。

## 非目标

- M0–M4 正式存储、Factual/Hypothesis Graph 或图数据库；
- Investigation Session 权威状态（由 FND-02 提供最小引用）；
- pi-agent-core、compaction/Context Metabolism 生产接入；
- 真实 LLM Case Eval、Agent 晋升或 Shadow-Validated 声明；
- 自动写 M2/M3 或请求 Edge 新证据。

## 预计代码边界

- `services/central-agent/app/memory_schema.py` 或新 context schema 模块；
- `services/central-agent/app/case_view.py` 的 adapter，不复制 owner 逻辑；
- 新 `services/central-agent/app/context_compiler.py`；
- `services/central-agent/app/agent/result.py`/trace adapter；
- 新 `services/central-agent/tests/case_eval/` fixtures/scorer，或仓库现有测试约定下的等价路径；
- system scenario 报告和 evaluation docs 候选。

## 实施任务

1. Characterization tests 固定 CaseViewBundle v1。
2. 定义 refs/capsule/frame schema 与 deterministic serialization。
3. 实现 bundle -> frame shadow adapter 和 reference map。
4. 把所有裁剪转为显式 omission records；验证不泄露被裁内容。
5. 建立 3–5 个冻结 deterministic Case fixtures 和 manifest/hash。
6. 实现 trace normalizer 与 mechanics scorer。
7. 生成 current-vs-shadow 机器报告；不调用真实 LLM。

## 测试

- same input/compiler version -> same frame/hash；
- 每个 frame item 可回到有效 reference；
- raw/denied content 不进入 frame/trace/report；
- crop/omit 计数与原因完整；
- degraded retrieval 显式保留；
- read-only shadow 零数据库写、零 Edge context call；
- fixture manifest/hash/tamper；
- scorer 不把 blocked model fields 当通过。

建议命令：

```powershell
python -m pytest services/central-agent/tests/test_case_view.py -q
python -m pytest services/central-agent/tests/test_memory_schema.py -q
python -m pytest services/central-agent/tests/test_retrieval.py -q
python -m pytest services/central-agent/tests/test_agent_runner.py -q
python -m pytest tests/system_scenarios -q
```

## 完成门

- shadow compiler deterministic、read-only、feature-off；
- refs/crop/omission/budget 可审计且无 raw 泄露；
- Case Eval mechanics 可重放；
- legacy CaseViewBundle 和 current runner 默认行为不变；
- 无 Graph/pi/模型效果越级声明。

## 回滚

关闭 shadow flag 后仅使用 CaseViewBundle；新 schema/fixtures 可保留为测试资产，不影响 runtime。任何要求迁移历史 Case 数据的实现均拒绝进入本包。

