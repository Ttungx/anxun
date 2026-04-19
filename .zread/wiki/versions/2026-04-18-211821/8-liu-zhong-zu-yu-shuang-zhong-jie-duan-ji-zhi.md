**流重组与双重截断机制**是探微（Tanwei）边缘智能体在流量检测流水线中的核心数据处理模块，承担着从原始 pcap 文件到结构化会话流的转换职责，并通过双重截断保护机制确保边缘容器在资源受限环境下的稳定运行。这一机制位于五阶段检测工作流的第一、二阶段，为后续的 SVM 初筛和 LLM 推理提供标准化输入，是整个端云协同检测体系的物理约束基石。

## 架构定位与核心价值

流重组与双重截断机制在三层架构拓扑中处于**边缘执行平面**的核心处理层，其设计直接响应了系统在核心信仰中确立的物理约束——边缘容器 2GB~4GB 内存、10GB~50GB 存储的资源红线，以及禁止传输原始 pcap 二进制的数据安全红线。该机制通过五元组重组实现双向会话流的归一化，通过双重截断在物理层面和时间维度上限定数据规模，从而在保证检测有效性的前提下，将内存占用控制在可预测范围内，并将后续传输至中心智能体的数据量压缩至结构化元信息级别，实现 70% 以上的带宽压降目标。

Sources: [architecture.md](docs/design-docs/architecture.md#L1-L32), [core-beliefs.md](docs/design-docs/core-beliefs.md#L19-L26), [main.py](edge-agent/app/main.py#L440-L474)

### 流重组的架构位置

```mermaid
flowchart TD
    subgraph EdgePlane["边缘执行平面"]
        PcapInput["原始 pcap 文件"] --> FlowRecon["阶段1：流重组"]
        FlowRecon --> DoubleTrunc["阶段2：双重截断"]
        DoubleTrunc --> SVMFilter["阶段3：SVM 初筛"]
        SVMFilter --> LLMInfer["阶段4-5：LLM 推理"]
    end
    
    subgraph Constraints["物理约束层"]
        MemoryLimit["内存：2GB~4GB"]
        TimeWindow["时间窗口：≤60s"]
        PacketCount["包数量：≤10"]
        TokenLength["Token长度：≤690"]
    end
    
    DoubleTrunc -.->|约束| MemoryLimit
    DoubleTrunc -.->|时间截断| TimeWindow
    DoubleTrunc -.->|数量截断| PacketCount
    LLMInfer -.->|Token截断| TokenLength
    
    style FlowRecon fill:#e1f5fe
    style DoubleTrunc fill:#fff3e0
    style Constraints fill:#ffebee
```

五元组流重组将离散的网络数据包按照**源IP、目的IP、源端口、目的端口、协议类型**五个维度进行分组，实现双向通信流的归一化合并。这一过程解决了原始 pcap 流量分析中的两个核心问题：其一，将分散的数据包重组为完整的会话上下文，使后续 LLM 推理能够基于协议交互序列而非孤立包片段进行判断；其二，通过标准化五元组实现双向流的统一标识，避免请求-响应双向通信被误判为两个独立流，从而提升检测准确性并减少冗余分析。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L54-L85), [flow_processor.py](edge-agent/app/flow_processor.py#L226-L242)

## 五元组流重组机制

五元组流重组的核心实现依赖于**流式读取**与**标准化归一**两个关键技术点。流式读取通过 `PcapReader` 迭代器逐包处理 pcap 文件，避免一次性加载全部数据包导致内存溢出；标准化归一通过五元组规范化算法，将双向流的两个端点按照字典序排序，确保同一会话的请求与响应数据包被合并到同一流对象中。

### FiveTuple 数据结构

五元组作为流的唯一标识符，其数据结构设计遵循**不可变哈希对象**原则，通过 `dataclass` 实现并覆盖 `__hash__` 与 `__eq__` 方法，确保可作为字典键进行高效流索引。每个 FiveTuple 实例包含五个核心字段：`src_ip`（源IP地址）、`dst_ip`（目的IP地址）、`src_port`（源端口）、`dst_port`（目的端口）、`protocol`（协议类型，支持 TCP、UDP 及其他 IP 协议）。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L54-L85)

### 双向流归一化算法

