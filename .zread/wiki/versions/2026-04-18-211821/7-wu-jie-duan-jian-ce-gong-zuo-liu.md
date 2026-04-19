边缘智能体的核心检测引擎采用分层过滤架构，将原始流量包递进转化为结构化威胁情报。该工作流在保证检测精度的前提下，通过**双重截断机制**和**SVM 初筛**实现带宽压降，确保边缘节点的资源约束下仍能高效运行。

## 架构概览

五阶段检测工作流实现了从原始 pcap 文件到结构化威胁事件的完整处理链路。每个阶段都有明确的输入输出边界，通过异步任务状态机实现可追踪的处理进度。

```mermaid
flowchart TB
    subgraph Stage1[阶段一：流重组]
        A[原始 pcap 文件] --> B[五元组提取]
        B --> C[双向流归并]
        C --> D[时间窗口截断]
    end
    
    subgraph Stage2[阶段二：SVM 初筛]
        D --> E[32维特征提取]
        E --> F{SVM 分类}
        F -->|正常| G[丢弃流量]
        F -->|异常| H[标记可疑流]
    end
    
    subgraph Stage3[阶段三：跨模态分词]
        H --> I[流量文本化]
        I --> J[Token 长度截断]
        J --> K[JSON 契约构建]
    end
    
    subgraph Stage4[阶段四：LLM 推理]
        K --> L[vLLM 分类服务]
        L --> M[JSON 解析]
        M --> N[守卫纠偏]
    end
    
    subgraph Stage5[阶段五：结果聚合]
        N --> O[事件聚合]
        O --> P[威胁标签化]
        P --> Q[中心上报]
    end
    
    G -.->|带宽压降| R[统计计数]
    Q --> S[结构化事件包]
```

