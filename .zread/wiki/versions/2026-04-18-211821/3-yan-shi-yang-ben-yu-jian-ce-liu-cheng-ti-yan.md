本文档提供内置演示样本的详细说明与完整检测流程体验指南，帮助开发者在完成环境配置后快速验证系统核心能力。演示样本经过精心设计，涵盖典型网络威胁场景，通过五阶段检测管道展示端云协作的完整链路，从流量上传到威胁归档的每个环节均可观察和追踪。

## 演示样本库概览

系统内置演示样本库位于 `data/test_traffic/demo_show/` 目录，每个样本为标准 pcapng 格式的网络抓包文件，代表特定攻击模式或异常行为场景。样本库采用即插即用设计，无需额外准备测试数据即可验证检测管道的完整性与准确性。

| 样本文件名 | 场景类型 | 文件大小 | 检测特征 |
|-----------|---------|---------|---------|
| `永恒之蓝.pcapng` | SMB 漏洞利用 | 764 KB | 目标端口 445，高危漏洞利用特征，应触发 High 级别 Incident |
| `DC-2_ai攻击.pcapng` | AI 驱动攻击 | 12 MB | 复杂攻击行为，多阶段入侵特征 |
| `DC-2_靶机.pcapng` | 靶机环境流量 | 29 MB | 混合正常与异常流量，验证 SVM 过滤能力 |

演示样本管理遵循**最小权限原则**：系统仅读取样本内容，不修改原始文件；检测结果存储于独立任务目录，确保样本库状态的一致性与可重复性。样本文件支持 `.pcap` 和 `.pcapng` 两种标准格式，后端自动过滤非支持的文件类型，避免无效输入干扰检测管道。