双向流归一化是流重组机制中最关键的算法设计。在网络通信中，客户端发起的请求包与服务端返回的响应包在五元组上呈现为**镜像关系**——请求流的五元组为 `(ClientIP, ServerIP, ClientPort, ServerPort, Protocol)`，而响应流则为 `(ServerIP, ClientIP, ServerPort, ClientPort, Protocol)`。若不加处理，这两个五元组将被识别为两个独立流，导致会话上下文断裂。

归一化算法采用**端点字典序排序**策略：将五元组的两个端点 `(src_ip, src_port)` 与 `(dst_ip, dst_port)` 进行比较，若端点1大于端点2，则交换五元组的源与目的字段。这一操作确保同一双向会话的所有数据包，无论其方向如何，最终都会映射到**相同的规范化五元组**，从而实现流的有效归并。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L226-L242)

```python
# 双向流归一化核心逻辑
def _normalize_five_tuple(self, five_tuple: FiveTuple) -> FiveTuple:
    endpoint1 = (five_tuple.src_ip, five_tuple.src_port)
    endpoint2 = (five_tuple.dst_ip, five_tuple.dst_port)
    
    if endpoint1 > endpoint2:  # 字典序比较
        return FiveTuple(
            src_ip=five_tuple.dst_ip,
            dst_ip=five_tuple.src_ip,
            src_port=five_tuple.dst_port,
            dst_port=five_tuple.src_port,
            protocol=five_tuple.protocol
        )
    return five_tuple
```

### 流式重组流程

流式重组采用**增量聚合**模式：初始化一个以 FiveTuple 为键的流字典 `flows_dict`，通过 `PcapReader` 逐包读取 pcap 文件，对每个有效数据包提取五元组信息并标准化后，判断是否已存在对应流对象。若不存在则创建新流，若存在则追加数据包。整个过程在单次迭代中完成，内存占用与活跃流数量成正比而非 pcap 文件总大小，有效防止 OOM（内存溢出）风险。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L244-L295)

## 双重截断保护机制

双重截断机制是边缘容器资源约束的**物理防护层**，通过两重截断防线确保处理后的流数据符合内存与计算资源的硬性边界。第一重截断（物理截断）在流重组阶段实时执行，防止超规模流持续占用内存；第二重截断（特征截断）在重组完成后精确执行，确保每个流的时间窗口与包数量严格达标，为后续特征提取提供一致性保证。

### 第一重截断：物理截断防线

物理截断防线在流式重组过程中实时生效，当检测到流已达到截断阈值时，**跳过后续数据包的记录**而非丢弃整个流。这一设计在保证流完整性的同时，防止持续活跃的长连接流无限占用内存。物理截断判断逻辑嵌入在 `extract_flows` 方法的流式迭代中，对每个待添加的数据包执行两项检查：其一，流当前包数量是否已达到 `max_packet_count` 阈值（默认10个）；其二，数据包时间戳是否超出流的起始时间窗口 `max_time_window`（默认60秒）。

若任一条件满足，物理截断防线将跳过当前数据包的 `add_packet` 操作，继续读取后续数据包但不再记录，从而实现流的自然截断。这种"软截断"策略确保流对象不会因截断而丢失已累积的有效数据，同时避免在重组阶段抛出异常中断整个处理流程。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L281-L287)

### 第二重截断：特征截断防线

特征截断防线在流重组完成后对所有流对象执行**精确截断**，确保每个输出的流数据严格符合时间与数量约束。与物理截断的"跳过记录"策略不同，特征截断采用"精确裁剪"策略：从流起始时间开始遍历数据包列表，在首次超出时间窗口或数量阈值的位置截断，生成一个新的截断流对象。

特征截断的核心实现位于 `truncate_flow` 方法，其逻辑为：初始化截断包列表与起始时间，遍历原始流的所有数据包，对每个包执行时间窗口检查（当前包时间戳 - 起始时间 > max_time_window）与包数量检查（已截断包数 >= max_packet_count），任一条件触发即终止遍历，返回由截断包列表构成的新流对象。这一过程确保后续特征提取与 LLM 推理接收到的流数据在维度上完全一致，避免因流规模差异导致特征向量不稳定。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L297-L332)

### 双重截断的参数边界

双重截断机制的参数配置通过环境变量在系统启动时注入，核心参数包括三个维度：**时间窗口**（`MAX_TIME_WINDOW`）、**包数量**（`MAX_PACKET_COUNT`）、**单包最大长度**（`MAX_PACKET_LENGTH`）。这三个参数共同构成流数据的物理边界，确保处理后的流在内存占用、计算复杂度与传输带宽上均符合边缘容器的资源红线。

