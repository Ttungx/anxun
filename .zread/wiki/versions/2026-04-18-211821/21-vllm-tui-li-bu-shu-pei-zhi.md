`central-edge-model-service` 采用边车架构部署 vLLM 推理服务，在同一容器内运行 vLLM 引擎与 FastAPI 代理层，为所有边缘节点提供共享的分类推理能力。该服务默认加载 Qwen3.5-0.8B 模型，通过 OpenAI 兼容的 `/v1/chat/completions` 端点接收请求，是整个检测流水线的核心推理基础设施。

Sources: [central-edge-model-service/README.md](central-edge-model-service/README.md#L1-L30)

## 边车架构设计

服务内部启动两个进程：vLLM 服务监听 `127.0.0.1:8000`，FastAPI 代理服务监听 `0.0.0.0:8090`。代理层负责请求转发、健康检查与认证校验，将 OpenAI 兼容格式的请求透传至 vLLM 引擎。这种架构将推理引擎的复杂性封装在容器内部，外部调用者只需关注标准的 OpenAI API 契约，无需了解底层 vLLM 配置细节。

```mermaid
graph LR
    A[Edge Agent 1] --> D[FastAPI Proxy<br/>:8090]
    B[Edge Agent 2] --> D
    C[Edge Agent 3] --> D
    D --> E[vLLM Engine<br/>127.0.0.1:8000]
    E --> F[GPU / CUDA]
    
    style D fill:#e1f5ff
    style E fill:#fff3e0
    style F fill:#fce4ec
```

启动脚本通过进程监控确保两个服务的生命周期一致：任一进程异常退出都会触发全容器清理，避免出现代理层存活但推理引擎已崩溃的半残状态。健康检查端点 `/health` 会探测 vLLM 的就绪状态，只有当 vLLM 引擎真正完成模型加载并准备好接收推理请求时，才会向上游返回 `upstream_ready: true`。

Sources: [central-edge-model-service/start.sh](central-edge-model-service/start.sh#L1-L45), [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L20-L42)

## 核心配置参数

配置通过环境变量注入，支持在 `docker-compose.yml` 或容器启动命令中覆盖默认值。以下是关键配置项及其作用范围：

| 环境变量 | 默认值 | 作用说明 |
|---------|--------|---------|
| `MODEL_PATH` | `/models/qwen3.5-0.8b` | 容器内模型权重路径，需与宿主机挂载路径对应 |
| `MODEL_NAME` | `qwen3.5-0.8b` | 服务标识名，用于 API 响应中的 `model` 字段 |
| `VLLM_BASE_URL` | `http://127.0.0.1:8000` | vLLM 引擎监听地址，代理层通过此地址转发请求 |
| `VLLM_GPU_MEMORY_UTILIZATION` | `0.8` | GPU 显存占用比例，vLLM 会预分配对应比例的显存用于 KV Cache |
| `UPSTREAM_TIMEOUT_SECONDS` | `60.0` | 代理层等待 vLLM 响应的超时时间 |
| `API_KEY` | 空 | 可选的请求认证密钥，启用后需在请求头携带 `Authorization: Bearer <key>` |
| `HOST` / `PORT` | `0.0.0.0` / `8090` | 代理服务监听地址与端口 |

GPU 显存利用率参数直接影响推理吞吐量与延迟：较高的值（如 0.9）能容纳更长的上下文或更大的批量，但可能因显存碎片导致 OOM；较低的值（如 0.6）更稳定但会限制并发能力。对于 Qwen3.5-0.8B 这类小参数模型，0.8 是平衡性能与稳定性的推荐值。

Sources: [central-edge-model-service/app/config.py](central-edge-model-service/app/config.py#L9-L22), [docker-compose.yml](docker-compose.yml#L20-L30)

## 容器编排与资源约束

在 `docker-compose.yml` 中，服务显式声明了 GPU 设备请求与资源配额。GPU 通过 `deploy.resources.reservations.devices` 配置，要求宿主机 Docker 已集成 NVIDIA Container Toolkit。CPU 和内存限制确保服务不会因模型加载或异常请求耗尽宿主机资源。

```yaml
deploy:
  resources:
    limits:
      cpus: "4"
      memory: 4096M
    reservations:
      cpus: "2"
      memory: 2048M
      devices:
        - driver: nvidia
          count: 1
          capabilities: [gpu]
```

模型权重通过只读卷挂载：`./model:/models:ro`，避免容器意外修改宿主机模型文件。多 Edge 场景下，三个 `edge-agent` 实例通过 `depends_on.condition: service_healthy` 依赖关系确保只有当 `central-edge-model-service` 的 vLLM 引擎完全就绪后，边缘节点才会启动并向其发送推理请求。

Sources: [docker-compose.yml](docker-compose.yml#L14-L33), [central-edge-model-service/Dockerfile](central-edge-model-service/Dockerfile#L33-L38)

## GPU 运行时环境配置

vLLM 的正常工作依赖于完整的 GPU 软件栈：NVIDIA 显卡驱动 → CUDA 库 → Docker GPU runtime。宿主机仅安装显卡驱动不足以让容器访问 GPU，必须配置 NVIDIA Container Toolkit 使 Docker 能将 GPU 设备暴露给容器。未正确配置时的典型错误包括：

- `Failed to infer device type`：vLLM 无法检测到 GPU 设备
- `libcuda.so.1: cannot open shared object file`：容器内缺少 CUDA 动态库
- `could not select device driver "nvidia"`：Docker 未识别 GPU runtime

环境验证步骤应在部署前执行：运行 `nvidia-smi` 确认驱动可用，执行 `docker run --rm --gpus all nvidia/cuda:13.0.1-base-ubuntu24.04 nvidia-smi` 验证容器能否访问 GPU。若后者失败，需安装 NVIDIA Container Toolkit 并重启 Docker 服务。

Sources: [docs/比赛文档/GPU运行环境与启动排障说明.md](docs/比赛文档/GPU运行环境与启动排障说明.md#L1-L115)

## 请求处理流程

FastAPI 代理层暴露标准的 OpenAI Chat Completions API，请求体结构如下：

```json
{
  "model": "qwen3.5-0.8b",
  "messages": [
    {"role": "system", "content": "You are a classifier."},
    {"role": "user", "content": "Classify this traffic..."}
  ],
  "temperature": 0.1,
  "max_tokens": 100
}
```

代理层收到请求后执行三步操作：首先验证 `Authorization` 头（若 `API_KEY` 已配置），然后将请求体原样转发至 `http://127.0.0.1:8000/v1/chat/completions`，最后将 vLLM 的响应返回给调用方。错误处理逻辑区分客户端错误（4xx）与服务端错误（5xx）：vLLM 返回 4xx 时代理层统一响应 400，vLLM 返回 5xx 或网络故障时代理层响应 503 并标记上游不可用。

Sources: [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L44-L81), [edge-agent/app/classification_model_client.py](edge-agent/app/classification_model_client.py#L33-L83)

## 健康检查机制

服务健康状态由两个维度构成：进程存活与引擎就绪。进程监控通过启动脚本的 `while kill -0` 循环实现，确保任一进程退出时容器立即终止。引擎就绪通过 `/health` 端点暴露，该端点异步探测 vLLM 的健康状态并返回结构化信息：

```json
{
  "status": "ok",
  "service": "central-edge-model-service",
  "model_name": "qwen3.5-0.8b",
  "upstream_ready": true,
  "adapters_enabled": false,
  "default_adapter": ""
}
```

Docker Compose 的健康检查命令 `python -c "import json, urllib.request; data = json.load(urllib.request.urlopen('http://localhost:8090/health', timeout=5)); raise SystemExit(0 if data.get('upstream_ready') else 1)"` 解析 JSON 响应并根据 `upstream_ready` 字段决定容器健康状态。只有当健康检查通过后，依赖此服务的 `edge-agent` 才会启动。

Sources: [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L20-L27), [central-edge-model-service/app/openapi.py](central-edge-model-service/app/openapi.py#L4-L13)

## 适配器扩展预留

当前版本（v1）仅支持基础模型推理，适配器相关配置为预留接口。`ENABLE_ADAPTERS` 与 `DEFAULT_ADAPTER` 环境变量已定义但未在启动脚本中使用，未来版本计划支持 LoRA 等轻量级适配器切换，使单一模型服务能通过不同适配器响应不同场景的分类需求。适配器启用后，请求中的 `model` 字段将用于指定适配器名称，代理层会将其映射到对应的 LoRA 权重。

Sources: [central-edge-model-service/README.md](central-edge-model-service/README.md#L19-L27)

## 相关主题

- [共享分类模型服务](20-gong-xiang-fen-lei-mo-xing-fu-wu)：服务的整体定位与调用契约
- [结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji)：推理请求的 Prompt 模板设计
- [容器编排与资源约束](31-rong-qi-bian-pai-yu-zi-yuan-yue-shu)：多服务编排与资源配额管理
- [失败隔离与降级策略](32-shi-bai-ge-chi-yu-jiang-ji-ce-lue)：上游不可用时的错误处理与降级方案