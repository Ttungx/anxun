跨模态流量分词是探微系统中连接网络协议数据与语言模型推理的关键桥梁，负责将二进制网络流量转换为 LLM 可理解的 Token 序列，同时遵循严格的边缘资源约束和双重截断保护机制。该模块位于边缘智能体的检测工作流第四阶段，承接 SVM 初筛后的异常流量，为后续 LLM 分类推理提供结构化输入。

## 核心架构设计

跨模态流量分词遵循**零重度依赖**原则，在边缘容器中仅使用轻量级文本处理，避免引入 PyTorch、Transformers 等重型推理栈。其架构设计融合了 TrafficLLM 的预处理思路，但已完全内置到项目中，不再依赖外部参考项目。

```mermaid
flowchart TB
    subgraph Input["输入层"]
        PCAP[PCAP 文件]
    end
    
    subgraph FlowProcessor["流处理器"]
        FP1[五元组提取]
        FP2[双向流重组]
        FP3[物理截断<br/>时间窗口60s<br/>包数量10个]
    end
    
    subgraph TextBuilder["文本构建器"]
        TB1[十六进制编码]
        TB2["<pck> 标签封装"]
        TB3[流文本拼接]
    end
    
    subgraph Tokenizer["分词器"]
        T1[Token 估算<br/>4字符/token]
        T2["Token 截断<br/>上限 690"]
        T3[提示词构建]
    end
    
    subgraph Contract["契约层"]
        C1[JSON Schema 定义]
        C2[标签白名单校验]
        C3[解析状态管理]
    end
    
    subgraph Output["输出层"]
        PROMPT[结构化提示词]
        META[Token 元数据]
    end
    
    PCAP --> FP1 --> FP2 --> FP3
    FP3 --> TB1 --> TB2 --> TB3
    TB3 --> T1 --> T2 --> T3
    T3 --> C1 --> C2 --> C3
    C3 --> PROMPT
    T2 --> META
```

整个流程分为三个关键阶段：**流文本构建**将截断后的数据包转换为十六进制序列；**Token 分词**执行估算与二次截断确保输入长度合规；**契约封装**生成符合 JSON Schema 的结构化提示词，强制 LLM 输出可解析的标签结果。