| 参数名 | 默认值 | 环境变量 | 作用范围 | 红线依据 |
|--------|--------|----------|----------|----------|
| MAX_TIME_WINDOW | 60s | `MAX_TIME_WINDOW` | 流时间跨度 | 突发攻击检测窗口 |
| MAX_PACKET_COUNT | 10 | `MAX_PACKET_COUNT` | 流包数量 | SVM 特征向量维度 |
| MAX_PACKET_LENGTH | 256字节 | 代码常量 | 单包截断 | Token 长度预算分配 |

时间窗口参数设定为60秒，基于网络攻击的突发性行为特征——多数恶意流量在短时间内呈现异常模式（如 DDoS 攻击的包速率激增、扫描行为的连接频率异常），60秒窗口足以捕获这些瞬时特征，同时避免长时间窗口导致的内存累积风险。包数量参数设定为10个，直接对应 SVM 特征向量的32维设计——10个包的统计特征（平均值、标准差、总量）能够有效刻画流的宏观行为模式，同时为 LLM 提供足够的协议交互上下文。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L155-L158), [main.py](edge-agent/app/main.py#L112-L113), [traffic-tokenization.md](docs/design-docs/traffic-tokenization.md#L9-L21)

### 截断流程可视化

```mermaid
sequenceDiagram
    participant Pcap as pcap文件
    participant Reader as PcapReader
    participant FlowDict as 流字典
    participant PhysTrunc as 物理截断
    participant FeatTrunc as 特征截断
    participant Output as 截断流列表
    
    Pcap->>Reader: 逐包读取
    Reader->>Reader: 提取五元组
    Reader->>Reader: 标准化归一
    Reader->>FlowDict: 查找/创建流
    Reader->>PhysTrunc: 添加数据包
    
    alt 包数已达标
        PhysTrunc->>Reader: 跳过记录
    else 时间超窗口
        PhysTrunc->>Reader: 跳过记录
    else 正常添加
        PhysTrunc->>FlowDict: append(packet)
    end
    
    FlowDict->>FeatTrunc: 重组完成
    FeatTrunc->>FeatTrunc: 时间窗口裁剪
    FeatTrunc->>FeatTrunc: 包数量裁剪
    FeatTrunc->>Output: 返回截断流
```

双重截断流程从原始 pcap 读取开始，通过 PcapReader 流式迭代器逐包处理。每个数据包经过五元组提取与标准化归一后，尝试添加到对应的流对象中，物理截断防线在这一阶段实时判断是否跳过记录。当 pcap 文件完全读取后，流字典中的所有流对象进入特征截断阶段，执行精确裁剪生成最终输出流列表。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L489-L513)

## 截断参数的配置与调优

截断参数的配置遵循**边缘资源自适应**原则，通过环境变量在容器启动时注入，支持不同部署场景下的参数调优。默认参数值基于系统核心信仰中的性能指标红线（端到端检测延迟 < 5s、带宽压降率 > 70%）与物理约束（内存 2GB~4GB）推导，但在特定场景下可通过环境变量覆盖。

### 环境变量配置机制

截断参数在 `edge-agent/app/main.py` 中通过 `os.environ.get` 读取，若环境变量未设置则使用默认值。三个核心参数的读取逻辑如下：`MAX_TIME_WINDOW = int(os.environ.get("MAX_TIME_WINDOW", "60"))`、`MAX_PACKET_COUNT = int(os.environ.get("MAX_PACKET_COUNT", "10"))`、`MAX_TOKEN_LENGTH = int(os.environ.get("MAX_TOKEN_LENGTH", "690"))`。这些参数在 FlowProcessor 初始化时传入，并在整个检测流水线中保持一致性。

