本文档定义了探微系统在端云协作架构下的性能红线，聚焦于 **边缘侧检测延迟控制** 与 **端云数据传输带宽压降** 两大核心指标。系统采用分层漏斗过滤、双重截断保护、按需证据回拉三大策略，在保证检测精度前提下实现微秒级初筛与结构化情报传输。

## 延迟分层控制目标

系统将检测流程划分为五阶段流水线，每阶段设置独立的超时阈值与资源约束，确保整体检测链路在可控时间内完成。延迟控制采用 **漏斗式过滤架构**——SVM 初筛在微秒级丢弃 99% 正常流量，仅将可疑流量送入 LLM 精判阶段。

```mermaid
flowchart TB
    subgraph Stage1["阶段1: 流重组 (本地计算)"]
        A1[五元组提取] --> A2[流重组]
        A2 --> A3[双重截断]
    end
    
    subgraph Stage2["阶段2-3: SVM 初筛 (微秒级)"]
        B1[32维特征提取] --> B2[SVM推理]
        B2 --> B3{正常/异常?}
        B3 -->|正常 99%| B4[丢弃 - 零带宽开销]
        B3 -->|异常 1%| B5[送入精判链]
    end
    
    subgraph Stage3["阶段4-5: LLM 精判 (秒级)"]
        C1[跨模态分词] --> C2[Token截断 ≤690]
        C2 --> C3[vLLM推理]
        C3 --> C4[JSON契约解析]
        C4 --> C5[Guardrail纠偏]
    end
    
    subgraph Stage4["上报阶段"]
        D1[Incident聚合] --> D2[Event Package封装]
        D2 --> D3[上报Central]
    end
    
    Stage1 --> Stage2
    Stage2 --> Stage3
    Stage3 --> Stage4
```

### 各阶段超时阈值配置

| 阶段 | 服务调用 | 超时阈值 | 资源约束 | 说明 |
|------|---------|---------|---------|------|
| SVM 初筛 | `svm-filter-service:8001` | 5s | 内存 ≤300M | 微秒级推理，过滤 99% 正常流量 |
| LLM 分类 | `central-edge-model-service:8090` | 30s | GPU 4核/4GB | 结构化 JSON 契约输出 |
| Central 上报 | `central-agent:8003` | 5s | 内存 ≤512M | 仅传输 Event Package |
| Context 回拉 | Edge → Central | 10s | 按需触发 | 四级证据分层回拉 |

