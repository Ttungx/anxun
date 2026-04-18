---
name: edge-guardrail-aggregation-design
description: edge 侧 guardrail 与 incident 聚合设计，负责保守纠偏和事件级结果收敛
type: subproject
status: implemented
updated_at: 2026-04-17
implementation: edge-agent/app/classification_guardrails.py, edge-agent/app/incident_aggregator.py
---

# Edge Guardrail and Aggregation Design

## Goal

在 edge 侧增加最小但可信的工程兜底层，防止明显高风险流量被轻率标成 `Normal`，并把大量逐流 threat 压缩成少量可讲述的 incident。

## Scope

本子设计负责：

- guardrail 纠偏策略
- threat -> incident 聚合逻辑
- edge result 与 report payload 的 incident-aware 结构

本子设计不负责：

- LLM prompt/解析契约定义
- console 上传入口语义
- central/console 的消费展示细节

## Design

### Guardrail Layer

guardrail 只做保守兜底，不替代模型本身判断。第一批规则只覆盖高价值、高确定性的演示信号，例如：

- 目标端口 `445` 且行为接近 SMB/横向利用
- 短时间集中探测或端口扫描
- SVM 已判异常且 LLM 对 `Normal` 给出低置信度

若命中上述情形，则最终标签不能停留在 `Normal`，而应保守回退到 `Suspicious`。

### Incident Aggregation

聚合层负责把相近 threat 收敛成 incident，建议聚合维度包括：

- `final_label`
- 目标 IP / 目标端口
- 时间窗口
- 关键证据信号

incident 至少包含：

- `incident_id`
- `headline`
- `final_label`
- `risk_level`
- `supporting_threat_count`
- `top_evidence_signals`
- `primary_five_tuples`
- `rationale`

### Result Contract Extension

edge result 与 report payload 需要显式保留：

- 原始 threat 明细
- `incidents`
- `llm_raw_label`
- `llm_confidence`
- `guardrail_adjusted`
- `final_label`
- `final_reason`

## Files

- `edge-agent/app/classification_guardrails.py`
- `edge-agent/app/incident_aggregator.py`
- `edge-agent/app/main.py`
- `edge-agent/app/report_mapper.py`
- `edge-agent/tests/test_classification_guardrails.py`
- `edge-agent/tests/test_incident_aggregator.py`
- `edge-agent/tests/test_report_mapper.py`

## Acceptance Criteria

1. 明显高风险模式不会最终落成 `Normal`
2. 同类 threat 能收敛成数量明显更少的 incident
3. incident 与 threat 之间仍然保持可追溯关系
4. 最终标签和 incident 结构能被 central/console 统一消费

## Dependency

本子设计依赖 Workstream A 输出稳定的结构化分类字段命名。