**Sources**: [main.py](edge-agent/app/main.py#L440-L710)

---

## 阶段一：五元组流重组

### 流提取与归并逻辑

流重组是整个工作流的起点，负责将离散的网络数据包重组为有意义的会话流。核心实现基于五元组标准化算法：

| 五元组字段 | 提取来源 | 标准化规则 |
|-----------|---------|-----------|
| src_ip | IP 层 | 保持原值 |
| dst_ip | IP 层 | 保持原值 |
| src_port | TCP/UDP 层 | 保持原值 |
| dst_port | TCP/UDP 层 | 保持原值 |
| protocol | IP 协议号 | TCP/UDP/其他 |

**双向流归并策略**：为确保同一会话的双向流量被合并处理，系统采用端点字典序比较算法。将 `(src_ip, src_port)` 与 `(dst_ip, dst_port)` 进行字典序比较，较小的组合始终作为源端点，从而实现双向流的统一标识。

```python
def _normalize_five_tuple(self, five_tuple: FiveTuple) -> FiveTuple:
    """
    标准化五元组，确保双向流归并到同一会话
    规则：将较小的 IP:Port 组合放在前面
    """
    endpoint1 = (five_tuple.src_ip, five_tuple.src_port)
    endpoint2 = (five_tuple.dst_ip, five_tuple.dst_port)
    
    if endpoint1 > endpoint2:
        return FiveTuple(
            src_ip=five_tuple.dst_ip,
            dst_ip=five_tuple.src_ip,
            src_port=five_tuple.dst_port,
            dst_port=five_tuple.src_port,
            protocol=five_tuple.protocol
        )
    return five_tuple
```

**Sources**: [flow_processor.py](edge-agent/app/flow_processor.py#L164-L242)

### 双重截断机制

为防止 OOM（内存溢出）和限制推理延迟，系统实施了**物理截断**与**逻辑截断**双重防线：

**物理截断（在流重组阶段）**：
- 时间窗口约束：`MAX_TIME_WINDOW` 秒（默认 60 秒）
- 包数量约束：`MAX_PACKET_COUNT` 个包（默认 10 个）
- 流式读取 pcap 文件，避免全量加载

**逻辑截断（在分词阶段）**：
- Token 长度约束：`MAX_TOKEN_LENGTH` 个 token（默认 690）
- 保留指令部分，按比例截断数据部分

```python
# 物理截断防线：包数达标或时间超窗口直接跳过记录
if flow.packet_count >= self.max_packet_count:
    continue
if flow.packet_count > 0 and (packet_info.timestamp - flow.start_time) > self.max_time_window:
    continue
```

这种双重机制确保了即使在极端流量场景下，边缘节点也不会因单个异常流消耗过多资源。

**Sources**: [flow_processor.py](edge-agent/app/flow_processor.py#L281-L332), [main.py](edge-agent/app/main.py#L112-L114)

---

## 阶段二：SVM 初筛过滤

### 32 维特征向量工程

SVM 服务接收每个流的 32 维统计特征向量，进行快速二元分类。特征向量涵盖六大维度：

| 特征类别 | 维度范围 | 关键特征示例 |
|---------|---------|------------|
| 基础统计 | 0-7 | `avg_packet_len`, `std_packet_len`, `total_bytes` |
| 协议类型 | 8-11 | `ip_proto`, `tcp_ratio`, `udp_ratio` |
| TCP 行为 | 12-19 | `syn_count`, `ack_count`, `rst_count`, `window_size` |
| 时间特征 | 20-23 | `total_duration`, `packet_rate`, `inter_arrival` |
| 端口特征 | 24-27 | `dst_port_entropy`, `well_known_port_ratio` |
| 地址特征 | 28-31 | `internal_ip_ratio`, `df_flag_ratio` |

特征提取代码展示了从原始数据包到数值向量的完整转换过程：

```python
features = {
    # A. 基础统计特征
    "avg_packet_len": float(np.mean(packet_sizes)),
    "std_packet_len": float(np.std(packet_sizes)),
    # B. 协议类型特征
    "ip_proto": float(ip_proto),
    "tcp_ratio": float(is_tcp),
    # C. TCP 行为特征
    "syn_count": flag_syn,
    "rst_count": flag_rst,
    # D. 时间特征
    "packet_rate": n / flow_duration,
    # E. 端口特征
    "well_known_port_ratio": 1.0 if dst_port <= 1023 else 0.0,
    # F. 地址特征
    "internal_ip_ratio": float(is_internal_ip(dst_ip)),
}
```

**Sources**: [flow_processor.py](edge-agent/app/flow_processor.py#L334-L471)

### SVM 服务调用与过滤决策

SVM 服务返回二元判断结果：
- `prediction = 0`：正常流量，**立即丢弃**，不进入后续阶段
- `prediction = 1`：可疑流量，进入 LLM 深度分析

```python
svm_result = await call_svm_service(features)

if svm_result.get("prediction", 0) == 1:  # 异常
    anomaly_flows.append({
        "flow": flow,
        "flow_text": flow_text,
        "svm_confidence": svm_result.get("confidence", 0.5)
    })
else:
    normal_count += 1  # 正常流量被丢弃
```

**带宽压降效果**：SVM 初筛的过滤率直接决定了带宽节省比例。系统会计算 `svm_filter_rate` 并记录到结果统计中：

```python
svm_filter_rate = (normal_count / total_flows * 100) if total_flows > 0 else 0.0
```

**Sources**: [main.py](edge-agent/app/main.py#L518-L547)

---

## 阶段三：跨模态分词

### 流量文本化表示

Tokenization 模块负责将网络流量转换为 LLM 可理解的文本格式。设计原则包括：
1. **轻量级实现**：不依赖 PyTorch/Transformers 等重型框架
2. **领域适配**：遵循 TrafficLLM 的文本表示规范
3. **长度约束**：确保 Token 数量不超过模型上下文窗口

```python
def flow_to_text(self, flow: Flow) -> str:
    """按照 TrafficLLM 可理解的领域规范格式进行跨模态指代文本拼接"""
    text_packets = []
    for packet in flow.packets[:self.max_packet_count]:
        text_desc = f"ip.len: {packet_len}, ip.proto: {proto_val}, "
        text_desc += f"tcp.srcport: {src_port}, tcp.dstport: {dst_port}, flags: {tcp_flags}"
        text_packets.append(text_desc)
    return " | ".join(text_packets)
```

**Sources**: [traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L51-L191), [flow_processor.py](edge-agent/app/flow_processor.py#L473-L487)

### JSON 契约提示词构建

为确保 LLM 输出的结构化和可解析性，系统采用严格的 JSON 契约约束：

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

**标签白名单机制**：系统定义了严格的标签白名单，任何不在白名单中的标签都会被降级为 `Suspicious`：

```python
ALLOWED_LABELS: frozenset[str] = frozenset(
    {"Malware", "Exploit", "C2", "Scan", "DDoS", "Suspicious", "Normal"}
)
```

**Sources**: [classification_contract.py](edge-agent/app/classification_contract.py#L22-L96)

---

## 阶段四：LLM 结构化推理

### 模型服务交互

LLM 推理通过 OpenAI 兼容协议调用共享分类模型服务：

```python
async def classify(self, *, system_prompt: str, user_prompt: str, 
                   adapter_name: str, max_tokens: int) -> str:
    payload = {
        "model": adapter_name or self.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,  # 低温度保证输出稳定性
        "max_tokens": max_tokens,
    }
    response = await client.post(f"{base_url}/v1/chat/completions", ...)
    return self._extract_content(response.json())
```

**Sources**: [classification_model_client.py](edge-agent/app/classification_model_client.py#L37-L94)

### 守卫纠偏规则引擎

Guardrail 层是一个保守的覆盖机制，用于在 LLM 判断可能存在风险时进行干预。当前实现的规则包括：

| 规则 | 触发条件 | 覆盖动作 |
|------|---------|---------|
| SMB 漏洞模式 | `dst_port=445` + 包数≥3 + SVM 异常 + LLM Normal | → Suspicious |
| 端口扫描模式 | `evidence_signals` 含 scan 关键词 + LLM Normal | → Suspicious |
| SVM 高置信冲突 | SVM 置信度≥0.9 + LLM Normal (低置信) | → Suspicious |

```python
def apply_guardrails(*, flow: dict, classification: dict, 
                     svm_confidence: float | None = None) -> dict:
    """保守覆盖层：防止高风险流量被误判为 Normal"""
    # 只检查被契约层标记的候选项
    if not classification.get("guardrail_candidate", False):
        return classification
    
    # Rule 1: SMB 漏洞模式
    if dst_port == 445 and packet_count >= 3 and llm_raw_label == "Normal":
        if (svm_confidence or 0) >= 0.7:
            return {
                **classification,
                "final_label": "Suspicious",
                "guardrail_adjusted": True,
                "final_reason": "overruled_by_guardrail: smb_exploit_pattern"
            }
```

**Sources**: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L18-L97)

---

## 阶段五：事件聚合与结果上报

### 威胁聚合逻辑

事件聚合器将多个相关威胁流压缩为更精简的事件报告，聚合键为 `(final_label, dst_ip, dst_port)`：

```python
def aggregate_incidents(threats: list[dict]) -> list[dict]:
    """将相关威胁聚合为事件"""
    buckets: dict[tuple[str, str, int], list[dict]] = {}
    
    for threat in threats:
        bucket_key = (label, dst_ip, dst_port)
        buckets.setdefault(bucket_key, []).append(threat)
    
    incidents = []
    for (label, dst_ip, dst_port), grouped in buckets.items():
        incidents.append({
            "incident_id": f"incident-{hash[:8]}",
            "headline": f"{label} activity toward {dst_ip}:{dst_port}",
            "risk_level": _derive_risk_level(label, len(grouped)),
            "supporting_threat_count": len(grouped),
            "supporting_threat_ids": [t["id"] for t in grouped],
            "top_evidence_signals": sorted(all_signals)[:5],
        })
    
    return sorted(incidents, key=lambda x: x["supporting_threat_count"], reverse=True)
```

**风险等级推导规则**：
- `high`：标签为 Exploit/Malware/C2，或关联威胁数≥5
- `medium`：标签为 Suspicious/Scan/DDoS，或关联威胁数≥2
- `low`：其他情况

**Sources**: [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L15-L111)

### 中心上报与证据缓存

检测结果通过两个通道上报至中心智能体：

1. **Edge Report**：完整的威胁情报包，包含所有威胁详情
2. **Event Package**：结构化事件包，支持多级证据粒度回拉

```python
event_package = build_event_package(
    result,
    edge_id=EDGE_ID,
    event_id=event_id,
    available_levels=["summary_plus", "evidence_plus", "correlated_flows", "raw_window"]
)

# 证据缓存，支持中心 Agent 按需回拉
evidence_cache.put(
    event_id=event_id,
    evidence_id=evidence_id,
    summary=summary,
    evidence=evidence,
    correlated_flows=correlated_flows,
    raw_window=raw_window,
)
```

**Sources**: [main.py](edge-agent/app/main.py#L308-L438), [report_mapper.py](edge-agent/app/report_mapper.py#L50-L228)

---

## 任务状态机与 API 契约

### 任务阶段枚举

检测任务的生命周期通过 `TaskStage` 枚举追踪：

| 阶段 | 状态值 | 进度范围 | 描述 |
|------|-------|---------|------|
| PENDING | pending | 0% | 任务已创建，等待处理 |
| FLOW_RECONSTRUCTION | flow_reconstruction | 10% | 流重组进行中 |
| SVM_FILTERING | svm_filtering | 30%-60% | SVM 初筛进行中 |
| LLM_INFERENCE | llm_inference | 65%-90% | LLM 推理进行中 |
| COMPLETED | completed | 100% | 检测完成 |
| FAILED | failed | 0% | 检测失败 |

**Sources**: [main.py](edge-agent/app/main.py#L129-L136)

### API 端点规范

| 端点 | 方法 | 功能 | 返回 |
|------|-----|------|------|
| `/api/detect` | POST | 上传 pcap 启动检测 | `{task_id}` |
| `/api/status/{task_id}` | GET | 查询任务状态 | `TaskStatus` |
| `/api/result/{task_id}` | GET | 获取检测结果 | 完整 JSON 结果 |
| `/health` | GET | 健康检查 | 服务状态 |

**异步处理模式**：检测任务在后台执行，客户端通过轮询 `/api/status/{task_id}` 获取处理进度，完成后通过 `/api/result/{task_id}` 获取完整结果。

**Sources**: [main.py](edge-agent/app/main.py#L717-L798)

---

## 性能约束与配置参数

关键配置参数及其默认值：

| 参数 | 默认值 | 作用 |
|------|-------|------|
| `MAX_TIME_WINDOW` | 60s | 单流最大时间窗口 |
| `MAX_PACKET_COUNT` | 10 | 单流最大包数量 |
| `MAX_TOKEN_LENGTH` | 690 | Token 序列最大长度 |
| `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | 30s | LLM 请求超时 |
| `EVIDENCE_CACHE_TTL_SECONDS` | 900s | 证据缓存有效期 |

这些参数共同决定了系统的资源消耗上限和处理延迟边界。

**Sources**: [main.py](edge-agent/app/main.py#L100-L119)

---

## 延伸阅读

- 了解流重组的详细算法，参见 [流重组与双重截断机制](8-liu-zhong-zu-yu-shuang-zhong-jie-duan-ji-zhi)
- 深入理解跨模态分词原理，参见 [跨模态流量分词原理](9-kua-mo-tai-liu-liang-fen-ci-yuan-li)
- 探索 32 维特征的工程细节，参见 [32 维特征向量工程](15-32-wei-te-zheng-xiang-liang-gong-cheng)
- 了解守卫纠偏的完整规则，参见 [守卫纠偏规则引擎](18-shou-wei-jiu-pian-gui-ze-yin-qing)