Sources: [main.py](edge-agent/app/main.py#L112-L114), [main.py](edge-agent/app/main.py#L457-L460)

### 参数调优建议

参数调优需在**检测有效性**与**资源消耗**之间寻求平衡。时间窗口过短（如10秒）可能遗漏慢速攻击（如APT通信）的周期性行为特征；时间窗口过长（如120秒）则显著增加内存占用与处理延迟。包数量过少（如5个）可能无法为 LLM 提供足够的协议交互上下文，导致分类置信度下降；包数量过多（如20个）则增加 Token 长度压力，可能触发第三重 Token 截断导致关键信息丢失。

| 场景类型 | 时间窗口 | 包数量 | 单包长度 | 适用说明 |
|----------|----------|--------|----------|----------|
| 标准检测 | 60s | 10 | 256字节 | 默认配置，平衡检测准确性与资源消耗 |
| 快速筛查 | 30s | 5 | 128字节 | 低延迟场景，适用于实时监控预警 |
| 深度分析 | 120s | 15 | 512字节 | 高准确性场景，适用于取证分析 |
| APT 侦测 | 180s | 20 | 256字节 | 慢速攻击场景，扩展时间窗口捕获周期行为 |

深度分析与APT侦测场景下的参数扩展需谨慎评估资源消耗——包数量扩展至15-20个将使单流内存占用增加50%-100%，在大流量场景下可能触发内存告警。建议在扩展参数前，通过监控系统观测边缘容器的内存使用率峰值，确保不超过物理红线的80%（即2GB 内存容器不超过1.6GB峰值占用）。

Sources: [core-beliefs.md](docs/design-docs/core-beliefs.md#L52-L60), [dataset-feature-engineering.md](docs/references/dataset-feature-engineering.md#L202-L213)

## 与下游检测流程的集成

双重截断后的流数据进入下游检测流程，先后经过 SVM 初筛、跨模态分词与 LLM 推理三个阶段。截断机制的输出直接影响后续处理的输入质量与计算效率——截断后的流数据需满足 SVM 特征提取的维度要求（32维统计特征）、TrafficTokenizer 的 Token 长度预算（≤690）以及 LLM 推理的结构化契约（JSON-only 输出）。

### SVM 特征提取的依赖关系

SVM 特征提取函数 `extract_statistical_features` 直接依赖截断后的流对象，从 `flow.packets` 列表中提取32维统计特征。截断参数（时间窗口与包数量）决定特征提取的数据来源规模——时间窗口影响流持续时间、包间到达时间等时间特征的计算精度；包数量影响平均值、标准差等统计特征的计算样本量。

若截断参数设置不当，可能导致特征向量失真。例如，包数量设置为5个时，标准差特征可能因样本量不足而趋近于0，削弱 SVM 模型对包长度变异行为的检测敏感性。因此，截断参数需与 SVM 模型训练时的数据规格保持一致——若 SVM 模型基于10包样本训练，则边缘容器部署时的 `MAX_PACKET_COUNT` 应设置为10，避免特征维度漂移。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L334-L471), [dataset-feature-engineering.md](docs/references/dataset-feature-engineering.md#L216-L279)

### Token 长度的第三重约束

截断后的流数据通过 `flow_to_text` 方法转换为文本表示，进入 TrafficTokenizer 进行 Token 化处理。TrafficTokenizer 定义了第三重截断约束——**Token 长度上限**（`MAX_TOKEN_LENGTH = 690`），通过 `_truncate_to_token_limit` 方法对构建的提示词进行截断，确保 LLM 推理的输入长度符合模型服务的能力边界。

Token 长度截断与双重截断（时间窗口、包数量）存在隐式依赖关系：包数量增加将直接推高 Token 数量，因每个包的协议字段描述（`ip.len: {packet_len}, ip.proto: {proto_val}, tcp.srcport: {src_port}, tcp.dstport: {dst_port}, flags: {tcp_flags}`）约占用5-8个 Token。当包数量从10扩展至20时，Token 数量相应增长约100-160个，可能突破690的上限阈值，触发第三重截断导致尾部包信息丢失。

Sources: [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L62-L114), [flow_processor.py](edge-agent/app/flow_processor.py#L473-L487)

### LLM 结构化契约的输入保障

LLM 推理阶段通过 ClassificationContract 的 `build_classification_prompt` 方法构建 JSON-only 结构化提示词，要求 LLM 返回包含 `label`、`confidence`、`rationale`、`evidence_signals` 四个字段的 JSON 对象。截断机制通过控制流数据的规模，间接保障 LLM 输入的有效性——截断后的流文本长度适中，避免超长提示词导致的模型推理超时或输出截断。

结构化契约的白名单标签（`Malware`、`Exploit`、`C2`、`Scan`、`DDoS`、`Suspicious`、`Normal`）对截断后的流文本提出语义完整性要求：流文本需包含足够的协议字段信息（至少5个包），使 LLM 能够基于 TCP 标志位、端口特征、包长度模式等信号进行有效分类。若截断参数过度压缩流数据（如包数量=3），可能导致流文本信息不足，LLM 被迫返回 `Suspicious` 低置信度标签，削弱检测准确性。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L84-L96), [classification_contract.py](edge-agent/app/classification_contract.py#L22-L24)

## 实现细节与代码解析

流重组与双重截断的核心实现集中在 `FlowProcessor` 类中，该类封装了五元组提取、流重组、双重截断、特征提取、文本转换五个核心方法。以下通过代码片段解析关键实现细节。

### FlowProcessor 类结构

FlowProcessor 类通过构造函数接收截断参数（`max_time_window`、`max_packet_count`），并定义三个类常量作为硬性边界：`MAX_TIME_WINDOW = 60`、`MAX_PACKET_COUNT = 10`、`MAX_PACKET_LENGTH = 256`。这三个常量作为默认值与环境变量注入的参数共同构成截断边界。类结构设计遵循**单一职责原则**——每个方法专注一个处理阶段，通过 `process_pcap` 方法串联完整流程。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L151-L163)

```python
class FlowProcessor:
    """流处理器：五元组重组 + 双重截断 + 特征提取"""
    
    MAX_TIME_WINDOW = 60  # 时间窗口最大值（秒）
    MAX_PACKET_COUNT = 10  # 最大包数量
    MAX_PACKET_LENGTH = 256  # 单包最大长度（字节）
    
    def __init__(self, max_time_window: int = 60, max_packet_count: int = 10):
        self.max_time_window = max_time_window
        self.max_packet_count = max_packet_count
```

### 数据包信息提取

`_get_packet_info` 方法从 Scapy 数据包对象中提取 PacketInfo 结构，包含时间戳、包大小、TCP 标志位、负载数据、原始数据五个字段。TCP 标志位通过 `int(packet[TCP].flags)` 获取整数值，后续通过 PacketInfo 的属性方法（`flag_syn`、`flag_ack`、`flag_fin`、`flag_rst`、`flag_psh`）解析具体标志位状态。负载数据通过 `bytes(packet[TCP].payload)` 提取，用于后续的跨模态分词处理。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L198-L224)

### 流文本转换的协议字段格式

`flow_to_text` 方法将截断后的流转换为文本表示，采用**键值对纯文本格式**：`ip.len: {packet_len}, ip.proto: {proto_val}, tcp.srcport: {src_port}, tcp.dstport: {dst_port}, flags: {tcp_flags}`。这一格式参考 TrafficLLM 的 "traffic words" 特征思路，将协议字段转换为 LLM 可理解的领域术语。多个包的文本描述通过管道符 ` | ` 连接，形成完整的流文本序列。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L473-L487)

