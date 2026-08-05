# Evidence Claim contract

Evidence Claim 是“某项能力在什么证据下成立”的机器可读记录。它不是模型预测，也不是产品宣传文案。

## Required shape

```json
{
  "claim_id": "ss0-a-event-case-flow",
  "capability": "event_ingest_case_timeline",
  "evidence_level": "Contract",
  "dataset_snapshot": null,
  "sample_provenance": "synthetic-edge-result",
  "split_unit": null,
  "overlap_register": [],
  "model_package": null,
  "config_hash": null,
  "code_revision": "git revision",
  "scenario_id": "SS0-A",
  "command": "python -m pytest tests/system_scenarios/test_ms00_baseline.py -q",
  "environment": "python-only; temporary SQLite",
  "metrics": {},
  "uncertainty": [],
  "failures": [],
  "known_limits": ["does not prove model quality"],
  "evidence_debt": ["ED-00-05"]
}
```

## Evidence levels

| Level | Meaning | MS-00 example | Cannot claim |
|---|---|---|---|
| `Contract` | schema、类型、字段、状态或边界测试通过 | EventPackageIn、forbidden key、ack_at | 检测质量 |
| `Mechanics-Only` | 链路能运行，样本身份和限制已登记 | demo pcap replay | 泛化或安全效果 |
| `Dataset-Reproduced` | 绑定 snapshot/hash 的历史数据可重放 | future SVM baseline | 独立 capture 泛化 |
| `Lab-Generalized` | 独立来源或 capture/session 的实验结果 | future isolated evaluation | 生产现场效果 |
| `Scenario-Validated` | 接近部署场景的跨服务证据 | future deployment scenario; not claimed by MS-00 SS0 | model effectiveness |
| `Shadow-Validated` | 真实环境 shadow 对照 | future milestone | production prevention guarantee |

等级由证据满足情况决定，不能由报告作者选择。每个 claim 必须同时写明“能证明什么”和“不能证明什么”。

## Provenance rules

- `dataset_snapshot`、`model_package`、`config_hash`、`code_revision` 和 `command` 必须能追溯；
- split unit、capture/session 隔离和 overlap 未知时标记 `unknown` 或 `unverified-history`；
- 失败、弃权、未配置和缺失证据必须作为结果保留；
- registry 只保存 source/hash/metadata，不保存原始 pcap、payload、模型权重、完整 prompt 或完整 response；
- 同源训练/测试结果不能晋升为 `Lab-Generalized`、`Scenario-Validated` 或 `Shadow-Validated`。

证据报告的实际 JSON 入口由 [evaluation.md](../operations/evaluation.md) 定义，SS0 报告必须符合上述字段集合。
