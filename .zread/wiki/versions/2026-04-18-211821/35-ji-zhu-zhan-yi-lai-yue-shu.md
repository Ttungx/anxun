本文档定义探微系统在 Console-Edge-Central 三层架构下的技术栈选型边界、版本约束矩阵与依赖治理红线。这些约束源自边缘部署的资源限制、端云带宽压降目标以及系统稳定性需求，所有开发与运维决策必须在此框架内进行。

## 架构分层与运行时约束

探微系统采用容器化微服务架构，每个服务都有明确的运行时环境和资源配额。系统的技术栈选型遵循"边缘轻量化、中心集约化"原则，确保在有限资源下实现高性能威胁检测与分析能力。

```mermaid
graph TB
    subgraph "前端层"
        Console[Console Frontend<br/>React 18 + TypeScript 5]
    end
    
    subgraph "边缘执行层 - Python 3.10-slim"
        EdgeAgent[Edge Agent<br/>500MB 内存限制]
        SVMFilter[SVM Filter Service<br/>300MB 内存限制]
    end
    
    subgraph "中心推理层 - Python 3.12"
        CentralModel[Central Edge Model Service<br/>vLLM 0.19 + GPU]
    end
    
    subgraph "中心编排层 - Python 3.10-slim"
        CentralAgent[Central Agent<br/>512MB 内存限制]
        ConsoleBackend[Console Backend<br/>512MB 内存限制]
    end
    
    Console --> ConsoleBackend
    ConsoleBackend --> EdgeAgent
    ConsoleBackend --> CentralAgent
    EdgeAgent --> SVMFilter
    EdgeAgent --> CentralModel
    EdgeAgent -.->|Event Package| CentralAgent
    CentralAgent -.->|Retrieval Request| EdgeAgent
```

边缘服务（edge-agent、svm-filter-service、console）统一采用 **Python 3.10-slim** 基础镜像，保证最小化内存占用和最快的冷启动速度。中心推理服务（central-edge-model-service）因 vLLM 依赖升级至 **Python 3.12-slim-bookworm**，这是唯一突破 Python 3.10 统一约束的服务实例。

