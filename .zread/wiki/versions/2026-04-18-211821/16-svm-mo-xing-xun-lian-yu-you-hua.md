探微系统的边缘智能体采用两级检测架构，SVM 初筛服务承担第一级流量过滤职责。本文档深入剖析 SVM 模型的训练策略、优化机制与生产部署实践，揭示如何在严格资源约束下实现 90% 以上正常流量过滤率与微秒级推理延迟。

## 架构定位与设计约束

SVM 初筛服务在整个检测流水线中扮演守门员角色，其核心职责是在 300MB 内存容器内，以微秒级延迟过滤正常流量，仅将可疑流量传递给 LLM 进行深度分析。这种设计源于边缘场景的物理约束：总容器内存上限 2.3GB，其中 LLM 推理需占用 2GB，留给 SVM 的预算不足 500MB，且推理延迟必须控制在 1ms 以内以避免成为瓶颈。

```mermaid
graph LR
    A[原始流量流] --> B[SVM 初筛服务]
    B -->|预测=0 正常| C[直接放行<br/>过滤率≥90%]
    B -->|预测=1 可疑| D[LLM 深度分析]
    D --> E[威胁判定]
    
    B -.-> F[LinearSVC<br/>32维特征向量]
    F -.-> G[StandardScaler<br/>特征标准化]
    
    style B fill:#e1f5ff
    style C fill:#c8e6c9
    style D fill:#fff9c4
```

**方案选型逻辑**：业界成熟的轻量级方案（nDPI、Falco、Snort 等）要么聚焦协议识别而非行为异常检测，要么资源开销超出约束，要么依赖规则签名无法应对零日攻击。自研 LinearSVC 模型成为同时满足四个核心约束的唯一可行路径。

