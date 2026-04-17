---
name: edge-classification-contract-design
description: edge 侧结构化分类契约设计，负责 prompt、解析和标签规范化
type: subproject
status: implemented
updated_at: 2026-04-17
implementation: edge-agent/app/classification_contract.py
tests: edge-agent/tests/test_classification_contract.py
---

# Edge Classification Contract Design

## Goal

把 edge 侧 LLM 分类从“自由文本 + 脆弱关键词解析”升级为“严格 JSON 契约 + 稳定字段输出”，为后续 guardrail、incident 聚合和 central/console 消费提供可信输入。

## Scope

本子设计只负责以下事情：

- 设计 JSON-only prompt 约束
- 定义允许标签集合
- 定义解析结果对象与解析失败状态
- 在 edge 分类链路里替换掉自由文本解析

明确不负责：

- guardrail 纠偏
- incident 聚合
- central/console 展示
- 上传路由语义

## Design

### Prompt Contract

LLM 必须返回单个 JSON 对象，且标签只能来自以下白名单：

- `Malware`
- `Exploit`
- `C2`
- `Scan`
- `DDoS`
- `Suspicious`
- `Normal`

输出中若出现任何额外自然语言，都视为契约失败。

### Parse Result

edge 侧需要一个稳定的解析结果对象，至少包含：

- `label`
- `confidence`
- `rationale`
- `evidence_signals`
- `parse_status`
- `raw_response`
- `guardrail_candidate`

其中：

- 非 JSON 输出记为 `parse_failed`
- JSON 缺失关键字段可记为 `parse_incomplete`
- 非法标签记为 `invalid_label`
- 上述异常情况统一保守降级到 `Suspicious`

### Edge Integration

分类主链路应当通过一个独立 helper 生成 prompt 并解析响应，而不是把 prompt 拼接和字符串判断散落在 `traffic_tokenizer.py` 与 `main.py` 中。

## Files

- `edge-agent/app/classification_contract.py`
- `edge-agent/app/traffic_tokenizer.py`
- `edge-agent/app/main.py`
- `edge-agent/tests/test_classification_contract.py`

## Acceptance Criteria

1. 合法 JSON 输出能稳定解析
2. 非 JSON、非法标签、缺字段输出都会保守降级到 `Suspicious`
3. 下游代码读取的是稳定字段，不再依赖关键词包含判断

## Dependency

这是后续 Workstream B 的前置接口设计。只有这一条稳定之后，guardrail 和 incident 聚合才能安全接入。
