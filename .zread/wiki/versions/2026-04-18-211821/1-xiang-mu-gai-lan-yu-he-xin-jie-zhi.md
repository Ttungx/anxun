探微是面向多区域网络环境的边缘智能威胁检测系统，通过 **端云协同架构** 解决传统中心化检测方案在延迟、带宽成本和结论可信度方面的三重困境。系统在边缘侧完成流量重组、SVM 初筛与 LLM 精判，仅向中心上传结构化情报（不上传原始流量），实现核心网上行带宽压降超过 70%，同时将检测延迟从分钟级压至秒级。

Sources: [README.md](README.md#L1-L34), [docs/比赛文档/项目概览.md](docs/比赛文档/项目概览.md#L1-L15)

## 问题背景与核心价值

传统网络威胁检测依赖中心化流量汇聚与离线分析，在多区域校园网场景下暴露三个核心问题：**流量回传延迟高**（无法边缘实时拦截）、**跨区域带宽成本昂贵**（全量包传输受限）、**自由文本 LLM 输出不稳定**（下游系统消费困难）。探微通过以下架构创新系统性解决这些问题：

### 边缘侧实时检测闭环

每个区域部署独立的 `edge-agent`，在本地完成流量重组、SVM 初筛和 LLM 精判，SVM 过滤掉 90%+ 的正常流量，仅将可疑流量交给 LLM 进行语义分析，大幅降低推理成本的同时保证实时性。

Sources: [docs/比赛文档/项目概览.md](docs/比赛文档/项目概览.md#L17-L22)

### 结构化分类契约机制

LLM 分类结果被约束为严格的 JSON 契约，标签只能来自白名单，非法输出自动降级为 Suspicious，保证下游系统消费的稳定性。

Sources: [docs/比赛文档/项目概览.md](docs/比赛文档/项目概览.md#L24-L26)

### 端云带宽压降红线

系统通过 **双重截断**（时间窗口 ≤ 60s，包数量 ≤ 10）和 **结构化情报上传**（禁传原始 pcap/payload）实现带宽压降目标，核心网上行带宽占用降低超过 70%。

Sources: [docs/design-docs/core-beliefs.md](docs/design-docs/core-beliefs.md#L46-L48)

### 守卫纠偏与事件聚合

在 LLM 输出后执行保守兜底逻辑（如目标端口 445 且 SMB 利用特征但 LLM 标记 Normal 时自动纠偏为 Suspicious），并将逐流威胁聚合成可讲述的事件，避免首屏被噪声淹没。

Sources: [docs/比赛文档/项目概览.md](docs/比赛文档/项目概览.md#L28-L31)

## 三层架构拓扑

系统采用 **Console + Edge-Agent + Central-Agent** 三层协同架构，通过明确的职责边界与通信约束保证系统的可扩展性与故障隔离：

```mermaid
graph TB
    subgraph "控制平面 - Console"
        Console["Console<br/>统一控制台<br/>:3000"]
    end
    
    subgraph "边缘执行平面 - Edge Agents"
        Edge1["edge-agent<br/>区域1<br/>:8002"]
        Edge2["edge-agent<br/>区域2<br/>:8004"]
        Edge3["edge-agent<br/>区域3<br/>:8005"]
        
        SVM["svm-filter-service<br/>轻量初筛<br/>:8001"]
        ModelService["central-edge-model-service<br/>共享推理<br/>:8090"]
    end
    
    subgraph "中心认知平面 - Central"
        Central["central-agent<br/>中心智能体<br/>:8003"]
        LLM["外部 LLM API"]
    end
    
    Console -->|检测任务| Edge1
    Console -->|检测任务| Edge2
    Console -->|检测任务| Edge3
    Console -->|案件查询| Central
    
    Edge1 -->|SVM 初筛| SVM
    Edge2 -->|SVM 初筛| SVM
    Edge3 -->|SVM 初筛| SVM
    
    Edge1 -->|LLM 推理| ModelService
    Edge2 -->|LLM 推理| ModelService
    Edge3 -->|LLM 推理| ModelService
    
    Edge1 -.->|结构化情报| Central
    Edge2 -.->|结构化情报| Central
    Edge3 -.->|结构化情报| Central
    
    Central -->|复核分析| LLM
    Central -.->|取证回拉| Edge1
    Central -.->|动作下发| Edge1
```

**关键约束**：Console 不得绕过 Edge-Agent 直接调用 SVM 或模型服务；Edge-Agent 到 Central-Agent 只允许上传结构化情报（禁止原始流量）；Central-Agent 可按需回拉 Edge 侧证据并下发调查动作。

Sources: [docs/design-docs/architecture.md](docs/design-docs/architecture.md#L1-L60), [docker-compose.yml](docker-compose.yml#L1-L60)

## 五阶段检测工作流

Edge-Agent 执行的五阶段检测流水线是系统的核心能力，通过级联过滤实现高效与精准的平衡：

| 阶段 | 名称 | 核心机制 | 目标 |
|------|------|----------|------|
| 1 | 流重组 | 基于五元组的双向流重组 | 还原完整会话上下文 |
| 2 | 双重截断 | 时间窗口 ≤ 60s，包数量 ≤ 10 | 控制推理成本与带宽 |
| 3 | SVM 初筛 | 微秒级二分类（32 维特征向量） | 过滤 90%+ 正常流量 |
| 4 | 跨模态分词 | 内置轻量分词，Token 序列 ≤ 690 | 为 LLM 准备结构化输入 |
| 5 | LLM 推理 | Qwen3.5-0.8B 定性标签输出 | 语义级威胁判别 |

Sources: [README.md](README.md#L64-L73), [edge-agent/app/main.py](edge-agent/app/main.py#L1-L40)

## 技术栈与资源约束

系统面向边缘部署场景优化，采用轻量化技术栈与严格的资源约束：

| 层次 | 技术栈 | 内存约束 | 核心职责 |
|------|--------|----------|----------|
| Edge 检测 | FastAPI + scapy + numpy | 256-500MB | 流量解析、SVM 过滤、LLM 分类编排 |
| SVM 过滤 | scikit-learn | 128-300MB | 32 维特征向量二分类 |
| 共享推理 | vLLM + HuggingFace | 2-4GB + GPU | Qwen3.5-0.8B 多 Edge 共享推理 |
| 中心研判 | FastAPI + 外部 LLM | 独立部署 | 案件编排、跨 Edge 关联、复核闭环 |
| 控制台 | React 18 + TypeScript | N/A | 统一管理界面、可视化流水线 |

**技术栈红线**：禁止将 torch/tensorflow/transformers 直接引入 Edge-Agent（避免重推理栈）；禁止使用 pandas（内存开销大）；Central-Agent 不本地常驻巨型模型（使用外部 LLM API）。

Sources: [docs/design-docs/core-beliefs.md](docs/design-docs/core-beliefs.md#L23-L58), [README.md](README.md#L36-L45)

## 端云数据安全红线

系统严格区分 **允许上云** 与 **禁止上云** 的数据类型，确保隐私安全与带宽压降双目标：

| 允许上云的结构化情报 | 禁止上云的原始数据 |
|---------------------|-------------------|
| edge_id、report_id、schema_version | 原始 pcap 二进制 |
| 五元组与流量元信息 | 原始 payload |
| SVM 与边缘分类结果 | 完整数据包十六进制 |
| 压缩 token 与带宽统计 | 边缘 prompt/完整模型输出 |
| 事件聚合与威胁叙事 | 本地路径、内部 URL、异常栈 |

Sources: [docs/design-docs/core-beliefs.md](docs/design-docs/core-beliefs.md#L62-L75)

## 项目目录结构

```
/root/anxun/
├── console/                  # 统一控制台（前端 + 后端）
│   ├── frontend/             # React 18 + TypeScript + Vite
│   └── backend/              # FastAPI 路由与代理
├── edge-agent/               # 边缘智能体（五阶段检测核心）
│   └── app/
│       ├── main.py           # 主程序与 API 端点
│       ├── flow_processor.py # 流重组逻辑
│       ├── traffic_tokenizer.py # 跨模态分词
│       ├── classification_contract.py # 结构化分类契约
│       └── incident_aggregator.py # 事件聚合
├── central-agent/            # 中心智能体（案件编排与研判）
│   └── app/
│       ├── main.py           # 案件管理 API
│       ├── review_loop.py    # 复核闭环逻辑
│       └── edge_client.py    # Edge 回拉代理
├── svm-filter-service/       # SVM 初筛服务
│   └── models/               # 训练脚本与模型文件
├── central-edge-model-service/ # 共享推理服务
│   └── app/
│       ├── main.py           # vLLM 推理入口
│       └── config.py         # 模型配置
└── docs/                     # 完整技术文档
    ├── design-docs/          # 架构设计文档
    ├── references/           # API 规范与部署参考
    └── 比赛文档/             # 演示与部署说明
```

Sources: [README.md](README.md#L147-L220), [get_dir_structure](.)

## 下一步阅读建议

根据您的学习目标，推荐以下阅读路径：

**入门实践**：
- [快速启动与环境配置](2-kuai-su-qi-dong-yu-huan-jing-pei-zhi) - 三步启动系统并验证服务
- [演示样本与检测流程体验](3-yan-shi-yang-ben-yu-jian-ce-liu-cheng-ti-yan) - 使用内置样本体验完整检测链路
- [多 Edge 协同模式部署](4-duo-edge-xie-tong-mo-shi-bu-shu) - 验证多区域协同能力

**架构理解**：
- [三层架构拓扑与职责边界](6-san-ceng-jia-gou-tuo-bu-yu-zhi-ze-bian-jie) - 深入理解 Console/Edge/Central 分层设计
- [五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu) - 掌握边缘检测流水线细节
- [端云数据安全红线](14-duan-yun-shu-ju-an-quan-hong-xian) - 理解数据上传约束机制

**核心算法**：
- [32 维特征向量工程](15-32-wei-te-zheng-xiang-liang-gong-cheng) - SVM 过滤的技术基础
- [结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji) - LLM 输出的稳定性保障
- [守卫纠偏规则引擎](18-shou-wei-jiu-pian-gui-ze-yin-qing) - 保守兜底与自动纠错

**工程运维**：
- [容器编排与资源约束](31-rong-qi-bian-pai-yu-zi-yuan-yue-shu) - 生产环境部署配置
- [失败隔离与降级策略](32-shi-bai-ge-chi-yu-jiang-ji-ce-lue) - 故障容错机制