---
name: central-edge-model-service-vllm-design
description: vLLM 迁移：从 llama.cpp + GGUF 到 vLLM + HuggingFace weights
type: project
status: completed
completed_at: 2026-04-17
archived_at: 2026-04-18
---

# Central Edge Model Service vLLM Migration Design (已完成)

## 核心成果

- **vLLM 部署**: `central-edge-model-service/` 使用 vLLM 托管 `qwen3.5-0.8b`
- **OpenAI-compatible API**: `/v1/chat/completions` 接口
- **GGUF 退役**: 不再依赖 GGUF 量化与 llama.cpp

## 关键决策

1. 直接使用 HuggingFace 完整权重
2. 为未来 LoRA adapter 接入预留 `CLASSIFICATION_ADAPTER_NAME` 配置位
3. `llm-service-engineer` agent 退役，改用 `central-edge-model-service-engineer`

## 代码落地

- `central-edge-model-service/`: vLLM 代理服务
- `edge-agent/app/main.py`: 切换到 `CLASSIFICATION_MODEL_BASE_URL` + OpenAI-compatible 接口

## 环境变量

| 变量 | 默认值 |
|------|--------|
| `CLASSIFICATION_MODEL_BASE_URL` | `http://central-edge-model-service:8090` |
| `CLASSIFICATION_MODEL_NAME` | `qwen3.5-0.8b` |
| `CLASSIFICATION_ADAPTER_NAME` | 空 (默认关闭) |

## 测试覆盖

- `edge-agent/tests/test_model_client.py`: 分类客户端测试
