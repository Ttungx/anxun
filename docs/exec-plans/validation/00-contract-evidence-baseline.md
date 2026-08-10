---
name: ms00-contract-evidence-validation
description: MS-00 实现、场景、契约和全量入口的实际验证记录
type: validation
status: passed
updated_at: 2026-08-09
---

# MS-00 Validation：契约与证据基线

## 结论

MS-00 WP0-WP5 的代码、机械保护、Current Truth 和受影响测试已完成。SS0-A/SS0-B 通过，证据等级为 `Mechanics-Only`；Development Spec 为 `implemented`。

2026-08-09，用户确认 adapter 默认禁用、只允许经验证 ModelPackage 显式启用。Compose、部署文档和现有契约由此收敛，TD-020 解除；Windows 全量入口通过。Validation 转为 `passed`，MS-00 可关闭并激活 MS-01。

## Snapshot

- observed_at：2026-08-09
- revision：`655eb133b863335f350023096558c5d6c704cf65`
- worktree：`dirty`；仅含本轮 adapter 默认策略、验证刷新和 MS-01 文档迁移改动。
- revision note：开始审查时工作树干净；运行 `scripts/test.ps1` 会刷新受跟踪的 SS0 JSON。未创建 commit，未回滚无关改动。
- dirty ownership：本轮变更均属于 MS-00 关闭与 MS-01 文档工作。
- baseline registry revision：`acdcc8f4bd2c880604c0fd273183956c0a8fdda1`，保留为 WP0 基线快照；未静默覆盖。
- rollback：未执行；未暂存、未提交、未推送。

## 实际验证命令

### MS-00 最低验证

| 命令 | exit code | 结果 |
|---|---:|---|
| `python -m pytest tests/test_harness_contracts.py -q` | 0 | 32 passed；断言 `CLAUDE.md` 默认不存在。 |
| `python -m pytest services/central-agent/tests/test_contract_governance.py -q` | 0 | 19 passed |
| `python -m pytest tests/system_scenarios/test_ms00_baseline.py -q` | 0 | 1 passed |
| `git diff --check` | 0 | 通过；仅提示 `scripts/test.ps1` 的 LF→CRLF 转换。 |

### 受影响服务和前端

| 命令 | exit code | 结果 |
|---|---:|---|
| `python -m pytest services/central-agent/tests/test_llm_client.py -q` | 0 | 18 passed |
| `python -m pytest services/central-agent/tests -q` | 0 | 295 passed |
| `python -m pytest services/edge-agent/tests -q` | 0 | 202 passed，2 个 Scapy deprecation warnings |
| `python -m pytest services/svm-filter-service/tests -q` | 0 | 32 passed |
| `python -m pytest services/console/backend/tests -q` | 0 | 72 passed |
| `python -m pytest services/central-edge-model-service/tests -q` | 0 | 24 passed |
| `npm --prefix services/console/frontend test -- --run` | 0 | 24 files、140 tests passed |
| `npm --prefix services/console/frontend run build` | 0 | `tsc -b && vite build` passed |

### 全量入口

| 命令 | exit code | 结果 |
|---|---:|---|
| `python -m pytest tests -q` | 0 | 122 passed。 |
| `.\scripts\test.ps1` | 0 | SS0、root 122、central 295、edge 202、SVM 32、console backend 72、model service 24、frontend 140 和 build 全部通过。 |

`tests/test_correction_export.py` 曾在全量进程中暴露 `app` 包命名污染；SS0 runner 已改为保存/恢复原有 `app` 模块快照，复跑后该项通过，不再作为残余失败。

## SS0 报告

机器可读报告：[ms00-ss0-report.json](ms00-ss0-report.json)。

- schema：`ms00-system-scenario/v1`
- scenario：`SS0-A/SS0-B`
- status：`passed`
- evidence level：`Mechanics-Only`
- 覆盖：synthetic edge result → `build_event_package` → `EventPackageIn` → Central ingest/Case/timeline → action/`ack_at`；nested forbidden key；duplicate conflict/no repeat write；Central reporting failure 不改变 Edge terminal state；External LLM unavailable；parse failure provenance；LLM egress allowlist/size。
- 限制：无 GPU、Docker、vLLM、真实 External LLM、真实 pcap、模型权重和 detection-quality/generalization 证据。

