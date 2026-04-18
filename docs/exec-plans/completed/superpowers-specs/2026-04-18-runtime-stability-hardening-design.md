---
name: runtime-stability-hardening-design
description: 为 edge 分类链路与中心模型代理补齐失败路径、防回归测试与运行契约校验
type: project
status: implemented
updated_at: 2026-04-18
implementation: edge-agent/app/classification_model_client.py, central-edge-model-service/app/main.py
tests: edge-agent/tests/test_model_client.py, central-edge-model-service/tests/test_proxy.py, central-edge-model-service/tests/test_config.py, tests/test_container_slimming_contracts.py
---

# Runtime Stability Hardening Design

## Goal

在不改变当前主业务拓扑的前提下，提升以下链路的稳定性与可回归性：

- `edge-agent -> central-edge-model-service -> vLLM`
- `docker-compose` 与服务配置契约
- 相关单元测试与契约测试

本轮目标不是增加新功能，而是让异常路径、配置边界和运行假设更加清晰、可测、可维护。

## Context

当前仓库已经完成以下演进：

- 默认 edge 分类运行时已从 `llm-service + llama.cpp + GGUF` 切换为 `central-edge-model-service + vLLM + HuggingFace weights`
- `edge-agent` 已切换到 OpenAI-compatible `POST /v1/chat/completions`
- `central-agent` 继续使用 `EXTERNAL_LLM_*` 外部 API 路径，不与 edge 分类模型服务耦合

当前已有基础测试，但仍存在几个稳定性薄点：

- `edge-agent` 模型客户端对坏响应、空响应、连接失败等失败路径覆盖不足
- `central-edge-model-service` 代理层对坏请求、上游失败、鉴权边界的测试还不够细
- 默认运行约束目前主要靠文档和少量 compose 断言守护，缺少更明确的回归保护

## Non-Goals

- 不接入 LoRA adapter 加载逻辑
- 不调整 `edge-agent` 五阶段主检测流程
- 不改造 `central-agent` 的外部 API 客户端实现
- 不新增新的跨服务产品能力
- 不引入复杂重试、队列或熔断系统

## Design Principles

### 1. Fail Fast, Fail Predictably

模型服务异常时，调用方应拿到稳定、有限、可预期的错误类型，而不是泄漏随机实现细节。

### 2. Tests First for All New Behavior

所有修补从失败测试开始，先证明缺口存在，再做最小实现修复。

### 3. Guard the New Runtime Contract

仓库默认运行时必须继续指向：

- `central-edge-model-service`
- `./model:/models:ro`
- `/models/qwen3.5-0.8b`
- `ENABLE_ADAPTERS=false`

任何对旧 `llm-service` 主路径的回退都应被测试捕获。

### 4. Keep Central-Agent Isolated

`central-agent` 保持独立的 `EXTERNAL_LLM_*` 配置与调用路径，不与 edge 分类模型服务共享配置名、客户端或 compose 依赖。

## Scope

### A. edge-agent 模型客户端异常边界

聚焦文件：

- `edge-agent/app/classification_model_client.py`
- `edge-agent/tests/test_model_client.py`

需要守住的行为：

- 上游超时返回稳定错误码
- 上游连接失败或 HTTP 错误返回稳定错误码
- 响应缺少 `choices[0].message.content` 时给出明确错误
- `content` 不是字符串时给出明确错误
- adapter 名为空时继续使用基础模型名

如无必要，不增加重试逻辑；优先保证错误边界和测试覆盖。

### B. central-edge-model-service 代理层边界

聚焦文件：

- `central-edge-model-service/app/main.py`
- `central-edge-model-service/app/config.py`
- `central-edge-model-service/tests/test_proxy.py`
- `central-edge-model-service/tests/test_config.py`

需要守住的行为：

- API key 开启时，错误 bearer 返回 `401`
- 非法 JSON 请求体不会产生未处理异常
- 上游超时、连接失败、HTTP 5xx 统一映射为 `503`
- `/health` 返回的字段继续反映当前 vLLM 代理配置
- adapter 预留位存在，但默认关闭

### C. 运行契约与防回退测试

聚焦文件：

- `tests/test_container_slimming_contracts.py`
- 必要时补充相关文档说明

需要守住的行为：

- compose 默认继续依赖 `central-edge-model-service`
- `MODEL_PATH=/models/qwen3.5-0.8b`
- `./model:/models:ro`
- `ENABLE_ADAPTERS=false`
- `DEFAULT_ADAPTER=` 空字符串
- `central-agent` 继续使用 `EXTERNAL_LLM_*`

## Expected Changes

### edge-agent

- 补足模型客户端失败路径测试
- 仅在测试证明缺口时做最小实现修补
- 保持主检测流程与 JSON 契约不变

### central-edge-model-service

- 补足代理层的失败路径与配置测试
- 在必要时明确将坏请求或坏上游响应映射为稳定 HTTP 行为
- 保持 `/v1/chat/completions` 作为唯一主路径

### docs / tech debt

- 仅在实现与文档不一致时做最小同步
- 若发现新的稳定性缺口，可追加到 `docs/exec-plans/tech-debt.md`

## Testing Strategy

本轮测试分三层：

1. 模型客户端单元测试
   - 超时
   - HTTP 错误
   - 响应格式错误
   - adapter/base model 选择

2. 代理层单元测试
   - bearer 校验
   - 非法请求体
   - 上游失败映射
   - 健康检查与配置默认值

3. 仓库级契约测试
   - compose 与模型挂载路径
   - adapter 默认关闭
   - `central-agent` 外部 LLM 配置隔离

## Acceptance Criteria

1. `edge-agent` 在模型服务失败时返回稳定、可测试的错误边界
2. `central-edge-model-service` 对坏请求和坏上游响应表现稳定，不出现未处理异常
3. 默认运行时继续指向 `central-edge-model-service + vLLM + HuggingFace weights`
4. 配置中继续保留 adapter 位，但默认关闭
5. `central-agent` 不受本轮加固影响
6. 新增或更新测试能覆盖本轮修补点并稳定通过

## Risks

### Risk 1: 为了补测试而过度改实现

控制方式：

- 只在失败测试明确指出缺口时改实现
- 不顺手重构无关代码

### Risk 2: 错误映射过粗导致排障信息不足

控制方式：

- 对外仍保持稳定错误码/状态码
- 必要时在错误消息中保留有限的上游上下文

### Risk 3: 配置契约回归没有被及时发现

控制方式：

- 将关键路径、关键环境变量和 adapter 默认值写入自动化测试

## Done Definition

满足以下条件才算完成：

- 相关失败路径测试先失败、后通过
- 目标测试集全绿
- `docker compose config` 继续通过
- 仓库扫描未发现新的默认运行时回退
- 文档与实现没有明显冲突