Sources: [Dockerfile](edge-agent/Dockerfile#L1-L53), [Dockerfile](svm-filter-service/Dockerfile#L1-L53), [Dockerfile](central-edge-model-service/Dockerfile#L1-L38), [Dockerfile](console/Dockerfile#L1-L74)

## Python 依赖版本矩阵

系统采用严格版本锁定策略，所有服务通过 `requirements.txt` 显式声明依赖版本，避免隐式升级导致的兼容性问题。以下是经过生产验证的依赖版本矩阵：

| 服务 | FastAPI | Uvicorn | Pydantic | httpx | 特殊依赖 |
|------|---------|---------|----------|-------|----------|
| edge-agent | 0.109.0 | 0.27.0 | 2.5.3 | 0.26.0 | scapy 2.5.0, numpy 1.26.3, loguru 0.7.2 |
| svm-filter-service | 0.109.0 | 0.27.0 | 2.5.3 | 0.26.0 | scikit-learn 1.4.0, numpy 1.26.3, joblib 1.3.2 |
| central-agent | 0.109.0 | 0.27.0 | 2.5.3 | 0.26.0 | - |
| console/backend | 0.109.0 | 0.27.0 | - | 0.26.0 | aiofiles 23.2.1 |
| central-edge-model-service | 0.136.0 | 0.44.0 | 2.13.2 | 0.28.1 | vllm 0.19.0, pydantic-settings 2.13.1 |

central-edge-model-service 的依赖版本相对较新，这是因为 vLLM 0.19.0 对 Python 3.12 和 Pydantic v2 有特定要求。其余服务保持统一版本栈，便于批量安全补丁管理和依赖冲突规避。

**版本升级策略**：所有生产服务依赖版本变更必须通过以下验证：
1. 镜像大小不超过设定阈值（边缘服务 ≤ 500MB）
2. 内存占用不超过 Docker Compose 声明的资源限制
3. 端到端检测延迟不超过 5 秒红线
4. 所有集成测试用例通过率 100%

Sources: [requirements.txt](edge-agent/requirements.txt#L1-L25), [requirements.txt](svm-filter-service/requirements.txt#L1-L19), [requirements.txt](central-agent/requirements.txt#L1-L5), [requirements.txt](central-edge-model-service/requirements.txt#L1-L7), [requirements.txt](console/backend/requirements.txt#L1-L6)

## 前端技术栈约束

控制台前端采用现代化 React 技术栈，通过 Vite 实现快速开发迭代和优化的生产构建。技术选型强调类型安全和开发体验，同时保持构建产物的轻量化：

| 技术 | 版本 | 用途 | 约束说明 |
|------|------|------|----------|
| React | 18.3.1 | UI 组件框架 | 严格使用函数组件和 Hooks，禁止类组件 |
| TypeScript | 5.6.2 | 类型系统 | 启用 strict 模式，所有代码必须通过类型检查 |
| Vite | 6.0.1 | 构建工具 | 开发服务器代理到后端 3000 端口 |
| Vitest | 2.1.8 | 单元测试 | 使用 jsdom 环境，CSS 模块支持 |
| React Testing Library | 16.2.0 | 组件测试 | 遵循用户交互优先的测试原则 |

前端构建采用**多阶段 Dockerfile**策略：第一阶段在 `node:20-alpine` 环境中编译 React 应用，生成静态资源到 `./dist` 目录；第二阶段将构建产物复制到 Python 后端容器，由 FastAPI 提供静态文件服务。这种设计使得控制台可以通过单一容器同时提供 API 和前端页面，简化运维复杂度。

TypeScript 编译目标锁定为 **ES2020**，确保现代浏览器兼容性的同时支持最新语言特性。Vite 配置了开发环境代理，将 `/api` 路径请求转发到后端服务，实现前后端联调时的无缝体验。

Sources: [package.json](console/frontend/package.json#L1-L28), [tsconfig.json](console/frontend/tsconfig.json#L1-L22), [Dockerfile](console/Dockerfile#L1-L74), [vite.config.ts](console/frontend/vite.config.ts#L1-L21)

## 禁止依赖与替代方案

系统定义了严格的依赖黑名单，防止重型框架侵占边缘资源或引入不必要的安全风险。这些禁令是架构层面的硬约束，任何违规引入将导致代码审查拒绝：

| 禁止依赖 | 适用范围 | 替代方案 | 禁止原因 |
|----------|----------|----------|----------|
| torch / tensorflow | edge-agent | 远程调用 central-edge-model-service | 避免 500MB+ 的边缘内存占用 |
| transformers | edge-agent | 通过 HTTP API 调用共享模型服务 | 依赖链臃肿，含大量未使用权重 |
| pandas | 全仓主运行时 | 原生 dict/list + 结构化 JSON | 单个 DataFrame 实例可达 100MB+ |
| scipy | edge-agent, svm-filter-service | scikit-learn 内置函数 | 减少传递依赖，scipy 核心功能已被 sklearn 覆盖 |
| django | 全仓 | FastAPI | 重量级框架不适合微服务场景 |

**核心信仰**：edge-agent 必须能够在 **500MB 内存限制**内独立完成检测闭环，任何使内存占用超过此阈值的依赖都是架构违规。central-edge-model-service 的设计初衷就是收口重型推理栈，让所有 edge 通过轻量 HTTP 调用共享 GPU 推理能力，而非各自背负模型权重。

模型训练相关依赖（torch, transformers, accelerate, peft 等）被隔离在 `model/train/new_tun/` 目录，仅用于离线模型微调，**绝不允许进入任何运行时服务依赖**。

Sources: [requirements.txt](edge-agent/requirements.txt#L5-L6), [requirements.txt](model/train/new_tun/requirements.txt#L1-L9), [core-beliefs.md](docs/design-docs/core-beliefs.md#L38-L52)

## 资源配额与性能红线

每个服务在 Docker Compose 中声明了明确的资源限制，这些数值源自边缘部署场景的硬件约束和性能基准测试：

| 服务 | CPU 限制 | 内存限制 | 内存预留 | 关键性能指标 |
|------|----------|----------|----------|--------------|
| svm-filter-service | - | 300M | 128M | SVM 推理延迟 < 1ms |
| edge-agent | - | 500M | 256M | 端到端检测延迟 < 5s |
| console | - | 512M | - | 页面加载 < 2s |
| central-agent | - | 512M | - | 事件处理延迟 < 100ms |
| central-edge-model-service | 4 cores | 4096M | 2048M | LLM 推理延迟 < 100ms |
| edge-agent-edge2/edge3 | - | 500M | 256M | 同 edge-agent |

**带宽压降红线**：端云传输结构化情报替代原始流量，目标是**核心网上行带宽压降 > 70%**。edge-agent 向 central-agent 上报的 Event Package 仅包含：
- 边缘评估标签和置信度分数
- 五元组和流摘要信息
- 轻量级证据索引（不含原始 payload）
- Retrieval Handle 供中心按需回拉

**延迟红线**：
- SVM 推理：目标 < 1ms，红线 > 10ms 触发告警
- LLM 推理：目标 < 100ms，红线 > 500ms 触发告警
- 端到端检测：目标 < 5s，红线 > 30s 视为超时失败

Sources: [docker-compose.yml](docker-compose.yml#L1-L328), [core-beliefs.md](docs/design-docs/core-beliefs.md#L54-L73)

## 容器镜像构建规范

所有服务采用统一的镜像构建模式，确保一致性和可维护性：

### 镜像基础规范
- **基础镜像**：Python 3.10-slim（大部分服务）或 Python 3.12-slim-bookworm（central-edge-model-service）
- **构建语法**：使用 Docker BuildKit 语法 `# syntax=docker/dockerfile:1.7`
- **缓存挂载**：依赖安装使用 `--mount=type=cache,target=/root/.cache/pip` 加速构建
- **镜像源配置**：PIP 使用清华源，APT 使用阿里云源

### 健康检查规范
所有服务必须实现 `/health` 端点，并配置 Docker 健康检查：
```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:{PORT}/health"]
  interval: 30s
  timeout: 10s
  start_period: 15s
  retries: 3
```

central-edge-model-service 使用 Python 内置健康检查命令，因为容器启动需要等待 vLLM 引擎预热完成（start_period: 180s）。

### 端口分配规范
| 服务 | 容器端口 | 宿主端口 | 用途 |
|------|----------|----------|------|
| console | 8000 | 3000 | 管理员统一入口 |
| svm-filter-service | 8001 | 8001 | 开发诊断 |
| edge-agent | 8002 | 8002 | 边缘检测 API |
| central-agent | 8003 | 8003 | 中心研判 API |
| central-edge-model-service | 8090 | 8090 | 共享模型推理 |

Sources: [Dockerfile](edge-agent/Dockerfile#L1-L53), [Dockerfile](svm-filter-service/Dockerfile#L1-L53), [docker-compose.yml](docker-compose.yml#L1-L328)

## 版本兼容性管理

系统采用**显式版本锁定**策略，`requirements.txt` 中所有依赖使用 `==` 精确指定版本号，而非 `>=` 范围约束。这种策略的优势：

1. **可重现构建**：任何时候从源码构建都能得到相同运行环境
2. **安全审计**：依赖安全漏洞可以精确追踪到受影响服务
3. **增量升级**：版本变更需要显式修改并经过完整测试流程

**依赖升级流程**：
1. 在开发环境验证新版本兼容性
2. 更新 `requirements.txt` 并运行完整测试套件
3. 检查镜像大小和内存占用是否符合资源红线
4. 提交 Pull Request 并等待 CI 通过
5. 合并到主分支后触发自动镜像构建

**跨服务版本同步策略**：对于通用依赖（如 FastAPI、Pydantic、httpx），除了 central-edge-model-service 因技术原因保持独立版本栈外，其余服务应保持版本同步，减少依赖碎片化带来的安全补丁管理成本。

Sources: [requirements.txt](central-agent/requirements.txt#L1-L5), [requirements.txt](edge-agent/requirements.txt#L1-L25), [deployment.md](docs/references/deployment.md#L1-L100)

## 部署环境要求

生产部署环境必须满足以下最低要求，这些要求源自各服务资源配额的总和与系统稳定性需求：

| 维度 | 最低要求 | 推荐配置 | 说明 |
|------|----------|----------|------|
| Docker | 20.10 | 24.0+ | BuildKit 语法支持 |
| Docker Compose | 2.0 | 2.20+ | Profile 和 GPU 设备支持 |
| Linux Kernel | 4.18 | 5.10+ | eBPF 和网络命名空间优化 |
| CPU | 4 cores | 8+ cores | 模型推理需要并行计算 |
| 内存 | 8 GB | 16+ GB | vLLM 推理占用主要内存 |
| GPU | NVIDIA GPU | CUDA 11.8+ | central-edge-model-service 必需 |
| 存储 | 20 GB | 50+ GB SSD | 模型权重和日志持久化 |

**GPU 要求**：central-edge-model-service 必须配置 GPU 访问权限，Docker Compose 声明如下：
```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: 1
          capabilities: [gpu]
```

若宿主机 GPU 不可用，服务将启动失败并报错 "Failed to infer device type"。详细排障步骤参见 [GPU运行环境与启动排障说明](docs/比赛文档/GPU运行环境与启动排障说明.md)。

Sources: [deployment.md](docs/references/deployment.md#L26-L53), [docker-compose.yml](docker-compose.yml#L11-L34), [系统架构与部署说明.md](docs/比赛文档/系统架构与部署说明.md#L1-L98)

## 开发环境配置建议

本地开发环境应镜像生产依赖版本，避免"在我的机器上能跑"问题：

### Python 环境配置
```bash
# 创建虚拟环境
python3.10 -m venv .venv
source .venv/bin/activate

# 按服务安装依赖
pip install -r edge-agent/requirements.txt
pip install -r central-agent/requirements.txt
pip install -r svm-filter-service/requirements.txt
pip install -r console/backend/requirements.txt

# central-edge-model-service 需 Python 3.12
python3.12 -m venv .venv-model
source .venv-model/bin/activate
pip install -r central-edge-model-service/requirements.txt
```

### 前端开发配置
```bash
cd console/frontend
npm install --legacy-peer-deps
npm run dev  # 开发服务器：http://localhost:5173
npm run build  # 生产构建
npm run test  # 运行测试
```

### IDE 配置建议
- Python 解释器：使用项目根目录的 `.venv` 虚拟环境
- TypeScript 版本：与 package.json 锁定版本一致
- Linting：启用 Pylint (Python) 和 ESLint (TypeScript)
- 格式化：统一使用 Black (Python) 和 Prettier (TypeScript)

## 依赖冲突解决策略

当遇到依赖冲突时，遵循以下优先级原则：

1. **安全性优先**：若冲突涉及安全漏洞，优先升级到安全版本
2. **版本统一优先**：尽量统一跨服务依赖版本，减少碎片化
3. **内存限制优先**：若新版本内存占用超过红线，拒绝升级
4. **向后兼容优先**：评估 API 变更对下游调用的影响

**特殊情况处理**：
- central-edge-model-service 因 vLLM 依赖可能需要更高版本的 Pydantic 和 httpx，这是允许的例外，但需在服务文档中明确声明
- edge-agent 禁止任何形式的 PyTorch/TensorFlow 引入，即使声称"仅推理"的轻量级变体也不接受

Sources: [core-beliefs.md](docs/design-docs/core-beliefs.md#L38-L73), [architecture.md](docs/design-docs/architecture.md#L1-L200)

## 后续阅读

技术栈约束是架构设计的物理边界，理解这些约束后，建议继续阅读：

- [服务通信白名单与边界约束](13-fu-wu-tong-xin-bai-ming-dan-yu-bian-jie-yue-shu)：理解服务间允许的通信路径
- [容器编排与资源约束](31-rong-qi-bian-pai-yu-zi-yuan-yue-shu)：深入学习 Docker Compose 配置细节
- [延迟与带宽压降目标](34-yan-chi-yu-dai-kuan-ya-jiang-mu-biao)：理解性能红线的量化指标