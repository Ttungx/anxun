---
name: edge-classification-contract-design
description: edge 侧结构化分类契约设计
type: subproject
status: completed
completed_at: 2026-04-17
---

# Edge Classification Contract Design (已完成)

## 核心成果

- **Prompt 模板**: `TrafficTokenizer.tokenize_flow()` 生成分类 prompt
- **JSON 解析**: `parse_llm_response()` 提取 `final_label`, `secondary_label`, `llm_confidence`
- **标签归一化**: `Botnet -> Malware`, `C&C -> C2`, `Other -> Suspicious`

## 关键决策

1. 分类结果必须是结构化 JSON
2. 模型返回非 JSON 时降级到 SVM 标签

## 代码落地

- `edge-agent/app/tokenizer.py`: `TrafficTokenizer` 实现