Sources: [docker-compose.yml](docker-compose.yml#L103-L110), [edge-agent/app/main.py](edge-agent/app/main.py#L112-L188)

### SVM 初筛的微秒级优势

SVM 过滤服务作为第一级漏斗，承担 **99% 正常流量的快速丢弃** 职责。其设计遵循以下原则：

- **零 GPU 依赖**：基于 scikit-learn 的线性 SVM，纯 CPU 推理
- **32 维特征向量**：从协议元信息提取统计特征，避免深度解析开销
- **内存约束 300M**：轻量化部署，适配边缘设备资源限制

服务启动时自动加载预训练模型，推理延迟实测在 **数百微秒级别**，远低于 LLM 推理的秒级延迟。

Sources: [svm-filter-service/app/main.py](svm-filter-service/app/main.py#L1-L200)

### LLM 推理的 Token 截断保护

为控制 LLM 推理延迟，系统在分词阶段实施严格的 Token 长度截断：

```python
MAX_TOKEN_LENGTH = 690  # Token 长度上限
```

截断策略采用启发式估算（十六进制数据约 2 字符/Token，英文文本约 4 字符/Token），在保留关键协议字段的前提下将提示词压缩至 690 Token 以内，确保 vLLM 推理在可控时间内完成。

Sources: [edge-agent/app/traffic_tokenizer.py](edge-agent/app/traffic_tokenizer.py#L50-L82)

## 双重截断带宽压降机制

系统在流重组阶段实施 **时间窗口截断** 与 **包数量截断** 双重保护，从源头压缩待处理数据规模。该机制与 SVM 初筛形成联动，确保进入 LLM 精判链的数据量被严格限制。

```mermaid
flowchart LR
    subgraph Input["原始流量输入"]
        R1[完整PCAP文件]
        R2[可能数百MB]
    end
    
    subgraph Truncation["双重截断"]
        T1[时间窗口截断<br/>≤60秒]
        T2[包数量截断<br/>≤10个包]
        T3[单包长度截断<br/>≤256字节]
    end
    
    subgraph Output["精判输入"]
        O1[结构化Token序列]
        O2[≤690 Token]
        O3[KB级数据量]
    end
    
    Input --> Truncation
    Truncation --> Output
    
    R2 -.->|压缩率 >99%| O3
```

### 截断参数配置表

| 参数名 | 默认值 | 可调范围 | 生效位置 | 压降效果 |
|--------|--------|---------|---------|---------|
| `MAX_TIME_WINDOW` | 60s | 1-120s | 流重组阶段 | 限制时间跨度 |
| `MAX_PACKET_COUNT` | 10 | 1-50 | 流重组阶段 | 限制包数量 |
| `MAX_TOKEN_LENGTH` | 690 | 100-2000 | 分词阶段 | 限制 Token 数 |
| `MAX_PACKET_LENGTH` | 256B | 64-1024B | 单包截断 | 限制单包长度 |

Sources: [edge-agent/app/flow_processor.py](edge-agent/app/flow_processor.py#L155-L156), [docs/design-docs/traffic-tokenization.md](docs/design-docs/traffic-tokenization.md#L10-L20)

### 带宽压降计算逻辑

系统在检测结果中实时计算带宽压降率，量化原始 PCAP 与结构化 JSON 输出之间的数据量差异：

```python
bandwidth_reduction = ((original_size_bytes - json_output_bytes) / original_size_bytes) * 100
metrics["bandwidth_saved_percent"] = rounded_reduction
```

典型场景下，原始 PCAP 文件为数 MB 至数百 MB，经双重截断与 SVM 过滤后，最终 Event Package 仅为 **KB 级别**，带宽压降率可达 **95% 以上**。

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L284-L305)

## 证据缓存与按需回拉策略

系统禁止默认传输原始 PCAP 或完整 Payload，采用 **Evidence Cache + Retrieval Handle** 机制实现证据的边缘侧缓存与中心侧按需回拉。

### 四级证据分层模型

| 证据级别 | 数据内容 | 典型大小 | 回拉场景 |
|---------|---------|---------|---------|
| `summary_plus` | 摘要 +威胁标签 | <1KB | 默认上报（Event Package） |
| `evidence_plus` | 摘要 +威胁详情 | 1-10KB | 中心复核请求 |
| `correlated_flows` | 关联流列表 | 10-100KB | 跨 Edge 关联分析 |
| `raw_window` | 原始数据窗口 | 100KB-1MB | 深度取证（需审批） |

```mermaid
flowchart TB
    subgraph Edge["边缘侧缓存"]
        E1[Evidence Cache<br/>TTL=900s]
        E2[Retrieval Handle<br/>元数据凭证]
    end
    
    subgraph Central["中心侧请求"]
        C1[案件复核触发]
        C2[跨Edge关联分析]
        C3[深度取证需求]
    end
    
    subgraph Transfer["按需传输"]
        T1[level=summary_plus<br/>默认上报]
        T2[level=evidence_plus<br/>复核回拉]
        T3[level=correlated_flows<br/>关联分析]
        T4[level=raw_window<br/>审批后回拉]
    end
    
    Edge --> Central
    Central --> Transfer
    Transfer --> Edge
```

### Retrieval Handle 结构定义

每个 Event Package 附带 Retrieval Handle，声明证据的可用级别与缓存时效：

```python
retrieval_handle = {
    "evidence_id": "evidence-{uuid}",
    "cache_ttl_seconds": 900,  # 默认15分钟
    "available_levels": ["summary_plus", "evidence_plus", "correlated_flows", "raw_window"],
    "max_raw_window_seconds": 60,
    "supports_correlated_flows": True
}
```

中心侧在案件复核或跨 Edge 关联分析时，通过 Edge Client 发起 Context Retrieval 请求，携带指定的 `level` 参数，边缘侧根据请求级别返回对应数据。

Sources: [edge-agent/app/evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L80), [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L30-L80)

## 端云传输契约约束

系统在架构层面定义了严格的端云数据传输白名单，确保带宽敏感数据（原始 PCAP、完整 Payload、十六进制包）不被默认传输。

### 端云传输 Allowlist

| 数据类型 | 允许传输 | 传输时机 | 带宽影响 |
|---------|---------|---------|---------|
| Event Package（结构化 JSON） | ✅ | 每次检测完成 | KB 级，可控 |
| Retrieval Handle（元数据凭证） | ✅ | 附带 Event Package | <100B |
| Correction Record（纠偏记录） | ✅ | 中心复核后 | KB 级 |
| Cross Edge Signals（关联信号） | ✅ | 全网分析触发 | KB 级 |
| Raw PCAP / Payload | ❌ | 禁止默认传输 | MB 级，禁止 |
| Complete Hex Dump | ❌ | 禁止默认传输 | 高带宽，禁止 |

### 端云传输 Denylist

架构文档明确禁止以下传输行为：

- `central-agent <- raw pcap/payload`：隐私与带宽红线
- `console -> svm-filter-service`：绕过边缘治理边界
- `central-agent` 自动触发全网分析：当前阶段仍要求手动触发

Sources: [docs/design-docs/architecture.md](docs/design-docs/architecture.md#L100-L150)

## 性能指标红线总结

| 指标类别 | 红线值 | 监控位置 | 越线处理 |
|---------|--------|---------|---------|
| SVM 推理延迟 | ≤5s 超时 | edge-agent → svm-filter | 返回 503，告警 |
| LLM 推理延迟 | ≤30s 超时 | edge-agent → model-service | 返回 503，降级 |
| Central 上报延迟 | ≤5s 超时 | edge-agent → central-agent | 失败告警，不阻断本地 |
| 带宽压降率 | ≥95% 默认 | metrics.bandwidth_saved_percent | 记录日志 |
| Evidence Cache TTL | ≥900s | retrieval_handle.cache_ttl_seconds | 过期自动清理 |
| Token 长度 | ≤690 | tokenizer 输出 | 自动截断 |

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L112-L188), [docker-compose.yml](docker-compose.yml#L200-L294)

## 配置参数调优建议

生产环境部署时，可根据实际网络规模与检测精度需求调整以下参数：

| 参数 | 调优方向 | 影响 | 推荐范围 |
|------|---------|------|---------|
| `MAX_TIME_WINDOW` | 增大 → 检测更全面 | 带宽↑ 延迟↑ | 30-90s |
| `MAX_PACKET_COUNT` | 增大 → 特征更完整 | Token↑ 延迟↑ | 5-20 |
| `MAX_TOKEN_LENGTH` | 增大 → LLM 输入更丰富 | 推理延迟↑ | 500-1000 |
| `EVIDENCE_CACHE_TTL_SECONDS` | 增大 → 证据保留更久 | 内存占用↑ | 600-1800s |
| `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | 增大 → 容忍更慢推理 | 阻塞风险↑ | 20-60s |

建议在压测环境下先验证参数调整对检测精度与延迟的影响，再部署至生产环境。

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L112-L188)

---

**延伸阅读**：
- [技术栈依赖约束](35-ji-zhu-zhan-yi-lai-yue-shu) — 容器资源限制与服务依赖拓扑
- [流重组与双重截断机制](8-liu-zhong-zu-yu-shuang-zhong-jie-duan-ji-zhi) — 五元组重组与截断保护详细实现
- [跨模态流量分词原理](9-kua-mo-tai-liu-liang-fen-ci-yuan-li) — Token 截断与提示词构建逻辑
- [证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi) — Retrieval Handle 与 Context Retrieval 流程