Sources: [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L1-L80), [flow_processor.py](edge-agent/app/flow_processor.py#L1-L162)

## 流文本构建协议

流文本构建是跨模态转换的第一步，将网络层的二进制数据转换为文本模态的中间表示。该过程在 `FlowProcessor.flow_to_text()` 方法中实现，采用领域特定的文本格式规范。

### 十六进制编码与标签封装

单个数据包的文本表示采用**原始十六进制编码**，配合 `<pck>` 标签进行边界标识。这种设计参考了 TrafficLLM 的 "traffic words" 特征思想，将二进制协议字段转换为 LLM 可理解的文本序列：

```python
# 单包编码示例
packet_hex = "e2c34d9ed369a1b2c3d4"  # 原始二进制的十六进制表示
text_packet = "<pck>e2c34d9ed369a1b2c3d4"  # 带标签的封装格式
```

流的文本表示通过连接多个包编码形成：

```python
# 流文本构建规则
flow_text = "<pck>hex_data1<pck>hex_data2<pck>hex_data3..."
# 示例：
# <pck>00112233445566778899<pck>aabbccddeeff0011<pck>223344556677889900
```

该格式的优势在于：**保留原始协议语义**的同时避免非可打印字符干扰；**固定标签边界**便于 LLM 识别包与包之间的分隔；**十六进制紧凑编码**相比 Base64 编码减少约 33% 的长度开销。

Sources: [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L200-L231), [flow_processor.py](edge-agent/app/flow_processor.py#L473-L487)

### 领域规范文本格式

除了十六进制编码外，系统还支持**领域规范文本格式**，将协议字段显式展开为键值对形式，便于 LLM 理解协议语义：

```python
# 领域规范格式示例
text_desc = "ip.len: 1518, ip.proto: TCP, tcp.srcport: 139, tcp.dstport: 50871, flags: 24"
# 多包拼接格式
flow_text = "ip.len: 1518, ... flags: 24 | ip.len: 1420, ... flags: 18 | ..."
```

这种格式显式暴露了 `ip.len`、`ip.proto`、`tcp.srcport`、`tcp.dstport`、`tcp.flags` 等关键字段，使 LLM 能够基于协议知识进行推理。格式选择取决于下游任务需求：十六进制编码适合**载荷模式识别**，领域规范格式适合**协议行为分析**。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L473-L487)

## Token 估算与双重截断

跨模态分词的核心挑战是在边缘资源约束下平衡信息保留与输入长度限制。系统采用**双重截断保护机制**，在物理层和 Token 层分别进行约束。

### 物理层截断（阶段 2）

物理层截断在流处理阶段执行，通过 `FlowProcessor.truncate_flow()` 方法实现三个约束：

| 约束维度 | 阈值 | 实现位置 | 拦截策略 |
|---------|------|---------|---------|
| 时间窗口 | ≤ 60 秒 | `extract_flows()` | 超时窗口的包不记录 |
| 包数量 | ≤ 前 10 个包 | `extract_flows()` + `truncate_flow()` | 达到上限后停止添加 |
| 单包长度 | ≤ 256 字节 | `TrafficTextBuilder.build_packet_text()` | 截断十六进制序列 |

```mermaid
flowchart LR
    subgraph Physical["物理层截断"]
        P1[原始流数据包]
        P2{包数量 ≤ 10?}
        P3{时间窗口 ≤ 60s?}
        P4[截断后流]
        P5[丢弃]
        
        P1 --> P2
        P2 -->|是| P3
        P2 -->|否| P5
        P3 -->|是| P4
        P3 -->|否| P5
    end
```

物理截断的实现采用**早期拦截策略**：在 `extract_flows()` 方法中，当流已达到 10 个包或时间窗口超限，后续到达的包直接跳过记录，避免无效的数据拷贝和内存占用。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L280-L332), [traffic-tokenization.md](docs/design-docs/traffic-tokenization.md#L9-L22)

### Token 层截断（阶段 4）

Token 层截断在分词阶段执行，通过 `TrafficTokenizer._truncate_to_token_limit()` 方法实现，确保生成的提示词不超过 LLM 输入窗口限制：

```python
# Token 估算算法
def _estimate_token_count(self, text: str) -> int:
    hex_chars = sum(1 for c in text if c in '0123456789abcdefABCDEF')
    other_chars = len(text) - hex_chars
    # 十六进制字符：2 字符/token（词汇表中通常无此组合）
    # 普通字符：4 字符/token（英文文本近似）
    estimated_tokens = (hex_chars // 2) + (other_chars // 4)
    return estimated_tokens
```

该启发式算法考虑了十六进制数据与普通文本的 Token 分布差异。**截断策略**采用比例缩放，保留指令部分，对数据部分进行压缩：

```python
def _truncate_to_token_limit(self, text: str) -> Tuple[str, bool]:
    estimated = self._estimate_token_count(text)
    if estimated <= self.max_token_length:
        return text, False
    
    # 计算保留比例（留 5% 余量）
    ratio = self.max_token_length / estimated
    target_length = int(len(text) * ratio * 0.95)
    truncated = text[:target_length]
    return truncated, True
```

Sources: [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L82-L114)

### 双重截断的协同保护

两个截断层协同工作，形成**漏斗式数据约束**：

| 阶段 | 截断层 | 约束类型 | 目标 | 数据量级 |
|-----|--------|---------|------|---------|
| 阶段 2 | 物理层 | 时间 + 数量 + 长度 | 防止 OOM、保证实时性 | 60 秒 × 10 包 × 256 字节 |
| 阶段 4 | Token 层 | Token 数量 | 适配 LLM 窗口 | ≤ 690 Token |

物理截断首先将数据量控制在**百 KB 级别**，Token 截断进一步将文本压缩到**数百 Token 级别**，确保端到端检测延迟在 5 秒红线内。

Sources: [traffic-tokenization.md](docs/design-docs/traffic-tokenization.md#L9-L22), [core-beliefs.md](docs/design-docs/core-beliefs.md#L53-L59)

## 结构化契约封装

跨模态分词的最终输出是**JSON 契约提示词**，通过 `build_classification_prompt()` 构建强制 LLM 输出结构化 JSON 的提示词，配合 `parse_classification_response()` 实现确定性解析。

### JSON 契约提示词构建

契约提示词明确指定了输出 Schema 和标签白名单：

```python
def build_classification_prompt(*, flow_text: str, five_tuple: dict) -> str:
    return (
        "You are a network traffic classifier. Return JSON only. "
        'Use one label from ["Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal"].\n'
        'Output schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}\n'
        f"Five-tuple: {json.dumps(five_tuple, ensure_ascii=False)}\n"
        f"Flow text: {flow_text}"
    )
```

该提示词包含三个关键要素：**任务角色定义**（网络流量分类器）、**输出格式约束**（JSON only + Schema）、**标签白名单**（7 种恶意/正常类别）。这种设计避免了 LLM 输出自由文本导致的解析失败。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L84-L96)

### 标签白名单与解析状态

标签白名单定义在 `ALLOWED_LABELS` 中，包含 7 个有效标签：

| 标签 | 类别 | 说明 |
|-----|-----|-----|
| `Malware` | 恶意 | 恶意软件流量 |
| `Exploit` | 恶意 | 漏洞利用流量 |
| `C2` | 恶意 | 命令控制通道 |
| `Scan` | 恶意 | 扫描探测流量 |
| `DDoS` | 恶意 | 分布式拒绝服务 |
| `Suspicious` | 可疑 | 异常但未确定 |
| `Normal` | 正常 | 正常业务流量 |

解析状态机制处理三种失败模式：

```mermaid
stateDiagram-v2
    [*] --> JSONDecode: LLM 响应
    JSONDecode --> ParseFailed: 非 JSON
    JSONDecode --> ValidateLabel: JSON 对象
    ParseFailed --> Suspicious: label=Suspicious<br/>guardrail_candidate=True
    ValidateLabel --> InvalidLabel: 标签不在白名单
    ValidateLabel --> Success: 标签有效
    InvalidLabel --> Suspicious: label=Suspicious<br/>guardrail_candidate=True
    Success --> NormalGuardrail: label=Normal<br/>guardrail_candidate=True
    Success --> ThreatLabel: 其他恶意标签<br/>guardrail_candidate=False
```

解析结果通过 `ClassificationParseResult` 数据类暴露稳定字段给下游消费者：

```python
@dataclass
class ClassificationParseResult:
    label: str                    # 解析后的标签（必定在白名单内或 Suspicious）
    confidence: float | None      # LLM 置信度 0.0-1.0
    rationale: str               # 分类理由
    evidence_signals: list[str]   # 证据信号列表
    parse_status: str            # ok | parse_failed | invalid_label
    raw_response: str            # 截断的原始响应（最多 300 字符）
    guardrail_candidate: bool    # 是否需要守卫检查
```

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L22-L161)

