# Evaluation and evidence operations

## MS-01 MiniCPM5-1B 当前证据

MS-01 已于 2026-08-13 以 `Method-Reproduced` 关闭。USTC 20-way `SEQ_CLS` adapter 的同源、proxy-group-isolated 完整 test 为 accuracy=`0.8593`、macro-F1=`0.8456`、benign FPR=`0.0252`；它已封装为默认关闭的 immutable offline challenger，并在 RTX 4060 完成 BF16 readiness、90 秒 bounded soak 与 adapter-disabled rollback。

这些数字不证明 capture-isolated、外部 holdout 或真实网络效果。生成式 MiniCPM5 SFT candidate 已拒绝；Botnet adapter 仅为弱研究工件，DoH adapter 只证明 benign/malicious provenance 任务，不是通用 C2。完整事实、哈希和残余债务见 [`MS-01 Validation`](../exec-plans/validation/01-edge-model-baseline.md)。

MS-00 只建立可重放的契约和证据登记，不重训 SVM、adapter 或 LLM，也不把 demo 流量当作效果证据。

## Machine-readable artifacts

- Evidence registry：`docs/exec-plans/evidence/ms00-evidence-registry.json`
- SS0 report：`docs/exec-plans/validation/ms00-ss0-report.json`
- Evidence Claim 字段：[`docs/contracts/evidence-claims.md`](../contracts/evidence-claims.md)

Registry 不包含数据本体。它只登记相对路径、SHA256、label mapping、split/overlap 状态、模型/config/report 引用和 Evidence Debt。

## SS0 commands

```powershell
python -m pytest tests/system_scenarios/test_ms00_baseline.py -q
python tests/system_scenarios/test_ms00_baseline.py --output docs/exec-plans/validation/ms00-ss0-report.json
```

SS0-A/SS0-B 只使用 synthetic edge result、内存/临时 SQLite、mocked failure 和未配置的 External LLM。报告至少包含：

- `revision`、`worktree`、`command`、`duration_ms`；
- 每个步骤的 `status`、`elapsed_ms`、结果摘要和失败注入；
- `evidence_level`、`known_limits`、`evidence_debt`；
- 未运行或被阻塞的模型/真实环境证据行。

## Baseline matrix

| Evidence row | 入口 | 当前结论 |
|---|---|---|
| SS0-A | synthetic result → EventPackageIn → Case/timeline/action | `Mechanics-Only`，含 Contract steps |
| SS0-B | forbidden key、duplicate、Central failure、LLM unavailable、parse provenance | `Mechanics-Only`，含 Contract steps |
| SS0-C | demo pcap replay | `Mechanics-Only`，不纳入 SS0 放行 |
| MB0-SVM | frozen data + reproducible model package | 当前 `unverified-history` 或 blocked |
| MB0-LLM | frozen eval + GPU/vLLM + report | 当前 blocked |

## Current limitations

- TrafficLLM 上游按行随机 95/5 切分，不提供 capture/session 隔离；当前镜像不能支撑真 capture-level 声明；
- 历史 processed manifest 的 DoHBrw 完整句子映射错误已被隔离；新的 DoH task 重新从 raw source 构建 2-way snapshot，不复用该错误数据；
- Virut/Neris 在 USTC 与 ISCX 之间存在 `Malware`/`C2` 冲突，SVM 还把 IRC 视为 `Normal`；
- `svm_model.pkl` 不在 Git，历史模型不能从仓库直接重建；
- 当前已有 MiniCPM5 USTC/Botnet/DoH 同源 flow-level eval；仍没有 capture-isolated 或生产 shadow eval；
- raw guard 仍主要是递归键名保护；内容级 DLP、API authentication 和 CI enforcement 是 Evidence Debt；
- demo pcap 家族与训练计划重叠，只能证明 mechanics。

任何历史指标必须引用 registry 中的 hash、split、report 和限制；缺一项只能标 `unverified-history`。
