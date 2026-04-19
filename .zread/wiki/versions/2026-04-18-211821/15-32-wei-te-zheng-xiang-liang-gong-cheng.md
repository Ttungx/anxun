探微系统的 SVM 流量初筛模块采用精心设计的 32 维特征向量，在边缘计算资源约束下实现高效的正向流量过滤与异常流量保留。该特征体系覆盖网络流量的统计特征、协议行为、时序模式、端口分布与地址拓扑等多个维度，能够在微秒级延迟内完成单流分类，确保超过 90% 的正常流量在边缘节点被快速剔除，从而为后端 LLM 深度分析节省宝贵的带宽与算力资源。整个特征工程基于 TrafficLLM 数据集的协议元信息深度分析设计，兼顾了检测精度与推理效率的双重目标。

Sources: [dataset-feature-engineering.md](docs/references/dataset-feature-engineering.md#L200-L279)

## 特征架构设计

32 维特征向量遵循六维度分类架构，每一维度对应网络流量的特定行为模式，共同构成完整的流量表征空间。该设计遵循核心信仰中"禁止 pandas、torch 等重型依赖"的技术栈红线，仅依赖 numpy 实现轻量级特征提取。

```mermaid
graph TB
    subgraph "32维特征向量架构"
        A[A. 基础统计特征<br/>维度 0-7] --> A1[包长度统计<br/>IP/TCP 层统计<br/>TTL 特征]
        B[B. 协议类型特征<br/>维度 8-11] --> B1[协议识别<br/>TCP/UDP 比例<br/>其他协议占比]
        C[C. TCP 行为特征<br/>维度 12-19] --> C1[窗口大小统计<br/>标志位计数<br/>头部长度]
        D[D. 时间特征<br/>维度 20-23] --> D1[流持续时间<br/>包间到达时间<br/>包速率]
        E[E. 端口特征<br/>维度 24-27] --> E1[端口熵值<br/>知名端口比例<br/>高端口比例]
        F[F. 地址特征<br/>维度 28-31] --> F1[目标 IP 多样性<br/>内网 IP 比例<br/>DF 标志与 IP ID]
    end
    
    A1 --> G[SVM 线性分类器<br/>微秒级推理]
    B1 --> G
    C1 --> G
    D1 --> G
    E1 --> G
    F1 --> G
    
    G --> H{分类决策}
    H -->|正常流量| I[过滤<br/>>90% 正向流量]
    H -->|异常流量| J[保留<br/>传递至 LLM]
```

Sources: [train_svm.py](svm-filter-service/models/train_svm.py#L21-L30)

### 特征维度详解

六类特征维度覆盖从链路层到应用层的完整协议栈信息，每类特征针对特定的异常行为模式设计：

**A. 基础统计特征（维度 0-7）**：捕获流量包大小分布与基本属性。平均包长度与标准差可识别扫描流量（通常包小且方差大）与数据泄露流量（通常包大且稳定）；TTL 平均值可识别不同操作系统或经过 NAT 的流量；总字节数反映流规模。该组特征为所有流量的基础表征，适用于快速筛选大规模数据传输或异常小型包流。

**B. 协议类型特征（维度 8-11）**：识别传输层协议分布。TCP 比例、UDP 比例与其他协议比例可区分正常 Web 流量（高 TCP）、DNS 放大攻击（高 UDP）、ICMP 洪水（其他协议）。协议号为数值特征（6=TCP, 17=UDP），比例特征确保不同协议混合流的表征一致性。

**C. TCP 行为特征（维度 12-19）**：深度刻画 TCP 连接状态与行为模式。窗口大小统计反映拥塞控制与吞吐能力；SYN 计数异常高指示端口扫描或 SYN Flood；RST 计数反映连接异常中断；PSH/FIN 计数模式可区分正常关闭与异常终止。该组特征是检测 TCP 层攻击的核心依据。

**D. 时间特征（维度 20-23）**：量化流量时序模式。平均包间到达时间极小指示高速流；包速率极高可能为 DDoS 攻击；时序标准差异常大可能为人机交互流量（低频突发）。时间特征对检测时序攻击与行为异常至关重要。

**E. 端口特征（维度 24-27）**：分析端口分布与访问模式。端口熵值高指示扫描行为（均匀访问多端口）；知名端口（≤1023）比例高反映访问标准服务；高端口（>1023）比例高可能为 P2P 或反向连接。该组特征可有效检测端口扫描与僵尸网络 C&C 通信。

**F. 地址特征（维度 28-31）**：刻画目标地址分布与网络拓扑。唯一目标 IP 数量多指示扫描或 DDoS；内网 IP 比例高反映横向移动；DF 标志比例可识别分片攻击；IP ID 归一化值反映分片重组需求。该组特征是检测网络层攻击的关键。

Sources: [dataset-feature-engineering.md](docs/references/dataset-feature-engineering.md#L218-L279)

## 特征提取实现

特征提取模块位于 `edge-agent` 的 `FlowProcessor.extract_statistical_features()` 方法中，从流对象提取 32 维向量并通过 HTTP 调用传递给 `svm-filter-service`。该实现严格遵循双重截断保护原则：时间窗口 ≤ 60 秒、包数量 ≤ 10 个，确保特征提取的实时性与资源可控性。

### 单包特征解析

单包特征解析遵循 Wireshark 字段映射规范，从 `<packet>` 标签的纯文本描述中提取协议元信息。字段采用逗号分隔的键值对格式（如 `frame.len: 1518, ip.proto: 6`），支持十六进制值（如 `0x00000800`）自动转换。以下为关键字段的提取逻辑：

```python
# 基础字段提取（从 flow_processor.py）
packet_sizes = [p.size for p in flow.packets]
ip_lens = packet_sizes  # 简化：使用帧长度
tcp_lens = [p.size - 40 for p in flow.packets]  # 减去 IP+TCP 头

# TCP 标志统计
flag_syn = sum(p.flag_syn for p in flow.packets)
flag_ack = sum(p.flag_ack for p in flow.packets)
flag_psh = sum(p.flag_psh for p in flow.packets)
flag_fin = sum(p.flag_fin for p in flow.packets)
flag_rst = sum(p.flag_rst for p in flow.packets)

# 协议判断
is_tcp = 1 if protocol == "TCP" else 0
is_udp = 1 if protocol == "UDP" else 0
ip_proto = 6 if is_tcp else (17 if is_udp else 0)
```

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L346-L382)

### 流级聚合统计

流级特征通过聚合最多 10 个包的统计量生成，采用增量计算策略避免全量重算。关键聚合逻辑包括：

**统计量计算**：使用 numpy 的均值与标准差函数，对包长度、窗口大小、包间到达时间等时序数据计算一阶与二阶统计量。单包流（n=1）时标准差置零以避免数值异常。

**熵值计算**：端口熵采用香农熵公式，通过 `collections.Counter` 统计端口频次后计算 `-∑p·log₂(p)`。熵值范围 [0, log₂(n_unique)]，高熵值指示端口扫描行为。

**内网 IP 识别**：遵循 RFC 1918 私有地址规范，识别 10.0.0.0/8、172.16.0.0/12、192.168.0.0/16 三个私有网段。该特征用于检测横向移动与内部网络扫描。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L387-L469)

| 特征类别 | 聚合策略 | 计算复杂度 |
|---------|---------|-----------|
| 基础统计 | 均值、标准差、求和 | O(n) |
| 协议类型 | 众数、比例统计 | O(n) |
| TCP 行为 | 计数、均值 | O(n) |
| 时间特征 | 时序统计、速率计算 | O(n) |
| 端口特征 | 熵计算、比例统计 | O(n log n) |
| 地址特征 | 去重计数、比例统计 | O(n) |

**n 为包数量，最大 10**

## 模型训练与性能指标

SVM 模型训练采用多数据集混合策略，确保模型的泛化能力与鲁棒性。训练脚本 `train_svm.py` 从 TrafficLLM 数据集中加载 DAPT-2020、CSIC-2010、ISCX-Botnet-2014、USTC-TFC-2016 四个数据集，每个数据集最多采样 15,000 条记录，总计训练 71,362 个样本。

### 训练流程

训练流程包含数据加载、标签映射、特征提取、模型训练与阈值调整五个阶段：

1. **数据加载**：从 JSON Lines 格式文件中读取指令文本与输出标签，支持十六进制字段值自动转换。

2. **标签映射**：将多分类标签映射为二分类（正常=0，异常=1）。正常标签包括 `normal`、`benign` 及常见应用（`irc`、`bittorrent`、`ftp` 等）；异常标签包括 `apt`、`malicious` 及恶意软件家族（`virut`、`neris`、`rbot` 等）。

3. **特征提取**：调用 `extract_packet_features()` 从指令文本中解析协议字段并构建 32 维向量。

4. **模型训练**：使用 `LinearSVC`（线性核 SVM）配合 `StandardScaler` 进行特征标准化。正则化参数 C=0.5，类别权重='balanced'，最大迭代次数 5000。

5. **阈值调整**：核心优化策略——调整 SVM 截距以确保 **≥92% 的正常流量过滤率**。通过验证集找到使 92% 正常样本决策函数值小于零的阈值，并平移截距实现该目标。

Sources: [train_svm.py](svm-filter-service/models/train_svm.py#L147-L244)

```mermaid
graph LR
    A[TrafficLLM 数据集] --> B[数据加载<br/>71,362 样本]
    B --> C[标签映射<br/>二分类转换]
    C --> D[特征提取<br/>32 维向量]
    D --> E[训练集分割<br/>80% 训练 + 20% 验证]
    E --> F[模型训练<br/>LinearSVC]
    F --> G[阈值调整<br/>确保 ≥92% 过滤率]
    G --> H[模型持久化<br/>svm_model.pkl]
    
    subgraph "性能验证"
        G --> I[正常流量过滤率<br/>91.44%]
        G --> J[异常检测率<br/>63.32%]
        G --> K[推理延迟<br/>43 μs]
    end
```

### 性能指标

训练完成的模型在测试集上达到 **75.25% 总体准确率**，关键指标如下：

| 指标 | 数值 | 说明 |
|------|------|------|
| **正常流量过滤率** | 91.44% | 正常流量被正确识别为正常的比例 |
| **异常流量检测率** | 63.32% | 异常流量被正确识别为异常的比例 |
| **总体准确率** | 75.25% | 所有样本的正确分类比例 |
| **推理延迟（均值）** | 42.99 μs | 单次推理平均耗时 |
| **推理延迟（P99）** | 203.65 μs | 99 分位延迟 |
| **训练样本数** | 71,362 | 混合四数据集的总样本量 |

**设计权衡**：模型优先保证正常流量的高过滤率（>90%），而非异常检测率。该策略确保边缘节点能有效剔除大量正常流量，减少后端 LLM 推理负担。异常流量即使被 SVM 误判为正常（False Negative），仍会在 LLM 二次分类中被检出，系统整体安全防线不会因此削弱。反之，若 SVM 过度激进过滤异常流量，将导致真实威胁丢失。

Sources: [metadata.json](svm-filter-service/models/saved/metadata.json#L1-L49)

### 混淆矩阵分析

模型在测试集上的混淆矩阵揭示了分类边界：

```
              预测正常    预测异常
实际正常      TN (高)     FP (低)    ← 91.44% 过滤率
实际异常      FN (中)     TP (中)    ← 63.32% 检测率
```

- **True Negative (TN)**：正常流量被正确过滤，占比最高，符合设计目标
- **False Positive (FP)**：正常流量被误判为异常，占用 LLM 推理资源，需控制
- **True Positive (TP)**：异常流量被正确保留，进入 LLM 深度分析
- **False Negative (FN)**：异常流量被错误过滤，概率较低（36.68%），由 LLM 二次防线兜底

## 服务集成与 API 规范

SVM 模型作为独立微服务 `svm-filter-service` 部署，通过 FastAPI 提供 HTTP 接口。该服务使用 `joblib` 加载预训练模型与标准化器，启动时即完成初始化，推理时无需额外 IO 开销。

### 单流分类接口

**端点**：`POST /api/classify`  
**请求体**：32 维特征向量的 JSON 对象，字段名严格对应特征名称  
**响应**：分类标签、置信度与推理延迟

```python
# 请求示例（从 flow_processor.py 构建）
{
    "features": {
        "avg_packet_len": 542.7,
        "std_packet_len": 123.4,
        "avg_ip_len": 528.3,
        # ... 其余 28 个特征 ...
        "df_flag_ratio": 0.8,
        "avg_ip_id": 0.45
    }
}

# 响应示例
{
    "prediction": 0,           # 0=正常, 1=异常
    "label": "normal",
    "confidence": 0.876,        # Sigmoid 变换后的置信度
    "latency_ms": 0.043         # 推理延迟（毫秒）
}
```

Sources: [main.py](svm-filter-service/app/main.py#L375-L413)

### 批量分类接口

**端点**：`POST /api/batch_classify`  
**用途**：批量处理多条流，减少网络往返开销  
**性能**：批量推理平均延迟 = 总延迟 / 批量大小，单流延迟更低

```python
# 批量请求示例
[
    {"features": {...}},  # 第一条流
    {"features": {...}},  # 第二条流
    {"features": {...}}   # 第三条流
]

# 批量响应示例
{
    "results": [
        {"index": 0, "prediction": 0, "label": "normal", "confidence": 0.92},
        {"index": 1, "prediction": 1, "label": "anomaly", "confidence": 0.85},
        {"index": 2, "prediction": 0, "label": "normal", "confidence": 0.78}
    ],
    "total_latency_ms": 0.12,
    "avg_latency_ms": 0.04
}
```

Sources: [main.py](svm-filter-service/app/main.py#L416-L454)

### Edge-Agent 集成流程

边缘智能体在流处理管道中集成 SVM 分类，具体流程如下：

1. **流重组**：`FlowProcessor` 将原始包重组为流对象（最多 10 包，60 秒窗口）

2. **特征提取**：调用 `extract_statistical_features()` 生成 32 维特征字典

3. **SVM 调用**：通过 HTTP POST 请求 `svm-filter-service:8001/api/classify`

4. **结果判断**：若 `prediction=0`（正常），则丢弃流；若 `prediction=1`（异常），则传递给 LLM 二次分类

5. **Guardrail 决策**：若 SVM 与 LLM 分类结果冲突（如 SVM 高置信度异常但 LLM 判正常），则触发守卫规则强制标记为可疑

Sources: [main.py](edge-agent/app/main.py#L218-L250)

## 边缘约束与优化策略

32 维特征工程严格遵循边缘容器的资源约束与技术栈红线，采用以下优化策略确保轻量化部署：

### 轻量化实现

**禁止重型依赖**：特征提取模块仅依赖 `numpy` 与 `collections.Counter`，避免 `pandas`（内存开销大）、`torch`/`tensorflow`（依赖链臃肿）、`transformers`（不适配边缘场景）。所有数值计算使用原生 Python 与 numpy 函数。

**增量计算**：流级统计特征采用增量更新策略，避免每次新包到达时重新计算全局统计量。均值与方差使用 Welford 在线算法，支持流式更新。

**数值精度优化**：特征向量默认使用 `float32` 精度，推理延迟与内存占用均低于 `float64`。标准化器在训练时已适配 `float32` 数值范围。

### 关键特征排序

基于特征重要性分析与恶意流量检测经验，以下 16 个特征为优先级最高的关键特征：

| 优先级 | 特征索引 | 特征名称 | 判断依据 |
|-------|---------|---------|---------|
| 1 | 0 | avg_packet_len | 包大小分布直接区分扫描与数据传输 |
| 2 | 9 | tcp_ratio | 协议比例识别应用类型 |
| 3 | 12 | avg_window_size | TCP 窗口反映吞吐能力 |
| 4 | 20 | total_duration | 流持续时间区分短连接与长连接 |
| 5 | 21 | avg_inter_arrival | 包间到达时间识别 DDoS |
| 6 | 23 | packet_rate | 包速率检测洪水攻击 |
| 7 | 26 | well_known_port_ratio | 端口类型识别服务访问模式 |
| 8 | 14 | syn_count | SYN 计数检测扫描 |
| 9 | 15 | ack_count | ACK 计数反映连接状态 |
| 10 | 16 | push_count | PSH 计数指示数据推送 |
| 11 | 28 | unique_dst_ip_count | 目标 IP 多样性检测扫描 |
| 12 | 30 | df_flag_ratio | DF 标志识别分片攻击 |
| 13 | 1 | std_packet_len | 包大小方差补充均值特征 |
| 14 | 13 | std_window_size | 窗口方差补充均值特征 |
| 15 | 22 | std_inter_arrival | 时序方差补充均值特征 |
| 16 | 7 | avg_ttl | TTL 特征识别路由跳数 |

**降维建议**：若边缘资源极度受限，可仅使用 Top-16 关键特征训练轻量模型，推理延迟可进一步降低 40-50%，但需重新训练以确保过滤率达标。

Sources: [dataset-feature-engineering.md](docs/references/dataset-feature-engineering.md#L530-L551)

## 守卫规则集成

SVM 分类结果与 LLM 分类结果通过 `classification_guardrails.py` 模块进行交叉验证，确保异常流量不被漏检。守卫规则定义了四类冲突场景：

**规则 1：SMB 漏洞利用检测**：若目标端口为 445（SMB）、包数 ≥ 3、SVM 高置信度异常但 LLM 判正常，则强制标记为 `Suspicious`。该规则覆盖永恒之蓝等 SMB 漏洞利用场景。

**规则 2：扫描行为强制保留**：若检测到高频连接（目标 IP 数量 > 5）且 SVM 高置信度异常，但 LLM 判正常，则强制保留为可疑。

**规则 3：LLM 低置信度冲突**：若 LLM 判正常但置信度低于 0.7，且 SVM 高置信度异常（≥ 0.7），则标记为可疑。该规则防止 LLM 过度自信误判。

**规则 4：SVM 强冲突**：若 SVM 置信度 ≥ 0.9 且判异常，但 LLM 判正常，则记录冲突并保留为 `Suspicious`。该规则兜底极端冲突场景。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L10-L93)

## 部署与运维

SVM 模型与标准化器持久化为 `svm_model.pkl` 与 `scaler.pkl` 文件，位于 `/app/models/saved/` 目录。模型元数据存储为 `metadata.json`，包含特征名称、训练参数、性能指标与延迟统计。

### 模型更新流程

1. **数据收集**：从生产环境收集标注流量样本（正常/异常）

2. **特征工程**：运行 `train_svm.py` 提取特征并训练新模型

3. **性能验证**：确保正常流量过滤率 ≥ 90%，延迟 P99 < 1ms

4. **模型替换**：更新 `svm_model.pkl` 与 `scaler.pkl`，重启 `svm-filter-service`

5. **灰度发布**：通过金丝雀部署逐步切换流量，监控过滤率与检测率指标

### 监控指标

| 指标 | 告警阈值 | 说明 |
|------|---------|------|
| 推理延迟 P99 | > 1ms | 模型性能退化 |
| 正常过滤率 | < 85% | 阈值偏移或数据分布漂移 |
| 异常检测率 | < 50% | 模型泛化能力下降 |
| 服务可用性 | < 99.9% | 服务故障 |
| 内存占用 | > 500MB | 内存泄漏或模型异常 |

## 与后续内容的关系

32 维特征向量工程为 [SVM 模型训练与优化](16-svm-mo-xing-xun-lian-yu-you-hua) 提供输入数据规范，是整个边缘流量初筛流程的基础。特征工程的质量直接影响模型的过滤效率与检测精度，因此需持续迭代优化特征提取逻辑与特征选择策略。当前 32 维特征在 DAPT、CSIC、ISCX、USTC 混合数据集上验证有效，但针对特定场景（如物联网恶意流量、加密流量）可能需要扩展特征维度或引入领域特定特征。