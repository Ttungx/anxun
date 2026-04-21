---
name: edge-guardrail-aggregation-design
description: edge 侧 guardrail 与 incident 聚合设计
type: subproject
status: completed
completed_at: 2026-04-17
---

# Edge Guardrail + Aggregation Design (已完成)

## 核心成果

- **保守纠偏**: 当 LLM 与 SVM 标签冲突时，采用保守策略
- **事件级聚合**: 多窗口结果收敛到事件级报告

## 关键决策

1. 高置信度 SVM 结果优先
2. 事件级报告包含 `threats` 数组与 `statistics` 摘要

## 代码落地

- `edge-agent/app/main.py`: 结果聚合逻辑