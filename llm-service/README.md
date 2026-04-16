# LLM Service - Qwen3.5-0.8B 推理引擎

## 服务概述

本容器使用 llama.cpp server 模式运行 Qwen3.5-0.8B INT4 量化模型，为 EdgeAgent 提供 LLM 推理能力。

## 技术规格

| 属性 | 值 |
|------|-----|
| 基础镜像 | ubuntu:22.04 |
| llama.cpp 版本 | b8795（pinned release） |
| 模型 | Qwen3.5-0.8B-Q4_K_M.gguf |
| 模型大小 | ~508MB |
| 量化方式 | INT4 (Q4_K_M) |
| 上下文长度 | 2048 tokens |
| 服务端口 | 8080 |
| 运行用户 | llm（非 root） |

## 构建配置

### 可复现构建

镜像构建从干净的代码仓库即可完成，无需人工放置二进制文件。构建流程：

1. `llama-server.tar.gz` 已提交到仓库（通过 `fetch-llama-server.sh` 脚本获取）
2. Dockerfile 使用 `COPY llama-server.tar.gz` 将 tarball 复制到镜像中
3. 构建时通过 `LLAMA_SERVER_SHA256` ARG 校验 tarball 完整性
4. tarball 内含 `llama-server` 二进制及所需共享库，Dockerfile 会一并安装到运行时镜像

**Pin 记录：** `llama-server.lock`

| 字段 | 值 |
|------|-----|
| URL | `https://github.com/ggml-org/llama.cpp/releases/download/b8795/llama-b8795-bin-ubuntu-x64.tar.gz` |
| SHA-256 | `3da9511695825e46d56818d9a9e8694588db8345b2b3cdd122568e52d8ed0c51` |

### 更新 pinned 版本

```bash
# 1. 编辑 llama-server.lock，更新 url= 和 sha256=
# 2. 重新下载并验证
llm-service/fetch-llama-server.sh
# 3. 提交 llama-server.tar.gz 和 llama-server.lock
git add llm-service/llama-server.tar.gz llm-service/llama-server.lock
```

### 构建参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `UBUNTU_VERSION` | 22.04 | Ubuntu 基础镜像版本 |
| `LLAMA_SERVER_SHA256` | 见 `llama-server.lock` | tarball SHA-256 校验值 |

### 构建命令

```bash
# 从干净代码仓库直接构建（llama-server.tar.gz 已提交）
docker build -f llm-service/Dockerfile ./llm-service
```

### 覆盖 SHA-256 校验值

如需使用不同来源的 tarball，可通过 build arg 覆盖校验值：

```bash
docker build -f llm-service/Dockerfile ./llm-service \
  --build-arg LLAMA_SERVER_SHA256=<your-sha256>
```

### Dockerfile 特性

- **Pinned artifact with checksum verification**：构建时校验 SHA-256，确保 tarball 与 pinned 版本一致
- **非 root 用户**：使用 `llm` 用户（UID 1000）运行，提升安全性
- **健康检查内置**：Dockerfile 中定义 HEALTHCHECK，使用 healthcheck.sh 脚本
- **最小化运行时**：仅保留 curl、ca-certificates 和 CPU backend 所需的 `libgomp1`
- **无源码编译**：不再包含 git clone / cmake 编译步骤

## 启动参数说明

```bash
llama-server \
  --model /models/Qwen3.5-0.8B-Q4_K_M.gguf \
  --host 0.0.0.0 \
  --port 8080 \
  --ctx-size 2048 \        # 上下文窗口大小
  --n-gpu-layers 0 \       # CPU 推理（边缘设备无 GPU）
  --threads 2 \            # 推理线程数
  --batch-size 512 \       # 批处理大小（影响吞吐）
  --parallel 1 \           # 单槽运行，降低内存峰值
  --keep 0 \               # KV cache 保留 token 数
  --cache-ram 0            # 关闭 prompt cache，避免低内存环境 OOM
```

## API 调用示例

### 文本补全

```bash
curl http://localhost:8080/completion \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Given the following traffic data, classify the threat:",
    "n_predict": 64,
    "temperature": 0.1,
    "stop": ["</s>", "\n"]
  }'
```

### 健康检查

```bash
curl http://localhost:8080/health
```

### 获取模型信息

```bash
curl http://localhost:8080/props
```

## 资源约束

| 资源 | 限制 | 预留 |
|------|------|------|
| 内存 | 1536M | 768M |
| CPU | 2 核 | 1 核 |
| 推理速度 | ~15-30 tokens/s (CPU) | - |

内存限制考虑了模型加载（~500-600MB）和推理运行时的额外开销。

## 健康检查

容器使用 `healthcheck.sh` 脚本进行健康检查：

1. 优先检查 `/health` 端点
2. 备用检查 `/props` 端点（验证模型已加载）
3. 检查间隔：30s，超时：10s
4. 启动等待：60s（模型加载时间）
5. 重试次数：3 次

## 安全特性

- 非 root 用户运行（UID 1000）
- 模型文件只读挂载（`:ro`）
- 最小化运行时依赖（仅 curl、ca-certificates 与 `libgomp1`）
- 无 Python 运行时，纯 C/C++ 实现

## 注意事项

1. 首次启动需加载模型，约需 5-10 秒
2. 内存限制根据实际运行情况可调整
3. 模型文件通过 docker-compose.yml 挂载，路径：`./qwen3.5-0.8b:/models:ro`

## 版本历史

- 旧版 Dockerfile 使用 multi-stage build 从源码编译 llama.cpp
- 由于网络环境不稳定，git clone 和 cmake build 经常失败
- 中间版改为人工放置 vendor/llama-server 二进制的方案（需提前准备，仅用于离线覆盖）
- 当前版使用 pinned artifact + SHA-256 校验，tarball 提交到仓库，从干净代码仓库即可构建