```python
def flow_to_text(self, flow: Flow) -> str:
    text_packets = []
    for packet in flow.packets[:self.max_packet_count]:
        packet_len = packet.size
        proto_val = flow.five_tuple.protocol
        src_port = flow.five_tuple.src_port
        dst_port = flow.five_tuple.dst_port
        text_desc = f"ip.len: {packet_len}, ip.proto: {proto_val}, "
        text_desc += f"tcp.srcport: {src_port}, tcp.dstport: {dst_port}, "
        text_desc += f"flags: {packet.tcp_flags}"
        text_packets.append(text_desc)
    return " | ".join(text_packets)
```

## 边界条件与异常处理

流重组与双重截断机制在实现中包含多项边界条件检查与异常处理逻辑，确保在极端输入场景下仍能保持稳定运行。边界条件包括：空 pcap 文件、无效数据包、超长流、单包流等；异常处理涵盖：文件读取失败、五元组提取失败、内存溢出防护等。

### 空 pcap 与零流场景

当 pcap 文件不存在有效数据包（如空文件、全非 IP 包）时，`extract_flows` 方法返回空流列表。`process_pcap` 方法在主检测流程中检查流数量（`total_flows == 0`），若为零则直接返回完成状态，跳过后续 SVM 与 LLM 处理，避免无效计算。这一边界处理确保系统在无流量场景下快速响应，减少资源消耗。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L477-L506), [main.py](edge-agent/app/main.py#L477-L506)

### 无效数据包的过滤逻辑

`_get_five_tuple` 方法在五元组提取时执行有效性检查：若数据包不包含 IP 层（`packet.haslayer(IP)` 为 False），则返回 None 并在 `extract_flows` 流程中跳过该包。同理，`_get_packet_info` 方法在提取失败时捕获异常并返回 None，避免无效包导致的处理中断。这种"静默过滤"策略确保流重组流程在混杂流量场景下（如 ARP 包、ICMP 包、链路层帧）仍能提取有效 IP 流。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L164-L196), [flow_processor.py](edge-agent/app/flow_processor.py#L222-L224)

### 单包流的特殊处理

单包流（流仅包含一个数据包）在特征提取时可能产生标准差为0、持续时间为0等边界值。`extract_statistical_features` 方法通过条件判断处理这些边界：`std_packet_len = float(np.std(packet_sizes)) if n > 1 else 0.0`、`flow_duration = flow.duration if flow.duration > 0 else 0.001`。持续时间最小值设置为 0.001，避免包速率计算出现除零错误（`packet_rate = n / flow_duration`）。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L343-L456)

