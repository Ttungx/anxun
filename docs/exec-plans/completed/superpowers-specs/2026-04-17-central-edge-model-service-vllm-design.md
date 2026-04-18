---
name: central-edge-model-service-vllm-design
description: 使用 vLLM 将 edge 分类模型集中部署到 central-edge-model-service，并把 edge-agent 切换到 OpenAI-compatible 接口
type: project
status: implemented
updated_at: 2026-04-18
implementation: central-edge-model-service/app/main.py, edge-agent/app/classification_model_client.py
tests: central-edge-model-service/tests/test_config.py, central-edge-model-service/tests/test_proxy.py, edge-agent/tests/test_model_client.py
---

# Central Edge Model Service vLLM Design

## Goal

将当前 edge 侧本地 `llm-service + llama.cpp + GGUF` 分类链路，重构为：

`edge-agent -> central-edge-model-service -> vLLM -> Qwen3.5-0.8B`

在保持 `edge-agent` 检测主流程不变的前提下：

- 改用 vLLM 的 OpenAI-compatible 接口
- 直接使用 HuggingFace 完整权重，不再依赖 `GGUF`
- 为未来 LoRA adapter 接入预留位置
- 保持 `central-agent` 继续使用外部 API，不与 edge 分类模型服务耦合

## Context

当前仓库的 edge 分类主链路是：

`console -> edge-agent -> llm-service -> llama.cpp -> GGUF`

其中：

- `edge-agent` 负责流量重组、SVM 初筛、prompt 构造、模型调用、结构化解析和事件上报
- `llm-service` 是本地 `llama.cpp` 服务，暴露 `POST /completion`
- 当前模型交付形态是 `Qwen3.5-0.8B-Q4_K_M.gguf`

现在项目方向调整为：

- 把 edge 分类模型统一部署到中心侧私网服务
- 各个 edge 实例继续保留自己的检测与编排逻辑
- `edge-agent` 远程调用统一模型服务完成分类
- `central-agent` 仍通过外部 API 做案件复核与综合分析

已知前提：

- `model/qwen3.5-0.8b/` 目录中已放入完整 HuggingFace 权重
- v1 暂不接入 adapter
- 未来仍计划接入 LoRA adapter，因此本次重构必须预留接入点
- `edge-agent -> central-edge-model-service` 允许在校内内网传输分类输入，只要不作为长期持久化数据落盘

## Non-Goals

- 本次不接入 LoRA adapter
- 本次不训练新模型
- 本次不改造 `central-agent` 的外部 API 推理路径
- 本次不把 prompt 生成、标签解析或案件逻辑搬到中心模型服务
- 本次不保留 `POST /completion` 作为长期双栈协议
- 本次不继续维护 `GGUF` 作为 edge 分类运行时交付格式

## Architecture

## Topology

重构后的目标拓扑为：

```text
console -> edge-agent -> central-edge-model-service
console -> central-agent
edge-agent -> central-agent
```

其中：

- `edge-agent` 仍负责边缘检测闭环
- `central-edge-model-service` 只负责 edge 分类模型推理
- `central-agent` 仍负责案件、纠错、跨 edge 关联

## Service Responsibilities

### edge-agent

继续负责：

- 本地 pcap 处理、五元组重组、双重截断
- SVM 初筛
- 分类 prompt / messages 构造
- 调用分类模型服务
- 解析 JSON 分类契约
- 组装 threats / reports / event package
- 向 `central-agent` 上报结构化事件

不负责：

- 托管模型权重
- 管理 vLLM 生命周期
- 管理 adapter 文件

### central-edge-model-service

负责：

- 托管 `Qwen3.5-0.8B` HuggingFace 权重
- 使用 vLLM 暴露 OpenAI-compatible API
- 提供统一的中心侧 edge 分类推理入口
- 预留未来 adapter 配置位

不负责：

- prompt 模板业务语义
- JSON 输出解析
- guardrail
- case review
- cross-edge correlation
- `central-agent` 的外部 API 代理职责

### central-agent

保持现状：

- 继续通过 `EXTERNAL_LLM_*` 调用外部 API
- 不复用 `central-edge-model-service`
- 不接管边缘主检测链

## API Design

## Protocol Choice

`edge-agent` 不再调用旧的 `POST /completion`，而是统一切换到 vLLM 原生 OpenAI-compatible 接口：

- `POST /v1/chat/completions`

原因：

- 避免长期维护 `llama.cpp` 兼容协议
- 直接对齐 vLLM 官方接口
- 为未来 adapter、多模型和更标准的客户端抽象留出空间

## Edge Client Abstraction

`edge-agent` 中新增独立模型客户端抽象层，避免业务主流程直接依赖某个 HTTP 协议细节。

建议结构：

```text
edge-agent/app/
├── classification_model_client.py
└── ...
```

建议职责：

- `ClassificationModelClient`
  - 统一分类模型请求入口
- `OpenAICompatibleModelClient`
  - v1 实现
  - 负责向 `/v1/chat/completions` 发起请求
  - 负责把响应文本提取成现有分类契约可消费的字符串

主检测流程只调用 client，不直接拼接 vLLM HTTP 细节。

## Message Contract

v1 仍由 `edge-agent` 负责构造消息：

- `system`
- `user`

其中分类契约仍要求模型返回严格 JSON。

这意味着：

- prompt 构造逻辑继续保留在 `edge-agent`
- `classification_contract.py` 继续作为输出契约唯一来源
- vLLM 只负责生成，不负责业务解释

## Configuration

## edge-agent

新增并替换环境变量：

- `CLASSIFICATION_MODEL_BASE_URL`
  - 替代当前 `LLM_SERVICE_URL`
- `CLASSIFICATION_MODEL_NAME`
  - v1 固定为基础模型标识