## 已解决的契约冲突

- `acknowledged_at` 与后端实际字段漂移：统一当前 wire field 为 `ack_at`，同步前端类型、fixture、组件和契约测试。
- Event/report/correction 的递归 forbidden-key guard、retrieval allowlist 和 External LLM 字段/大小边界已机械保护。
- Central 可派发 action 集合已由测试断言为 Edge 支持集合子集。
- Edge reporting failure 与本地 terminal state 解耦。
- Model raw label、guardrail/final label、behavior refined label 和 Central adjudication provenance 保留。
- SS0 runner 的跨服务 `app` 模块污染已修复为快照恢复，根测试不再出现 correction export 的顺序污染。

## 未解决冲突与 Evidence Debt

以下属于 MS-00 明确保留的债务，不阻塞无外部依赖 SS0，但阻止证据等级晋升：

- ED-00-01：TrafficLLM 上游按行随机 95/5 切分，不具备 capture/session 隔离；
- ED-00-02：full manifest 可重放，但 DoHBrw 完整句子 label 无法命中短字符串映射，导致全部落入 `Suspicious`；属于 plan-intent/behavior drift；
- ED-00-03：demo pcap source/capture provenance 和 overlap 不完整；
- ED-00-04：SVM/adapter artifact 缺少 immutable ModelPackage/replay binding；
- ED-00-05：无真实 External LLM baseline/evaluation report；
- ED-00-06：当前 raw protection 仍以 key-name 为主，内容级 DLP 未实现；
- ED-00-07：assignment merge/cross-edge auto-merge concurrency 行为未知；
- ED-00-09：本地机械保护尚未由 CI 强制。

Virut/Neris、IRC 等标签冲突已移交 MS-01 `ED-01-02`，不再复用 ED-00-03 编号。

未运行证据行：

- SS0-C demo pcap replay：仅登记 SHA256，保持 `Mechanics-Only`，本轮未读取或上传原始数据；
- MB0-SVM：缺少可验证模型工件和报告，保持 `blocked-unverified-history`；
- MB0-LLM：缺少 GPU/vLLM/frozen eval snapshot，保持 blocked；
- Docker/真实网络传输/真实 External LLM：不属于 SS0 无外部依赖验证。

TD-020 已解决：默认部署使用 `ENABLE_ADAPTERS=false`、空 adapter 名称和路径；adapter 仅在 ModelPackage 证据接受后显式启用。训练环境渲染器仍可为一次显式 adapter 部署生成 `ENABLE_ADAPTERS=true`，不改变系统默认值。

全量 SS0 输出还出现一次非阻断的 Loguru JSON formatter `KeyError: '"timestamp"'`，场景断言和 exit code 不受影响；日志格式修复不在 MS-00 Spec 范围内。

## Current Truth 同步

已将已经实现并由针对性证据支持的事实同步到：

- `docs/product/positioning.md`
- `docs/architecture/edge.md`
- `docs/architecture/central.md`
- `docs/architecture/data-boundary.md`
- `docs/contracts/domain-semantics.md`
- `docs/contracts/event-package.md`
- `docs/contracts/case-collaboration.md`
- `docs/contracts/api.md`
- `docs/contracts/evidence-claims.md`
- `docs/operations/evaluation.md`
- `docs/operations/verification.md`

这些文档没有创建生产 `Signal`、目标 `Incident`、`Outcome` 或 Policy schema，也没有改变 Event 粒度、ID 或自动合案行为。

## 退出门判断

| 门 | 结果 |
|---|---|
| WP0 基线、registry、label conflict、manifest drift、demo hash | completed；历史/缺失项显式保留 |
| WP1 契约与 Current Truth | passed |
| WP2 SS0-A/SS0-B | passed |
| WP3 机器可读 registry | parseable；模型历史仍 unverified |
| WP4 机械保护与前后端字段同步 | passed |
| WP5 Validation/full entrypoint | passed；Windows 全量入口 exit 0 |
| MS-00 Milestone | `validated` |
| MS-01 | 可转 `active`；先保存 Research Artifact，再评审 draft Development Spec |

下一步：激活 MS-01，按其 Research Artifact 评审 7/8B ModelPackage Development Spec。Validation 通过不提升模型效果证据；MS-00 SS0 仍只到 `Mechanics-Only`。