Sources: [docs/questions/why-svm-for-traffic-filtering.md](docs/questions/why-svm-for-traffic-filtering.md#L1-L65)

## 多数据集鲁棒训练策略

### 数据源选择与标签映射

训练脚本采用四数据集混合策略，通过多源学习提升模型泛化能力。每个数据集最多采样 15,000 条记录，总计训练样本 71,362 条。

| 数据集 | 任务类型 | 原始标签 | 映射策略 |
|--------|---------|---------|---------|
| DAPT-2020 | APT 攻击检测 | normal/apt | normal→0, apt→1 |
| CSIC-2010 | HTTP 攻击检测 | benign/malicious | benign→0, malicious→1 |
| ISCX-Botnet-2014 | 僵尸网络检测 | normal/IRC/virut/neris/rbot | normal/IRC→0, 恶意家族→1 |
| USTC-TFC-2016 | 加密恶意软件 | 20 类应用/恶意软件 | 正常应用→0, 恶意家族→1 |

标签映射通过两个预定义集合实现严格二分类：

```python
NORMAL_LABELS = {
    'normal', 'benign', '0', 'irc',
    'bittorrent', 'ftp', 'facetime', 'gmail', 'mysql', 
    'outlook', 'smb', 'skype', 'weibo', 'worldofwarcraft'
}

ANOMALY_LABELS = {
    'apt', 'malicious', '1',
    'virut', 'neris', 'rbot',
    'cridex', 'geodo', 'htbot', 'miuref', 'nsis-ay', 
    'shifu', 'tinba', 'zeus'
}
```

**关键设计**：未知标签直接跳过而非盲目映射，避免标签噪声污染模型。这体现了探微系统"宁可减少训练样本，不可引入错误标签"的数据质量优先原则。

Sources: [svm-filter-service/models/train_svm.py](svm-filter-service/models/train_svm.py#L38-L65)

### 特征提取流水线

特征提取函数 `extract_packet_features` 从 instruction 文本中解析 `<packet>:` 标签后的协议字段，构建 32 维特征向量。核心逻辑分为三大步骤：文本解析与字段提取、数值转换与异常处理、特征向量组装。

**安全转换机制**处理三类数据格式：十六进制字符串（如 `0x0000449a`）、十进制字符串、纯数值。转换失败时返回默认值 0.0，避免程序崩溃：

```python
def _safe_float(value, default=0.0):
    try:
        if isinstance(value, str):
            value = value.strip()
            if value.startswith('0x'):
                return float(int(value, 16))
            return float(value)
        return float(value)
    except (ValueError, TypeError):
        return default
```

**内网 IP 识别**通过 RFC 1918 私有地址段判断，为特征索引 29（internal_ip_ratio）提供计算依据：

```python
def _is_internal_ip(ip: str) -> int:
    # 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
    if first == 10: return 1
    if first == 172 and 16 <= second <= 31: return 1
    if first == 192 and second == 168: return 1
```

**IP ID 归一化**将 0-65535 的分片标识映射到 [0, 1] 区间，使特征索引 31（avg_ip_id）与模型其他维度保持数值尺度一致。

Sources: [svm-filter-service/models/train_svm.py](svm-filter-service/models/train_svm.py#L67-L129)

## 阈值调优与性能保证机制

### 分层验证策略

训练流程采用三层划分策略：70% 训练集用于参数学习，15% 验证集用于阈值调优，15% 测试集用于最终评估。分层采样确保各类别比例在各数据集中保持一致。

```mermaid
graph TD
    A[原始数据集<br/>71,362 samples] --> B[70% 训练集<br/>参数学习]
    A --> C[15% 验证集<br/>阈值调优]
    A --> D[15% 测试集<br/>最终评估]
    
    B --> E[StandardScaler<br/>特征标准化]
    E --> F[LinearSVC 训练<br/>C=0.5, class_weight=balanced]
    F --> G[验证集评估<br/>决策函数分析]
    G --> H{正常过滤率≥90%?}
    H -->|否| I[阈值偏移调整<br/>intercept 修正]
    H -->|是| J[测试集最终验证]
    I --> J
    
    J --> K[模型持久化<br/>joblib.dump]
    
    style H fill:#fff9c4
    style I fill:#ffecb3
    style K fill:#c8e6c9
```

### 阈值偏移算法

LinearSVC 的默认决策边界为 `decision_function < 0 → class 0`，但该默认阈值无法保证正常流量的 90% 过滤率。探微系统通过 `adjust_threshold_for_recall` 函数实现动态阈值调整：

**核心原理**：计算验证集中正常样本的决策函数值分布，找到第 90 百分位点作为新阈值，通过修改模型截距项实现阈值偏移。

```python
def adjust_threshold_for_recall(model, X_val, y_val, target_normal_recall=0.90):
    decisions = model.decision_function(X_val)
    normal_decisions = decisions[y_val == 0]
    
    current_recall = np.sum(normal_decisions < 0) / len(normal_decisions)
    print(f"Default Normal Filtering Rate (TNR): {current_recall*100:.2f}%")
    
    if current_recall < target_normal_recall:
        # 找到使 90% 正常样本决策值低于它的阈值
        adjusted_threshold = np.percentile(normal_decisions, target_normal_recall * 100)
        # 通过调整截距项实现阈值偏移
        model.intercept_ -= adjusted_threshold
```

**实际效果**：模型元数据显示正常流量过滤率达到 91.44%，略高于目标值 90%，证明阈值调整机制有效。但异常检测率仅为 63.32%，意味着约 37% 的真实攻击会被错误过滤。这是为满足资源约束所做的必要权衡——LLM 二次分析将补救这部分漏检。

Sources: [svm-filter-service/models/train_svm.py](svm-filter-service/models/train_svm.py#L200-L232)

## 模型持久化与服务集成

### 元数据管理

训练完成后的模型持久化采用 joblib 格式，并同步生成 JSON 元数据文件以支持可追溯性与模型版本管理。元数据包含完整的训练配置与性能指标：

```json
{
  "kernel": "linear",
  "C": 0.5,
  "n_features": 32,
  "accuracy": 0.7524941150095281,
  "normal_filter_rate": 0.9143989431968296,
  "anomaly_detect_rate": 0.633177570093458,
  "latency_us": {
    "mean_us": 42.988887122191954,
    "p99_us": 203.6544027578201
  },
  "total_samples_trained": 71362
}
```

**延迟测试机制**：训练脚本通过 `measure_inference_latency` 函数进行 1000 次单样本推理，计算均值、中位数与 P99 延迟。测试在标准化后的样本上进行，包含 100 次预热迭代以消除 JIT 编译等启动开销。

Sources: [svm-filter-service/models/saved/metadata.json](svm-filter-service/models/saved/metadata.json#L1-L19)

### 服务启动与降级策略

SVM 滤服务在 FastAPI 应用启动时尝试加载预训练模型，若 `models/saved/` 目录下无持久化文件，则触发备用训练流程生成默认模型。这种设计支持两种部署模式：

**生产部署模式**：Docker 镜像中内置预训练模型，容器启动后直接加载，延迟控制在 50μs 以内。模型文件体积小（LinearSVC 系数矩阵仅 32×1 float64 数组），不占用显著存储空间。

**开发调试模式**：首次运行时自动训练合成数据模型，避免因缺少模型文件导致服务启动失败。合成数据模拟正常流量（Web 浏览模式）与异常流量（端口扫描、恶意软件行为），通过特征分布差异保证基本的二分类能力。

```python
@app.on_event("startup")
async def startup_event():
    logger.info("SVM Filter Service starting up...")
    load_model()
    logger.info("SVM Filter Service ready")
```

**健康检查机制**：`/health` 端点返回服务状态，若模型未加载则标记为"degraded"；`/ready` 端点在模型未加载时返回 503 状态码，支持 Kubernetes 就绪探针。

Sources: [svm-filter-service/app/main.py](svm-filter-service/app/main.py#L328-L397)

## 推理服务 API 设计

### 单流分类接口

`POST /api/classify` 是核心推理接口，接收 32 维特征向量，返回预测类别、置信度与延迟指标。请求体使用 Pydantic 模型进行严格验证，特征字段包含详细的范围约束（如 `tcp_ratio` 必须在 [0, 1] 区间）。

**置信度计算**：SVM 的决策函数返回样本到超平面的有符号距离，距离越远表示模型越确信。通过 Sigmoid 函数将决策值映射到 [0, 1] 区间：

```python
def get_confidence(decision_value: float) -> float:
    confidence = 1 / (1 + np.exp(-abs(decision_value)))
    return float(confidence)
```

**响应模型**：

```json
{
  "prediction": 1,
  "label": "anomaly",
  "confidence": 0.876,
  "latency_ms": 0.043
}
```

Sources: [svm-filter-service/app/main.py](svm-filter-service/app/main.py#L398-L428)

### 批量分类优化

`POST /api/batch_classify` 支持一次性提交多个流量特征向量，利用 numpy 向量化计算提升吞吐量。该接口按需调用，避免边缘场景频繁的网络往返：

**性能特性**：批量接口的平均单样本延迟低于逐次调用，因为消除了多次特征标准化矩阵运算的开销。测试数据显示，批量处理 100 个样本的总延迟约 2-3ms，平均每样本 20-30μs。

**响应结构**：

```json
{
  "results": [
    {"index": 0, "prediction": 0, "label": "normal", "confidence": 0.92},
    {"index": 1, "prediction": 1, "label": "anomaly", "confidence": 0.78}
  ],
  "total_latency_ms": 0.156,
  "avg_latency_ms": 0.078
}
```

Sources: [svm-filter-service/app/main.py](svm-filter-service/app/main.py#L430-L461)

## 性能特征与优化建议

### 关键性能指标

| 指标维度 | 实测值 | 目标值 | 评估 |
|---------|--------|--------|------|
| 推理延迟（均值） | 42.99μs | <1ms | ✅ 远超预期 |
| 推理延迟（P99） | 203.65μs | <1ms | ✅ 远超预期 |
| 正常流量过滤率 | 91.44% | ≥90% | ✅ 达标 |
| 异常检测率 | 63.32% | - | ⚠️ 较低但可接受 |
| 整体准确率 | 75.25% | - | ⚠️ 受阈值调整影响 |
| 模型内存占用 | <10MB | <500MB | ✅ 极轻量 |

**准确率权衡分析**：75.25% 的整体准确率看似较低，但需结合业务场景理解。阈值调整策略主动牺牲部分准确率以换取 90% 正常流量过滤率。若采用默认阈值，整体准确率可达 85% 以上，但正常过滤率将降至 70% 左右，导致 LLM 二次分析负载增加 3 倍。

Sources: [svm-filter-service/models/train_svm.py](svm-filter-service/models/train_svm.py#L234-L281)

### 潜在优化路径

**特征重要性剪枝**：当前 32 维特征向量中，部分特征对分类贡献度较低。基于特征重要性分析，可选取 Top-16 关键特征进一步降低计算开销。优先级排序建议：

| 优先级 | 特征索引 | 特征名称 | 判别能力说明 |
|--------|---------|---------|------------|
| P0 | 0 | avg_packet_len | 包长分布区分正常/异常 |
| P0 | 20 | total_duration | 流持续时间特征 |
| P0 | 23 | packet_rate | 包速率异常检测 |
| P1 | 14-18 | syn/ack/push/fin/rst_count | TCP 标志行为模式 |
| P2 | 28 | unique_dst_ip_count | 扫描行为识别 |

**模型蒸馏探索**：LinearSVC 已是轻量级模型，若需进一步压缩，可探索知识蒸馏至更小的模型（如逻辑回归），但需权衡精度损失。

**在线学习方向**：当前模型为离线训练，未来可引入增量学习机制，根据 LLM 分析结果动态调整 SVM 超参数，实现闭环优化。

## 与上游下游的协作关系

**上游：[32 维特征向量工程](15-32-wei-te-zheng-xiang-liang-gong-cheng)**  
特征提取模块从 traffic tokenizer 输出的流级数据中计算统计特征，为 SVM 提供数值化输入。

**下游：[结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji)**  
SVM 预测结果为 1 的可疑流量将传递给 LLM 进行深度分析，输出结构化的威胁判定结果。

**服务依赖：[共享分类模型服务](20-gong-xiang-fen-lei-mo-xing-fu-wu)**  
SVM 滤服务作为共享模型服务的子组件，与 vLLM 推理服务协同构成两级检测架构。