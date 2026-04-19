共享分类模型服务是探微系统中的**推理能力集中化节点**，为所有边缘智能体提供统一的LLM分类推理入口。该服务采用**代理架构模式**，前端暴露OpenAI兼容的Chat Completions API，后端对接co-located vLLM推理引擎，实现模型能力的共享访问、流量控制与故障隔离。作为三层架构中的能力中枢，它将GPU密集型推理任务从边缘侧剥离，确保资源受限的边缘节点能够以极低开销获得大模型分类能力。

Sources: [docker-compose.yml](docker-compose.yml#L8-L24) [central-edge-model-service/README.md](central-edge-model-service/README.md#L1-L10)

## 架构定位与职责边界

```mermaid
flowchart TB
    subgraph Edge["边缘侧"]
        EA1[Edge Agent 1]
        EA2[Edge Agent 2]
        EA3[Edge Agent 3]
    end
    
    subgraph Service["共享模型服务容器"]
        direction TB
        Proxy[FastAPI代理层<br/>:8090]
        vLLM[vLLM推理引擎<br/>:8000]
        Model[Qwen3.5-0.8B<br/>模型权重]
    end
    
    subgraph Resources["外部资源"]
        GPU[NVIDIA GPU]
        ModelVol[模型卷挂载<br/>./model:/models:ro]
    end
    
    EA1 -->|OpenAI API| Proxy
    EA2 -->|OpenAI API| Proxy
    EA3 -->|OpenAI API| Proxy
    
    Proxy -->|本地转发| vLLM
    vLLM -->|加载| Model
    vLLM -.->|CUDA调用| GPU
    ModelVol -.->|只读挂载| Model
```

该服务位于[三层架构拓扑](6-san-ceng-jia-gou-tuo-bu-yu-zhi-ze-bian-jie)的**中心服务层**，承担以下核心职责：

| 职责维度 | 具体内容 | 设计意图 |
|---------|---------|---------|
| **推理代理** | 接收OpenAI兼容请求，转发至内部vLLM引擎 | 解耦API协议与推理实现，支持后端无缝升级 |
| **能力共享** | 多个Edge Agent共享同一推理实例 | 避免GPU资源碎片化，提升硬件利用率 |
| **故障隔离** | 捕获上游异常，映射为标准HTTP错误 | 防止vLLM故障传播至边缘侧，提供优雅降级 |
| **健康监测** | `/health`端点实时反映vLLM就绪状态 | 支持容器编排健康检查，确保服务可用性 |
| **认证守卫** | 可选Bearer Token验证 | 防止未授权访问，满足安全合规要求 |

Sources: [docker-compose.yml](docker-compose.yml#L8-L24) [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L12-L81)

## 运行时契约

共享分类模型服务的运行时行为由以下契约定义，确保服务在容器编排环境中具备可预测的生命周期与资源边界。

### 端口与网络

服务在容器内部同时运行两个进程，各自监听独立端口：

| 进程 | 内部端口 | 外部映射 | 协议 |
|-----|---------|---------|------|
| **FastAPI代理** | 8090 | `8090:8090` | HTTP/OpenAI API |
| **vLLM推理引擎** | 8000 | 无（仅容器内部） | HTTP/vLLM内部协议 |

边缘智能体通过Docker内部网络`tanwei-internal`访问代理端口，请求路径为`http://central-edge-model-service:8090/v1/chat/completions`。

Sources: [central-edge-model-service/start.sh](central-edge-model-service/start.sh#L10-L12) [docker-compose.yml](docker-compose.yml#L15-L16)

### 模型加载规范

模型权重通过**只读卷挂载**方式注入容器，避免镜像体积膨胀并支持模型热更新：

```yaml
volumes:
  - ./model:/models:ro  # 宿主机模型目录 → 容器内/models
environment:
  - MODEL_PATH=/models/qwen3.5-0.8b  # 容器内模型路径
  - MODEL_NAME=qwen3.5-0.8b          # 模型标识符
```

当前版本(v1)采用**纯基础模型**运行模式，不加载LoRA等适配器，适配器开关`ENABLE_ADAPTERS`与`DEFAULT_ADAPTER`为预留配置，将在后续版本激活。

Sources: [docker-compose.yml](docker-compose.yml#L17-L23) [central-edge-model-service/Dockerfile](central-edge-model-service/Dockerfile#L30-L32)

### 资源约束声明

服务对GPU资源有硬性依赖，并通过Docker资源限制防止单容器资源饥饿：

| 资源类型 | 限制值 | 预留值 | 说明 |
|---------|-------|-------|------|
| **CPU** | 4核 | 2核 | 支持vLLM推理线程与代理转发 |
| **内存** | 4096MB | 2048MB | 模型推理内存缓冲 |
| **GPU** | 1设备 | 1设备 | NVIDIA GPU，用于CUDA加速 |

GPU显存利用率通过`VLLM_GPU_MEMORY_UTILIZATION=0.8`参数控制，为系统其他进程预留20%显存空间。

Sources: [docker-compose.yml](docker-compose.yml#L24-L32)

## 启动流程与进程管理

服务采用**双进程协同架构**，由`start.sh`脚本编排启动顺序与生命周期管理：

```mermaid
sequenceDiagram
    participant Docker as Docker容器
    participant Start as start.sh
    participant vLLM as vLLM进程
    participant Uvicorn as Uvicorn进程
    
    Docker->>Start: 执行CMD ["sh", "/app/start.sh"]
    Start->>vLLM: 后台启动 vllm serve
    Note over vLLM: 加载模型权重<br/>监听 :8000
    Start->>Uvicorn: 后台启动 FastAPI代理
    Note over Uvicorn: 监听 :8090<br/>等待vLLM就绪
    loop 健康检查循环
        Start->>Start: sleep 1<br/>检查进程存活
    end
    alt vLLM进程退出
        vLLM-->>Start: 退出信号
        Start->>Uvicorn: 触发cleanup清理
        Start->>vLLM: 等待退出码
    else Uvicorn进程退出
        Uvicorn-->>Start: 退出信号
        Start->>vLLM: 触发cleanup清理
        Start->>Uvicorn: 等待退出码
    end
```

启动脚本通过`trap cleanup EXIT INT TERM`注册信号处理器，确保容器终止时两个进程同步优雅关闭，避免推理请求中断或模型文件损坏。

Sources: [central-edge-model-service/start.sh](central-edge-model-service/start.sh#L1-L45)

## API接口规范

服务对外暴露两个HTTP端点，遵循OpenAI API兼容协议，支持边缘智能体通过标准客户端库调用。

### 健康检查端点

`GET /health`端点用于容器编排健康检查与服务发现，返回vLLM上游的就绪状态：

```json
{
  "status": "ok",           // "ok" 或 "starting"
  "service": "central-edge-model-service",
  "model_name": "qwen3.5-0.8b",
  "upstream_ready": true,   // vLLM是否就绪
  "adapters_enabled": false, // 当前版本固定为false
  "default_adapter": ""      // 当前版本固定为空
}
```

Docker健康检查通过以下命令验证`upstream_ready`字段：当vLLM未就绪时返回退出码1，触发容器重启策略。

Sources: [central-edge-model-service/app/openapi.py](central-edge-model-service/app/openapi.py#L4-L13) [docker-compose.yml](docker-compose.yml#L33-L37)

### 分类推理端点

`POST /v1/chat/completions`端点实现OpenAI Chat Completions API兼容协议，接收分类请求并转发至vLLM引擎：

**请求格式**：
```json
{
  "model": "qwen3.5-0.8b",
  "messages": [
    {"role": "system", "content": "你是一个网络流量分类器..."},
    {"role": "user", "content": "分类以下流量特征..."}
  ],
  "temperature": 0.1,
  "max_tokens": 256
}
```

**响应格式**（透传vLLM响应）：
```json
{
  "id": "chatcmpl-1",
  "object": "chat.completion",
  "model": "qwen3.5-0.8b",
  "choices": [{
    "index": 0,
    "message": {
      "role": "assistant",
      "content": "{\"category\": \"malware\", \"confidence\": 0.95}"
    }
  }]
}
```

Sources: [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L64-L81) [edge-agent/app/classification_model_client.py](edge-agent/app/classification_model_client.py#L26-L79)

## 认证与安全机制

服务支持**可选的Bearer Token认证**，通过环境变量`API_KEY`控制：

| 认证模式 | 配置 | 行为 |
|---------|------|------|
| **匿名访问** | `API_KEY=""` 或未设置 | 不验证Authorization头 |
| **Token认证** | `API_KEY="secret-key"` | 要求`Authorization: Bearer secret-key` |

认证失败返回`401 Unauthorized`，响应体包含`{"detail": "Unauthorized"}`。边缘智能体通过`CLASSIFICATION_API_KEY`环境变量传递认证令牌，由`OpenAICompatibleModelClient`自动注入请求头。

Sources: [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L28-L35) [edge-agent/app/classification_model_client.py](edge-agent/app/classification_model_client.py#L52-L54)

## 错误处理与故障映射

代理层将vLLM上游的各类异常映射为标准HTTP状态码，确保边缘智能体能够区分**客户端错误**与**服务端不可用**：

| 上游异常类型 | HTTP状态码 | 错误详情 | 边缘侧处理策略 |
|-------------|-----------|---------|--------------|
| **请求超时** | 503 | `vLLM upstream unavailable` | 触发降级，返回`MODEL_SERVICE_UNAVAILABLE` |
| **连接失败** | 503 | `vLLM upstream unavailable` | 触发降级，返回`MODEL_SERVICE_UNAVAILABLE` |
| **vLLM 4xx错误** | 400 | `vLLM upstream rejected request` | 记录错误日志，丢弃请求 |
| **vLLM 5xx错误** | 503 | `vLLM upstream unavailable` | 触发降级，返回`MODEL_SERVICE_UNAVAILABLE` |
| **无效JSON响应** | 503 | `vLLM upstream unavailable` | 触发降级，返回`MODEL_SERVICE_UNAVAILABLE` |

边缘智能体通过`ModelServiceError`异常捕获服务不可用状态，并执行本地降级逻辑（如依赖SVM初筛结果或缓存证据）。

Sources: [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L72-L80) [edge-agent/app/classification_model_client.py](edge-agent/app/classification_model_client.py#L80-L112) [central-edge-model-service/tests/test_proxy.py](central-edge-model-service/tests/test_proxy.py#L122-L198)

## 边缘智能体调用契约

边缘智能体通过`OpenAICompatibleModelClient`类与共享模型服务交互，该客户端封装了OpenAI协议适配、错误处理与重试逻辑：

```python
client = OpenAICompatibleModelClient(
    base_url="http://central-edge-model-service:8090",
    model_name="qwen3.5-0.8b",
    api_key="optional-api-key",
    timeout_seconds=30.0
)

response = await client.classify(
    system_prompt="你是一个网络流量分类器...",
    user_prompt="分析以下流量特征...",
    adapter_name="",  # 当前版本不使用适配器
    max_tokens=256
)
```

客户端自动从响应JSON中提取`choices[0].message.content`字段，若响应格式异常则抛出`ModelServiceError`，确保调用方无需处理底层协议细节。

Sources: [edge-agent/app/classification_model_client.py](edge-agent/app/classification_model_client.py#L18-L133) [docker-compose.yml](docker-compose.yml#L42-L44)

## 配置参数完整清单

服务通过环境变量控制运行时行为，支持从Docker Compose或Kubernetes ConfigMap注入：

| 环境变量 | 默认值 | 说明 | 更新频次 |
|---------|-------|------|---------|
| `MODEL_PATH` | `/models/qwen3.5-0.8b` | 容器内模型权重路径 | 部署时 |
| `MODEL_NAME` | `qwen3.5-0.8b` | 模型标识符，用于API响应 | 部署时 |
| `HOST` | `0.0.0.0` | 代理服务监听地址 | 极少 |
| `PORT` | `8090` | 代理服务监听端口 | 极少 |
| `API_KEY` | `""` | 认证令牌，空则禁用认证 | 按需 |
| `VLLM_BASE_URL` | `http://127.0.0.1:8000` | vLLM引擎地址 | 极少 |
| `VLLM_GPU_MEMORY_UTILIZATION` | `0.8` | GPU显存利用率上限 | 调优时 |
| `UPSTREAM_TIMEOUT_SECONDS` | `60.0` | 上游请求超时秒数 | 调优时 |
| `ENABLE_ADAPTERS` | `false` | 适配器开关（预留） | 未来 |
| `DEFAULT_ADAPTER` | `""` | 默认适配器名称（预留） | 未来 |

Sources: [central-edge-model-service/app/config.py](central-edge-model-service/app/config.py#L8-L22) [central-edge-model-service/Dockerfile](central-edge-model-service/Dockerfile#L30-L33)

## 部署验证清单

在生产环境部署共享分类模型服务时，需逐一验证以下检查点：

- [ ] **GPU可用性**：宿主机NVIDIA驱动与CUDA工具链已安装，`nvidia-smi`可正常输出
- [ ] **模型权重就绪**：`./model/qwen3.5-0.8b`目录包含完整模型文件
- [ ] **容器资源充足**：宿主机至少预留4核CPU + 4GB内存 + 1张GPU
- [ ] **健康检查通过**：容器启动后180秒内`GET /health`返回`upstream_ready: true`
- [ ] **网络连通性**：边缘智能体容器可通过`central-edge-model-service:8090`访问服务
- [ ] **认证配置一致**：边缘侧`CLASSIFICATION_API_KEY`与服务端`API_KEY`匹配（若启用认证）

Sources: [central-edge-model-service/README.md](central-edge-model-service/README.md#L20-L30) [docker-compose.yml](docker-compose.yml#L33-L37)

## 扩展阅读

- **vLLM推理引擎配置**：了解vLLM启动参数、显存优化与批处理策略，参考[vLLM推理部署配置](21-vllm-tui-li-bu-shu-pei-zhi)
- **边缘侧调用实现**：深入了解边缘智能体如何构建分类请求、处理响应与降级逻辑，参考[结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji)
- **服务通信安全**：了解端云通信白名单、TLS配置与网络隔离策略，参考[服务通信白名单与边界约束](13-fu-wu-tong-xin-bai-ming-dan-yu-bian-jie-yue-shu)