- `CLASSIFICATION_API_KEY`
  - 可选；预留校内私网鉴权
- `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS`
  - 控制对中心模型服务的调用超时
- `CLASSIFICATION_ADAPTER_NAME`
  - v1 默认空字符串，仅预留未来接入位

兼容策略：

- 本次重构后主代码路径只使用 `CLASSIFICATION_*`
- 如需短期回滚，可在部署层恢复旧 `llm-service`
- 代码层不继续长期保留旧 `LLM_SERVICE_URL` 主路径

## central-edge-model-service

新增独立目录：

```text
central-edge-model-service/
├── Dockerfile
├── README.md
├── requirements.txt
└── app/
```

建议配置项：

- `MODEL_PATH=/models/qwen3.5-0.8b`
- `MODEL_NAME=qwen3.5-0.8b`
- `HOST=0.0.0.0`
- `PORT=8090`
- `API_KEY=...` 可选
- `ENABLE_ADAPTERS=false`
- `DEFAULT_ADAPTER=` 空

说明：

- v1 `ENABLE_ADAPTERS=false`
- 未来 adapter 接入时，只扩展该服务的模型加载配置与启动参数，不改变 `edge-agent` 主流程

## Model Format and Adapter Strategy

## v1 Model Format

v1 使用 HuggingFace 完整权重，不使用 `GGUF`。

原因：

- 运行时改为 vLLM
- vLLM 直接面向 HuggingFace 权重生态
- 当前目标是尽快完成服务化切换，并为 adapter 预留位置

因此：

- `model/qwen3.5-0.8b/` 目录应保存可直接供 vLLM 加载的完整权重
- 不再要求保留 `Q4_K_M.gguf` 作为主运行时依赖

## Future Adapter Slot

本次不加载 adapter，但必须在设计上预留以下能力：

- 中心模型服务可按配置启用 adapter
- `edge-agent` 请求可按 model / adapter 标识选择推理目标
- 默认 adapter 为空时，走 base model

v1 只要求“接口和配置上可扩展”，不要求实现真正的 adapter 切换。

## Deployment Design

## Compose Changes

`docker-compose.yml` 需要完成以下方向性重构：

- 移除 `llm-service` 作为默认 edge 分类服务
- 新增 `central-edge-model-service`
- 所有 `edge-agent` 实例统一指向该中心模型服务
- `central-agent` 保持原有配置

建议结果：

- `edge-agent`
- `edge-agent-edge2`
- `edge-agent-edge3`

都通过：

- `CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090`

访问中心模型服务。

## Network Boundary

`central-edge-model-service` 仅作为校内私网服务暴露，不作为公网服务设计。

建议：

- 默认仅加入内部 Docker 网络或校内私网
- 支持 API Key
- 后续可增强到 TLS / mTLS

## Error Handling

重构后，`edge-agent` 的错误语义保持稳定：

- 模型服务超时
- 模型服务 4xx/5xx
- 非法响应结构

都应继续映射到当前边缘链路可理解的“模型服务不可用”语义，不把底层 vLLM 实现细节暴露给上层结果结构。

现有 `classification_contract.py` 的失败降级逻辑应保留：

- 非 JSON 输出降级
- 非法标签降级
- parse failure 保守落到 `Suspicious`

## Migration Strategy

采用单阶段主路径切换，但保留部署级回退点。

### Step 1

新增 `central-edge-model-service/` 并完成 vLLM 基础服务接入。

### Step 2

为 `edge-agent` 增加模型客户端抽象层，替代当前直接调用 `/completion` 的逻辑。

### Step 3

把主调用协议切换到 `/v1/chat/completions`。

### Step 4

更新 `docker-compose.yml` 与相关部署文档。

### Step 5

保留“如需回退，可恢复旧 `llm-service`”的部署说明，但不在代码主路径里长期维护双协议。

## Verification

本次重构完成后，至少需要满足：

1. `edge-agent` 能通过 `/v1/chat/completions` 成功调用中心模型服务
2. 当前 JSON 分类契约仍可用
3. 单 edge 模式可以跑通检测流程
4. multi-edge 模式中多个 edge 可以共享同一个中心模型服务
5. `central-agent` 不受影响，仍继续使用外部 API
6. 运行时不再依赖 `GGUF`
7. 配置中已明确出现未来 adapter 预留位，但默认关闭

## Risks

### Risk 1: 网络引入额外延迟

后果：

- 边缘分类耗时上升

缓解：

- 保持校内私网部署
- 配置合理超时
- 保持 edge 主流程中错误可降级

### Risk 2: vLLM 运行环境复杂度高于 llama.cpp

后果：

- 部署依赖增加

缓解：

- 把所有重依赖收口到 `central-edge-model-service`
- 不把 vLLM / torch / transformers 引入 `edge-agent`

### Risk 3: 未来 adapter 接入点设计不足

后果：

- 后续再次大改协议

缓解：

- 本次先把 adapter 相关配置位与命名空间留出来
- 把 adapter 选择逻辑限定在中心模型服务和模型客户端层

### Risk 4: 旧文档与旧命名误导实现

后果：

- 代码与文档职责边界不一致

缓解：

- 在本设计落地后同步更新部署与架构文档
- 明确 `llm-service` 已不再是默认 edge 分类运行时

## Acceptance Criteria

以下条件同时满足，才认为本设计达成：

- 仓库默认分类运行时从 `llama.cpp + GGUF` 切换到 `vLLM + HuggingFace weights`
- `edge-agent` 使用 OpenAI-compatible 接口而非 `/completion`
- `central-edge-model-service` 成为共享的 edge 分类模型服务
- `central-agent` 与共享 edge 分类模型服务职责分离
- v1 不接 adapter，但未来 adapter 接入不需要重新设计主链协议
