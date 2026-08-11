---
name: msf0-cross-roadmap-foundations-validation
description: MS-F0 四个前置基础开发包的验证记录
type: validation
status: passed
updated_at: 2026-08-11
---

# MS-F0 Validation：跨 Roadmap 前置基础工程

## 状态

四包实现完成，targeted 与全量入口均通过。MS-F0 转 `validated`。

## Snapshot

- baseline revision：`655eb133b863335f350023096558c5d6c704cf65`；
- validation revision（HEAD）：`766e2a7d5c623f1a318e71cffd5cf9f610fc87e6`（FND-01～04 四包 commit 之后）；
- observed_at：2026-08-11；
- dirty worktree（本会话验收修复 + 审查优化）：
  - `services/central-agent/app/context_compiler.py` — `_sanitize` 对 `"payload"` 结构化容器与 egress 策略对齐；改用 `is_denied_intel_field` 公共函数；提取 `STRING_COMPACT_LIMIT`/`LIST_TOP_K_LIMIT` 命名常量；
  - `services/central-agent/app/case_eval.py` — `_contains_denied` 同步对齐；改用公共函数消除重复判断；
  - `services/central-agent/app/security.py` — 提取 `is_denied_intel_field` 公共函数，egress validator/context compiler/case eval 三处共用单一策略源；
  - `services/central-agent/app/llm_client.py` — 补齐 `ALLOWED_EGRESS_FIELDS` re-export，修复 FND-02 遗留的 SS0-B `AttributeError`；
  - `services/central-agent/tests/test_context_compiler.py` — string_compact 测试 fixture 去除 `payload_hex` 干扰，omission_count 精确计数；
  - `scripts/artifact_manifest.py` — symlink 检查移到 `resolve()` 之前（修复时序安全漏洞）；提取 `_resolve_content_path` 消除 build/verify 重复；
  - `tests/test_artifact_manifest.py` — 新增 symlink 检测测试（不支持 symlink 的平台自动 skip）；
  - `docs/exec-plans/validation/ms00-ss0-report.json` — SS0-B 修复后由 `test.ps1` 重新生成。
- GPU、Docker、真实 pcap、真实 LLM：本 Milestone 不要求，未使用。

## Package Results

| 包 | status | commands | evidence | rollback |
|---|---|---|---|---|
| FND-01 | passed | only-pending test, scheduler conservation, queue_depth, boundary provenance, provider failure observation | 9 edge-agent targeted tests + 4 pipeline tests；edge-agent 210 passed | rollback to legacy counters |
| FND-02 | passed | 3 human-review tests, batch resolve, llm egress, runner session checkpoint；SS0-B egress 场景修复 | 5 central-agent targeted tests；central-agent 306 passed | rollback to legacy store methods；egress re-export 为 additive |
| FND-03 | passed | context_compiler 11 tests, case_eval 4 tests, 5 fixtures hash/tamper | shadow deterministic/read-only/feature-off；payload 容器策略对齐 | 关闭 `CENTRAL_CONTEXT_SHADOW_ENABLED` 即回退到 CaseViewBundle |
| FND-04 | passed | artifact_manifest 8 tests, verifier CLI `--help` | canonical hash/path/parent/atomic write/tamper/traversal 拒绝 | 离线工具无人调用即无 runtime 影响 |

## 预注册场景

- only-pending 与 mixed queue 数量守恒；
- short-flow/SVM-negative/boundary-recall 计数和 provenance；
- current provider failure 与 Central unavailable 行为不回归；
- HTTP、batch、runner/tool 走同一兼容 DomainCommand；
- Resolution Policy dry-run 零写入；Session checkpoint/recovery；
- egress 非法 key/size/content 被拒绝且不发网络请求；
- Context shadow 与 legacy CaseViewBundle 对照、裁剪/遗漏记录；
- deterministic Case Eval 同 fixture 可重放；
- artifact canonical hash 稳定，tamper/path traversal/missing parent/overwrite 被拒绝。

## 必跑命令（2026-08-11 实际结果）