Sources: [main.py](console/backend/app/main.py#L100-L123), [demo_show目录](data/test_traffic/demo_show)

## 五阶段检测工作流

检测管道采用严格的五阶段流水线架构，每个阶段职责明确、边界清晰。系统通过状态机模式管理阶段转换，确保任务执行的可靠性与可观测性。下图展示完整的数据流和控制流：

```mermaid
graph TD
    A[用户上传样本] --> B[阶段1: 流重组<br/>Flow Reconstruction]
    B --> C[阶段2: SVM 初筛<br/>Traffic Filtering]
    C --> D[阶段3: LLM 推理<br/>Classification Inference]
    D --> E[阶段4: 守卫纠偏<br/>Guardrail Correction]
    E --> F[阶段5: 事件聚合<br/>Incident Aggregation]
    F --> G[结果归档与展示]
    
    B -.->|五元组提取| H[流会话重建]
    C -.->|32维特征向量| I[正常流量丢弃]
    D -.->|结构化契约| J[威胁标签判定]
    E -.->|规则引擎| K[低置信度修正]
    F -.->|威胁叙事| L[Incident 生成]
    
    style A fill:#e1f5ff
    style G fill:#e8f5e9
    style C fill:#fff3e0
    style D fill:#f3e5f5
```

### 阶段详细说明

每个阶段的处理进度、预期耗时与状态转换如下表所示：

| 阶段序号 | 阶段名称 | 进度百分比 | 核心职责 | 输出产物 | 预期耗时 |
|---------|---------|-----------|---------|---------|---------|
| 0 | Pending | 0% | 任务初始化，资源分配 | 任务 ID，临时目录 | < 1s |
| 1 | Flow Reconstruction | 25% | 五元组提取，流会话重组 | Flow 对象列表，双重截断后的包序列 | 1-5s |
| 2 | SVM Filtering | 50% | 32 维特征提取，快速初筛 | 可疑流候选列表，带宽压降统计 | < 1s |
| 3 | LLM Inference | 75% | 语义分析，结构化分类 | ClassificationResult 对象，置信度评分 | 2-10s |
| 4 | Completed | 100% | 结果聚合，威胁叙事生成 | Incident 列表，归档摘要 | < 1s |

**关键性能特征**：SVM 初筛阶段实现 70-90% 的带宽压降，仅将可疑流推送到 LLM 推理阶段，显著降低计算成本与端云传输延迟。LLM 推理采用 OpenAI 兼容协议，支持热插拔不同规模的模型，适配从边缘设备到云端服务器的多样化部署场景。

Sources: [main.py](edge-agent/app/main.py#L57-L88), [flow_processor.py](edge-agent/app/flow_processor.py#L64-L80)

## 演示流程操作步骤

### 启动系统并访问控制台

确保所有服务健康运行后，打开浏览器访问 `http://localhost:3000`。系统支持单 Edge 模式和多 Edge 协同模式，演示流程以单 Edge 定向检测为主，广播模式作为进阶功能。完整的启动命令与环境变量配置参见 [快速启动与环境配置](2-kuai-su-qi-dong-yu-huan-jing-pei-zhi)。

```bash
# 单 Edge 模式启动
docker compose --profile single-edge up -d

# 多 Edge 协同模式启动
docker compose --profile multi-edge up -d
```

服务健康检查通过后，控制台首页展示系统概览卡片，包括边缘节点状态、检测管道架构图和最近任务摘要。点击顶部导航栏的"检测工作台"进入演示流程入口。

Sources: [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L9-L20)

### 选择演示样本并配置检测参数

在检测工作台页面，左侧面板展示"演示样本"区域，列出所有可用的内置样本。每个样本卡片显示**显示名称**、**文件名**和**元数据标签**，用户点击选择目标样本，卡片高亮显示选中状态。选中样本后，配置以下参数：

| 参数名称 | 可选值 | 说明 |
|---------|--------|------|
| 目标 Edge | edge1, edge2, edge3 | 选择执行检测的边缘节点 |
| 广播模式开关 | 启用/禁用 | 启用后可选择多个 Edge 并行执行检测 |
| 广播 Edge 列表 | 多选 | 仅在广播模式启用时生效，指定参与检测的 Edge 集合 |

**广播模式行为**：禁用广播模式时，系统严格执行单 Edge 定向检测，不会发生隐式 fan-out；启用广播模式并选择多个 Edge 时，系统将同一样本分发到所有选定节点，对比不同 Edge 的检测结果差异。广播模式适用于验证边缘节点的一致性或评估区域化检测策略。

Sources: [DemoSampleLibrary.tsx](console/frontend/src/components/DemoSampleLibrary.tsx#L23-L85), [test_demo_samples.py](console/backend/tests/test_demo_samples.py#L139-L195)

### 监控检测进度与状态转换

点击"启动演示检测"按钮后，系统创建检测任务并返回任务 ID。前端通过轮询机制每秒查询任务状态，实时更新进度条与阶段描述。用户界面展示以下状态信息：

- **当前阶段**：显示五阶段中的活跃阶段（如"SVM 初筛"、"LLM 推理"）
- **进度百分比**：0%-100% 的数值指示器
- **状态消息**：人类可读的处理描述（如"正在提取五元组、重组流"）
- **任务 ID**：用于调试与日志追踪的唯一标识符

轮询逻辑封装在前端 API 客户端中，通过 `/api/status/{task_id}` 端点获取最新状态。若任务在预期时间内（默认 600 秒）未达到终态，系统标记为"超时失败"并返回错误信息。长时间未响应的任务通常由 LLM 服务未就绪或模型加载延迟导致，参见故障排查章节获取解决方案。

Sources: [main.py](console/backend/app/main.py#L220-L370), [view-models.ts](console/frontend/src/lib/view-models.ts#L37-L60)

### 查看检测结果与威胁归档

检测完成后，结果自动推送至"威胁归档"区域，展示**事件结论优先**的设计理念。首屏展示聚合后的 Incident 对象，而非逐条 Threat 记录，避免低层级噪声干扰决策判断。每个 Incident 包含以下核心字段：

| 字段名称 | 数据类型 | 说明 |
|---------|---------|------|
| `incident_id` | String | 事件唯一标识符 |
| `headline` | String | 人类可读的威胁摘要（如"SMB Exploit Detected"） |
| `risk_level` | Enum | 风险等级：`low`, `medium`, `high`, `critical` |
| `affected_flow_count` | Integer | 关联的异常流数量 |
| `key_evidence` | List[String] | 关键证据字符串列表 |
| `reasoning` | String | LLM 生成的判断理由 |

**可信度保证机制**：Guardrail 纠偏阶段自动修正低置信度的 Normal 标签。若 LLM 返回 Normal 但置信度低于阈值（默认 0.7），系统强制提升为 Suspicious，避免漏报风险。用户可在结果归档页面验证此机制的有效性：永恒之蓝样本的首屏结论**不应**为 Normal，应出现 SMB 漏洞利用相关的高风险 Incident。

Sources: [ResultArchive.tsx](console/frontend/src/components/ResultArchive.tsx#L30-L100), [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L42-L57)

## 预期结果验证

### 永恒之蓝样本检测预期

永恒之蓝样本针对 Windows SMB 协议的已知漏洞（CVE-2017-0143），攻击流量特征明显，适合验证端到端检测能力。预期的检测结果包括：

- **首屏主结论**：风险等级为 `high` 或 `critical`，Headline 包含"SMB exploit"或"Suspicious activity toward :445"等关键词
- **关键证据**：目标端口 445 的异常连接、恶意载荷特征、漏洞利用时序
- **置信度评分**：Guardrail 纠偏后的置信度应 > 0.85，显示高确信度
- **带宽压降**：SVM 初筛应过滤 70%+ 的正常流量，减少 LLM 推理负担

若检测结果为空或首屏结论为 Normal，表明 Guardrail 规则未生效或 LLM 服务配置错误，需检查环境变量 `CLASSIFICATION_MODEL_BASE_URL` 与 `CLASSIFICATION_API_KEY`。

Sources: [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L42-L57)

### 验证命令与调试工具

系统提供 REST API 接口，支持命令行验证与自动化测试。以下命令展示单 Edge 定向检测与结果查询：

```bash
# 启动永恒之蓝样本的检测任务
curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge2","broadcast_enabled":false,"broadcast_edge_ids":[]}'
  
# 查询指定 Edge 的最新报告
curl -s http://localhost:8003/api/v1/edges/edge2/reports/latest
```

API 响应应包含 `incidents` 数组，且每个 Incident 的 `headline` 字段不为空。若返回 `incidents: []`，表明 Incident 聚合阶段未生成有效结论，需检查 `edge-agent` 日志中的 LLM 推理输出。

Sources: [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L60-L90)

## 故障排查指南

演示流程中可能遇到的常见问题及解决方案如下表所示：

| 症状 | 可能原因 | 诊断方法 | 解决方案 |
|-----|---------|---------|---------|
| LLM 推理超时 | vLLM 模型服务未就绪 | 查看 `central-edge-model-service` 日志 | 等待模型加载完成（约 30-60 秒），或增加 `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` |
| 检测结果为空 | edge-agent 无法连接 LLM 服务 | 检查 `CLASSIFICATION_MODEL_BASE_URL` 环境变量 | 确认 vLLM 服务健康：`curl http://localhost:8090/v1/models` |
| 首屏结论为 Normal | Guardrail 纠偏未启用或置信度阈值过高 | 检查 `edge-agent` 日志中的 Guardrail 输出 | 降低 `GUARDRAIL_NORMAL_CONFIDENCE_THRESHOLD` 或更新 edge-agent 代码 |
| 广播模式不生效 | `broadcast_edge_ids` 参数为空 | 检查前端传递的请求体 | 确保启用广播开关时同时选择目标 Edge 列表 |
| 任务状态轮询超时 | 边缘节点响应缓慢或网络拥塞 | 检查 Docker 网络配置与资源占用 | 增加 `EDGE_AGENT_POLL_MAX_ATTEMPTS` 或优化容器资源限制 |
| 样本文件未找到 | `DEMO_SAMPLES_DIR` 路径配置错误 | 检查环境变量与实际文件路径 | 确认 `data/test_traffic/demo_show/` 目录存在且包含 `.pcapng` 文件 |

**日志查看命令**：通过 Docker Compose 查看服务日志，定位问题根源：

```bash
# 查看 edge-agent 日志
docker compose logs -f edge-agent

# 查看 central-edge-model-service 日志
docker compose logs -f central-edge-model-service

# 查看所有服务状态
docker compose ps
```

Sources: [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L92-L99)

## 后续学习路径

完成演示样本检测体验后，建议按以下顺序深入学习系统架构与核心技术：

- **多 Edge 协同模式**：探索广播检测与跨节点关联分析，参见 [多 Edge 协同模式部署](4-duo-edge-xie-tong-mo-shi-bu-shu)
- **五阶段工作流原理**：理解流重组、SVM 过滤、LLM 推理的协作机制，参见 [五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu)
- **特征工程与模型优化**：掌握 32 维特征向量设计与 SVM 训练方法，参见 [32 维特征向量工程](15-32-wei-te-zheng-xiang-liang-gong-cheng)
- **检测工作台 API**：集成自动化测试与批量检测，参见 [检测工作台 API](22-jian-ce-gong-zuo-tai-api)

演示样本库提供了验证系统功能的快速路径，实际生产环境需导入真实网络流量并调优检测参数。系统架构设计支持从演示到生产的平滑迁移，核心检测管道保持一致，仅需调整数据源与部署拓扑。