## 轻量化技术约束

跨模态分词模块严格执行边缘容器的技术栈红线，确保在 2GB~4GB 内存约束下稳定运行。

### 禁止依赖清单

| 禁止依赖 | 替代方案 | 原因 |
|---------|---------|-----|
| `torch` / `tensorflow` | 无需本地推理 | 推理栈由 central-edge-model-service 提供 |
| `transformers` | 轻量级 Token 估算 | 避免引入大词汇表模型 |
| `pandas` | 原生 dict/list | 减少内存开销 |
| TrafficLLM 外部项目 | 内置实现 | 解除部署依赖 |

### 允许依赖清单

| 允许依赖 | 用途 | 内存占用 |
|---------|-----|---------|
| `scapy` | 协议解析 | ~50MB |
| `numpy` | 数值计算 | ~30MB |
| `loguru` | 日志记录 | ~5MB |
| `fastapi` | API 服务 | ~20MB |

系统通过**远程调用 central-edge-model-service** 的方式避免将重型推理栈带入边缘层，分词模块仅负责文本预处理和 Token 估算，真正的 LLM 推理由共享服务完成。

Sources: [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L51-L59), [core-beliefs.md](docs/design-docs/core-beliefs.md#L29-L50)

## 完整工作流示例

以下展示一个完整的跨模态分词流程，从原始流量到结构化提示词：

```mermaid
sequenceDiagram
    participant PCAP as PCAP 文件
    participant FP as FlowProcessor
    participant TB as TrafficTextBuilder
    participant TK as TrafficTokenizer
    participant CC as ClassificationContract
    participant LLM as 模型服务

    PCAP->>FP: 原始数据包
    FP->>FP: 提取五元组
    FP->>FP: 双向流重组
    FP->>FP: 物理截断(60s/10包)
    FP->>TB: 截断后流对象
    TB->>TB: 十六进制编码
    TB->>TB: <pck> 标签封装
    TB->>TK: 流文本
    TK->>TK: Token 估算
    TK->>TK: Token 截断(≤690)
    TK->>CC: 截断后文本 + 五元组
    CC->>CC: 构建 JSON 契约提示词
    CC->>LLM: 结构化提示词
    LLM-->>CC: JSON 响应
    CC->>CC: 解析 + 白名单校验
    CC-->>TK: ClassificationParseResult
```

具体示例数据流：

```python
# 输入：截断后的流对象
flow.packets = [PacketInfo(size=1518, tcp_flags=24, ...), ...]

# 阶段 1：流文本构建
flow_text = "<pck>0011223344556677889900aabbccddeeff00112233445566<pck>aabbccddeeff0011..."

# 阶段 2：Token 截断（假设超过 690）
# 算法估算后截断到约 650 Token

# 阶段 3：契约封装
prompt = """You are a network traffic classifier. Return JSON only. 
Use one label from ["Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal"].
Output schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}
Five-tuple: {"src_ip": "192.168.1.100", "dst_ip": "10.0.0.1", "src_port": 54321, "dst_port": 443, "protocol": "TCP"}
Flow text: <pck>00112233..."""

# 输出：LLM 响应解析
result = ClassificationParseResult(
    label="C2",
    confidence=0.92,
    rationale="Suspicious encrypted channel with beacon behavior",
    evidence_signals=["regular_interval", "small_payload", "high_entropy"],
    parse_status="ok",
    guardrail_candidate=False
)
```

Sources: [main.py](edge-agent/app/main.py#L565-L589), [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L132-L152)

---

跨模态流量分词模块通过**物理截断→文本构建→Token 截断→契约封装**的四阶段流程，将网络流量转换为 LLM 可理解的输入，同时严格遵守边缘容器的资源约束。其设计精髓在于：用轻量级启发式算法替代重型推理栈，用结构化契约替代自由文本输出，在信息保留与资源约束之间达成精确平衡。下一阶段将进入 LLM 分类推理，详见 [结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji)。