## 性能指标与资源消耗分析

双重截断机制的性能设计直接响应系统核心信仰中的工程指标红线：端到端检测延迟 < 5s、带宽压降率 > 70%。截断机制通过限定流数据规模，在物理层面控制计算复杂度与传输带宽，确保边缘容器在资源约束下稳定运行。

### 内存占用模型

流重组阶段的内存占用与活跃流数量成正比，公式为：`Memory = ActiveFlows × (PacketCount × PacketSize + FiveTupleSize)`。在默认截断参数下（包数量=10），单流内存占用约为 `10 × 256字节 + 200字节 ≈ 2.8KB`。若 pcap 文件包含 1000 个活跃流，内存占用峰值约为 2.8MB，远低于 2GB 物理红线。物理截断防线通过"跳过记录"策略，确保超规模流不会无限增长，将单流内存上限锁定在 `10 × 256字节`。

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L155-L158), [core-beliefs.md](docs/design-docs/core-beliefs.md#L19-L26)

### 处理延迟分析

流重组与双重截断的处理延迟主要由三部分构成：pcap 文件读取时间、五元组提取时间、流截断时间。读取时间与 pcap 文件大小成正比，通过 PcapReader 流式迭代避免一次性加载的 IO 峰值；五元组提取时间为单包处理延迟（约 0.1ms/包），1000 包 pcap 的提取时间约 100ms；截断时间为单流处理延迟（约 0.5ms/流），100 流的截断时间约 50ms。综合延迟在秒级范围内，为后续 SVM（< 1ms/流）与 LLM（< 100ms/流）预留充足的延迟预算。

Sources: [core-beliefs.md](docs/design-docs/core-beliefs.md#L54-L59), [main.py](edge-agent/app/main.py#L505-L512)

### 带宽压降效果

双重截断后的流数据通过 `build_event_package` 方法打包为 Event Package，传输至中心智能体。截断机制通过限定包数量与单包长度，将原始 pcap 的字节规模压缩至结构化元信息级别——原始 pcap 可能包含数千数据包与 MB 级 payload，截断后的流文本仅为数百字节的协议字段描述。根据核心信仰中的带宽压降红线，系统需实现 70% 以上的带宽压缩，截断机制是达成该目标的物理基础。

Sources: [main.py](edge-agent/app/main.py#L343-L376), [core-beliefs.md](docs/design-docs/core-beliefs.md#L59)

## 下一步学习路径

完成流重组与双重截断机制的学习后，建议继续探索以下相关主题以深入理解边缘检测流水线的完整架构：

- **[跨模态流量分词原理](9-kua-mo-tai-liu-liang-fen-ci-yuan-li)**：理解截断后的流数据如何转换为 LLM 可理解的 Token 序列，以及第三重 Token 长度截断的实现机制。

- **[32 维特征向量工程](15-32-wei-te-zheng-xiang-liang-gong-cheng)**：深入解析截断后的流数据如何提取为 SVM 模型的输入特征向量，包括基础统计、协议类型、TCP 行为、时间特征、端口特征、地址特征六大类别。

- **[SVM 模型训练与优化](16-svm-mo-xing-xun-lian-yu-you-hua)**：学习 SVM 模型如何基于截断后的流特征进行训练，以及模型参数与截断参数的匹配关系。

- **[结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji)**：理解 LLM 推理阶段的 JSON-only 结构化输出契约，以及截断后流文本如何构建符合契约的提示词。