| 命令 | exit | 结果 |
|---|---|---|
| `python -m pytest tests/test_harness_contracts.py -q` | 0 | 32 passed |
| `python -m pytest services/edge-agent/tests -q` | 0 | 210 passed, 2 warnings (scapy) |
| `python -m pytest services/svm-filter-service/tests -q` | 0 | 32 passed |
| `python -m pytest services/central-agent/tests -q` | 0 | 306 passed |
| `python -m pytest services/central-agent/tests/test_context_compiler.py services/central-agent/tests/test_case_eval.py -q` | 0 | 11 passed (FND-03 targeted) |
| `python -m pytest tests/test_artifact_manifest.py -q` | 0 | 8 passed (FND-04 targeted) |
| `python -m pytest tests/system_scenarios -q` | 0 | 1 passed（SS0-B egress 修复后 report status=passed） |
| `git diff --check` | 0 | clean |
| `.\scripts\test.ps1` | 0 | SS0 passed；root/central/edge/svm/console-backend/model-service pytest 全绿；frontend 140 passed + build 成功 |

## 验收修复（本会话）

前序 agent 完成 FND-03/04 代码与提交后中断，未更新进度文档且遗留两个问题，本会话修复：

1. **`context_compiler._sanitize` payload 容器遗漏**：`”payload”` 是 CaseViewBundle timeline 的合法结构化容器（`_compact_timeline_entry` 已 compact），但 `_sanitize` 把它整体当 denied raw field 丢弃，导致 shadow frame 系统性丢失 timeline 数据。修复为与 `validate_egress_structured_intel` 一致：`”payload”` 作为 dict/list 容器允许通过并递归检查子字段，scalar payload 仍 deny。
2. **`case_eval._contains_denied` 策略不一致**：forbidden content scanner 遇到 `”payload”` key 直接返回 True，未区分结构化容器。同步修复为三者（`_sanitize` / `_contains_denied` / `validate_egress_structured_intel`）策略一致。
3. **`llm_client.ALLOWED_EGRESS_FIELDS` re-export 遗漏**：FND-02 把 egress 逻辑集中到 `domain/egress.py`，但 `llm_client.py` import 漏了 `ALLOWED_EGRESS_FIELDS`，导致 SS0-B `ss0-b-llm-egress-fields-and-size` 场景 `AttributeError`，`test.ps1` 在第一步停止。补齐 additive re-export 后 SS0 全绿。

## 代码审查优化（2026-08-11）

对 FND-03/FND-04 已提交实现和本会话修复做系统性审查，发现并修复：

1. **[安全] `artifact_manifest.py` symlink 检查时序漏洞**：原代码先 `.resolve()`（跟随 symlink 到目标路径）再 `is_symlink()`，对已解析路径返回 False，导致 root 内部 symlink 绕过检测。修复为在 resolve 前检查 raw path，并提取 `_resolve_content_path` 辅助函数消除 build/verify 两处重复。
2. **[DRY] intel denied-field 策略三处重复**：`"payload"` 作为结构化容器的例外判断在 `security.py`（egress validator）、`context_compiler.py`（shadow `_sanitize`）、`case_eval.py`（`_contains_denied`）各写一遍。提取 `security.is_denied_intel_field` 公共函数，三处共用单一策略源，杜绝未来漂移。
3. **[可维护] `context_compiler.py` 硬编码阈值**：string compact limit 500、list top-k 32 硬编码在 `_sanitize` 中。提取为 `STRING_COMPACT_LIMIT`/`LIST_TOP_K_LIMIT` 模块常量，策略调整单点修改。

## 证据上限

本 Milestone 最多证明 Contract、Mechanics-Only 和 deterministic scenario mechanics；没有模型/GPU/现场 shadow 时，不声明模型效果、Agent 净收益、Graph 收益或持续学习收益。

## Current Truth 与回滚

验证前不得把目标描述为当前行为。通过后逐项记录晋升文件；回滚必须证明 legacy pipeline、Case API、CaseViewBundle 和离线 artifact 关闭路径仍可用。

- FND-03 shadow compiler：`CENTRAL_CONTEXT_SHADOW_ENABLED` 默认 `false`，关闭后仅使用 CaseViewBundle，新 schema/fixtures 保留为测试资产。
- FND-04 artifact 工具：离线 CLI，无人调用即无 runtime 影响；删除调用点即可回滚。
- FND-02 egress re-export：additive import，移除后只影响 SS0-B 测试可见性，不改变 egress 行为。

## 证据上限

本 Milestone 最多证明 Contract、Mechanics-Only 和 deterministic scenario mechanics；没有模型/GPU/现场 shadow 时，不声明模型效果、Agent 净收益、Graph 收益或持续学习收益。

## Current Truth 与回滚

验证前不得把目标描述为当前行为。通过后逐项记录晋升文件；回滚必须证明 legacy pipeline、Case API、CaseViewBundle 和离线 artifact 关闭路径仍可用。

