边缘检测链路测试聚焦于 Edge Agent 五阶段工作流的正确性验证，覆盖从 pcap 上传到威胁输出的完整数据通路。测试范围包括**流重组正确性**、**SVM 过滤精度**、**LLM 分类契约**、**守卫纠偏规则**、**事件聚合逻辑**以及**中心上报容错**，确保边缘智能体在离线推理场景下的稳定性和可信度。

## 测试架构与覆盖范围

边缘检测链路采用分层测试策略，从原子契约到端到端流水线逐层验证。

```mermaid
graph TB
    subgraph "单元测试层"
        A1[分类契约测试<br/>test_classification_contract.py]
        A2[守卫规则测试<br/>test_classification_guardrails.py]
        A3[事件聚合测试<br/>test_incident_aggregator.py]
        A4[分词器测试<br/>test_traffic_tokenizer.py]
        A5[模型客户端测试<br/>test_model_client.py]
    end

    subgraph "集成测试层"
        B1[证据缓存测试<br/>test_evidence_cache.py]
        B2[中心上报测试<br/>test_central_reporter.py]
        B3[报告映射测试<br/>test_report_mapper.py]
    end

    subgraph "端到端测试层"
        C1[流水线集成测试<br/>test_pipeline_reporting.py]
    end

    subgraph "被测组件"
        D1[FlowProcessor<br/>流重组引擎]
        D2[TrafficTokenizer<br/>跨模态分词]
        D3[SVM Filter<br/>初筛服务]
        D4[LLM Client<br/>分类推理]
        D5[Guardrail Engine<br/>纠偏规则]
        D6[Incident Aggregator<br/>事件聚合]
        D7[Evidence Cache<br/>证据缓存]
        D8[Central Reporter<br/>上报客户端]
    end

    A1 --> D4
    A2 --> D5
    A3 --> D6
    A4 --> D2
    A5 --> D4
    
    B1 --> D7
    B2 --> D8
    B3 --> D8
    
    C1 --> D1
    C1 --> D2
    C1 --> D4
    C1 --> D8

    style C1 fill:#f9f,stroke:#333,stroke-width:3px
    style D1 fill:#e1f5ff,stroke:#0277bd,stroke-width:2px
    style D2 fill:#e1f5ff,stroke:#0277bd,stroke-width:2px
    style D3 fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style D4 fill:#e8f5e9,stroke:#1b5e20,stroke-width:2px
    style D5 fill:#fce4ec,stroke:#880e4f,stroke-width:2px
    style D6 fill:#f3e5f5,stroke:#4a148c,stroke-width:2px
```

测试架构分为三层：**单元测试**验证核心算法和数据结构的契约，**集成测试**验证组件间协作和数据流转，**端到端测试**验证完整五阶段工作流的输出正确性。

Sources: [test_classification_contract.py](edge-agent/tests/test_classification_contract.py#L1-L192), [test_pipeline_reporting.py](edge-agent/tests/test_pipeline_reporting.py#L1-L399)

## 五阶段工作流测试场景

### 流重组阶段测试

流重组阶段的测试重点验证 **五元组提取准确性**和**双重截断机制正确性**，确保原始网络包被正确分组为流对象。测试通过构造特定数据包序列，验证时间窗口截断、包数截断以及五元组匹配逻辑。

流重组测试的边界条件包括：
- 空输入处理：验证无有效包时返回空流列表
- 单流单包：验证最小粒度流的完整性
- 多流混合：验证不同五元组流量被正确分离
- 截断触发：验证时间窗口和包数截断分别生效

Sources: [flow_processor.py](edge-agent/app/flow_processor.py#L1-L100)

### SVM 初筛阶段测试

SVM 初筛测试验证 **32 维特征向量工程**的正确性和**异常判定阈值**的稳定性。虽然 SVM 模型本身在独立服务中运行，Edge Agent 通过 HTTP 调用进行预测，测试重点验证特征提取的完整性和服务调用的容错机制。

| 测试维度 | 验证点 | 预期行为 |
|---------|--------|----------|
| 特征提取完整性 | 32 维向量无缺失值 | 所有统计字段均为有效数值 |
| 归一化正确性 | StandardScaler 应用 | 输入特征经过缩放后传入模型 |
| 服务超时容错 | SVM 服务不可达 | 返回默认判定值，不阻塞流水线 |
| 置信度范围 | 模型输出值域检查 | confidence 在 [0, 1] 区间 |

Sources: [main.py](edge-agent/app/main.py#L470-L509), [svm-filter-service main.py](svm-filter-service/app/main.py#L1-L100)

### LLM 分类推理契约测试

LLM 分类推理契约测试是 **边缘检测链路的核心质量保障**，验证模型输出的结构化 JSON 是否符合预期格式、标签白名单是否强制执行、解析失败是否降级为 Suspicious 标签。

契约测试的核心验证规则：

```mermaid
flowchart TD
    A[LLM 原始响应] --> B{JSON 解析成功?}
    B -->|否| C[降级为 Suspicious<br/>parse_status: parse_failed<br/>guardrail_candidate: true]
    B -->|是| D{标签在白名单?}
    D -->|否| E[降级为 Suspicious<br/>parse_status: invalid_label<br/>guardrail_candidate: true]
    D -->|是| F{标签为 Normal?}
    F -->|是| G[保留 Normal<br/>guardrail_candidate: true<br/>进入守卫规则检查]
    F -->|否| H[保留原标签<br/>guardrail_candidate: false]
    
    style C fill:#ffcdd2,stroke:#c62828
    style E fill:#ffcdd2,stroke:#c62828
    style G fill:#fff9c4,stroke:#f57f17
    style H fill:#c8e6c9,stroke:#2e7d32
```

契约测试强制执行以下规则：
1. **JSON 格式刚性约束**：模型必须返回可解析的 JSON，否则降级为 Suspicious
2. **标签白名单机制**：仅允许 `Normal`、`Suspicious`、`Scan`、`Exploit`、`DDoS`、`C2`、`Botnet`、`Malware` 八种标签
3. **置信度缺失容忍**：confidence 字段可选，缺失时不触发降级
4. **原始响应保留**：raw_response 字段保留前 300 字符用于调试

Sources: [test_classification_contract.py](edge-agent/tests/test_classification_contract.py#L31-L107)

### 守卫纠偏规则引擎测试

守卫纠偏规则引擎测试验证 **规则优先级执行顺序**和**非破坏性覆盖机制**。守卫规则在 LLM 分类结果之上叠加上下文逻辑，修正低置信度的误判。

| 规则优先级 | 规则名称 | 触发条件 | 纠偏行为 |
|-----------|---------|----------|----------|
| 1 (最高) | SMB 利用特征规则 | dst_port=445 + packet_count≥3 + SVM 异常 + LLM Normal | Normal → Suspicious |
| 2 | 高置信度 Normal 保护 | LLM Normal 置信度 ≥ 0.9 | 保持 Normal，跳过后续规则 |
| 3 | SVM 强对立规则 | SVM 置信度 ≥ 0.9 + LLM Normal 置信度低 | Normal → Suspicious |
| 4 | 非候选跳过规则 | guardrail_candidate = false | 跳过所有规则检查 |

守卫规则的关键特性：
- **非破坏性覆盖**：`apply_guardrails()` 返回新字典，不修改输入 classification
- **字段缺失容错**：five_tuple 或 flow_metadata 缺失时不崩溃，跳过相关规则
- **可解释性保留**：final_reason 字段记录触发规则名称

Sources: [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L11-L218)

### 事件聚合逻辑测试

事件聚合测试验证 **同类威胁归一化**和**风险等级推导**。聚合逻辑将多条威胁流合并为单一事件，避免告警风暴。

聚合测试的核心验证点：

```mermaid
graph LR
    A[Threat 流列表] --> B{相同标签 + 相同目标?}
    B -->|是| C[合并为单一 Incident<br/>supporting_threat_count++]
    B -->|否| D[创建独立 Incident]
    
    C --> E{标签类型?}
    E -->|Exploit/Malware/C2| F[risk_level: high]
    E -->|Suspicious/Scan/DDoS<br/>且 count≥2| G[risk_level: medium]
    E -->|Normal 或单次检测| H[risk_level: low]
    
    D --> E
    
    style C fill:#e1f5ff
    style F fill:#ffcdd2,stroke:#c62828
    style G fill:#fff9c4,stroke:#f57f17
    style H fill:#c8e6c9,stroke:#2e7d32
```

聚合分组键为 `(final_label, dst_ip, dst_port)` 三元组，相同键的威胁流共享同一 incident_id。聚合结果按 `supporting_threat_count` 降序排列，高频事件优先展示。

Sources: [test_incident_aggregator.py](edge-agent/tests/test_incident_aggregator.py#L14-L230)

## 端到端流水线集成测试

### 零流处理路径

零流处理路径测试验证 **空 pcap 或无有效流场景**下的优雅降级。当流重组阶段返回空列表时，流水线应跳过 SVM 和 LLM 阶段，直接生成空结果并上报中心。

零流路径的关键断言：
- `task.status = COMPLETED`，progress = 100
- `threats` 列表为空
- `statistics.total_flows = 0`
- 中心上报状态为 `stored`（非 skipped）

Sources: [test_pipeline_reporting.py](edge-agent/tests/test_pipeline_reporting.py#L37-L80)

### 中心上报容错测试

中心上报容错测试验证 **网络故障不影响本地检测完成状态**。当 central_reporter 上报失败时，task 状态仍为 COMPLETED，失败信息被记录在 `meta.central_reporting` 字段中。

| 上报场景 | 返回状态 | 对流水线影响 |
|---------|---------|-------------|
| 成功上报 (201) | `stored` | 无影响，记录 event_id 和 case_id |
| 重复上报 (409) | `conflict` | 无影响，幂等处理 |
| 网络超时/连接失败 | `failed` | 无影响，记录错误码和消息 |
| 中心服务不可达 | `failed` | 无影响，本地检测结果完整 |

容错机制的核心原则：**中心上报失败不阻塞边缘检测流程**，确保边缘智能体具备离线运行能力。

Sources: [test_pipeline_reporting.py](edge-agent/tests/test_pipeline_reporting.py#L82-L152), [test_central_reporter.py](edge-agent/tests/test_central_reporter.py#L13-L198)

### 证据缓存级别测试

证据缓存测试验证 **多级别证据检索**的访问控制和 **TTL 过期清理**机制。证据缓存支持三种检索级别：`summary_plus`、`correlated_flows`、`full`，不同级别返回不同敏感度数据。

| 缓存级别 | 返回字段 | 敏感度控制 |
|---------|---------|-----------|
| summary_plus | summary + evidence + event_id | 排除 raw_window（原始窗口数据） |
| correlated_flows | summary + evidence + correlated_flows | 包含关联流信息，排除原始窗口 |
| full | 所有字段 | 包含 raw_window，仅用于调试 |

缓存测试的关键场景：
- **TTL 过期检测**：通过 mock 时间源验证过期条目不可访问
- **自动清理**：put 操作触发过期条目扫描清理
- **非法级别拒绝**：请求未知级别抛出 ValueError

Sources: [test_evidence_cache.py](edge-agent/tests/test_evidence_cache.py#L12-L104)

## 测试执行与验证方法

### 单元测试执行

边缘检测链路测试使用 **pytest 框架**，所有测试文件位于 `edge-agent/tests/` 目录。单元测试通过 mock 外部依赖（SVM 服务、LLM 服务、中心服务）实现隔离测试。

```bash
# 执行所有边缘测试
cd edge-agent
pytest tests/ -v

# 执行单个测试文件
pytest tests/test_classification_contract.py -v

# 执行特定测试用例
pytest tests/test_classification_guardrails.py::ApplyGuardrailsTests::test_guardrails_override_normal_for_smb_exploit_like_flow -v

# 生成覆盖率报告
pytest tests/ --cov=app --cov-report=html
```

测试执行前置条件：
- Python 3.11+ 环境
- 依赖包安装：`pip install -r requirements.txt`
- 测试依赖安装：`pip install pytest pytest-asyncio pytest-cov httpx`

Sources: [edge-agent/tests/](edge-agent/tests/)

### 演示样本验证

除自动化测试外，系统提供 **演示样本库**用于手动验证完整检测链路。演示样本位于 `data/demo-samples/` 目录，覆盖典型威胁场景。

| 样本文件 | 威胁类型 | 预期检测标签 | 验证重点 |
|---------|---------|-------------|---------|
| 永恒之蓝.pcapng | SMB 漏洞利用 | Suspicious 或 Exploit | 守卫规则触发（dst_port=445） |
| dns-tunnel.pcapng | DNS 隧道 | C2 或 Suspicious | DNS 协议特征识别 |

演示验证命令：

```bash
# 单 Edge 定向检测
curl -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge2","broadcast_enabled":false}'

# 验证 incident-first 结果
curl http://localhost:8003/api/v1/edges/edge1/reports/latest
```

演示验证的核心断言：
- 首屏主结论 **不应该是 Normal**
- incident 风险等级应为 **high** 或 **medium**
- guardrail_adjusted 字段应为 true（若触发纠偏）

Sources: [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L1-L99)

### 故障注入测试

故障注入测试验证 **服务降级路径**的正确性。通过 mock 服务异常场景，确保边缘智能体在网络分区或上游服务不可用时仍能完成检测流程。

| 故障场景 | 注入方式 | 预期行为 |
|---------|---------|---------|
| SVM 服务超时 | `httpx.TimeoutException` | 使用默认预测值，继续流水线 |
| LLM 服务连接失败 | `httpx.ConnectError` | 抛出 ModelServiceError，task 状态为 FAILED |
| LLM 返回非 JSON | Mock 无效响应 | 降级为 Suspicious 标签 |
| 中心服务 500 错误 | Mock HTTP 500 | 本地检测完成，上报状态为 failed |

故障注入测试通过 `unittest.mock.patch` 或 `httpx.MockTransport` 实现网络层 mock。

Sources: [test_model_client.py](edge-agent/tests/test_model_client.py#L39-L230)

## 测试数据契约与安全红线

### 报告映射安全测试

报告映射测试验证 **数据安全红线**：Edge Agent 上报中心的数据必须排除敏感载荷。测试通过扫描生成的报告字典，确保不存在以下禁止字段：

- **禁止字段列表**：pcap、payload、rawpacket、rawbytes 等原始数据字段
- **大小写不敏感检测**：normalized 字段名匹配（去除非字母数字字符）
- **递归嵌套扫描**：遍历字典和列表的所有层级

安全测试的核心断言：

```python
FORBIDDEN_FIELDS = {
    "pcap", "pcapbase64", "pcapbytes", "pcapfile", "rawpcap",
    "payload", "payloadbase64", "payloadbytes", "payloadhex",
    "rawpayload", "rawpacket", "rawpackets", "rawbytes",
    "flowtext", "packetbytes", "packethex", "applicationpayload",
    "fulll7content"
}

def test_build_edge_report_payload_excludes_pcap():
    # ... 构造包含原始数据的 result ...
    payload = build_edge_report_payload(result, edge_id="edge1")
    # 递归扫描确保无禁止字段
    _assert_no_forbidden_fields(payload)
```

Sources: [test_report_mapper.py](edge-agent/tests/test_report_mapper.py#L12-L44)

### JSON 输出大小测试

JSON 输出大小测试验证 **带宽优化目标**的达成。Edge Agent 的检测结果 JSON 应显著小于原始 pcap 文件，测试通过计算 `json_output_size_bytes` 字段验证压缩率。

测试断言示例：

```python
# 验证 JSON 输出小于原始 pcap
assert task.result["metrics"]["json_output_size_bytes"] < task.pcap_size

# 验证带宽节省率计算正确
assert task.result["metrics"]["bandwidth_saved_percent"] > 0
assert task.result["metrics"]["bandwidth_saved_percent"] == (
    1 - task.result["metrics"]["json_output_size_bytes"] / task.pcap_size
) * 100
```

Sources: [test_pipeline_reporting.py](edge-agent/tests/test_pipeline_reporting.py#L70-L78)

## 持续集成与质量门禁

### 测试覆盖率目标

边缘检测链路测试的覆盖率目标按组件重要性分层设置：

| 组件类型 | 行覆盖率目标 | 分支覆盖率目标 | 优先级 |
|---------|------------|--------------|--------|
| 分类契约解析 | 100% | 100% | P0 |
| 守卫规则引擎 | 95% | 90% | P0 |
| 事件聚合器 | 95% | 90% | P0 |
| 模型客户端 | 90% | 85% | P1 |
| 流水线主流程 | 85% | 80% | P1 |
| 证据缓存 | 90% | 85% | P2 |

覆盖率门禁通过 `pytest-cov` 插件实现，CI 流水线中执行 `pytest tests/ --cov=app --cov-fail-under=85` 命令强制执行。

### 回归测试关键路径

每次代码提交触发以下关键路径的回归测试：

```mermaid
graph LR
    A[代码提交] --> B[单元测试套件]
    B --> C{覆盖率达标?}
    C -->|否| D[阻止合并]
    C -->|是| E[契约测试]
    E --> F{JSON 契约有效?}
    F -->|否| D
    F -->|是| G[集成测试]
    G --> H{流水线完整?}
    H -->|否| D
    H -->|是| I[允许合并]
    
    style D fill:#ffcdd2,stroke:#c62828
    style I fill:#c8e6c9,stroke:#2e7d32
```

回归测试的核心断言：
1. **契约稳定性**：所有 `test_classification_contract.py` 用例通过
2. **守卫规则不变性**：`test_classification_guardrails.py` 中的规则优先级不被打破
3. **流水线完整性**：`test_pipeline_reporting.py` 中的零流、正常流、异常流路径全部通过

## 下一步学习

完成边缘检测链路测试后，建议继续学习：

- **[中心研判闭环测试](37-zhong-xin-yan-pan-bi-huan-ce-shi)**：验证 Central Agent 对 Edge 上报数据的分析闭环
- **[端云协作契约测试](38-duan-yun-xie-zuo-qi-yue-ce-shi)**：验证 Edge-Central 之间的 Event Package 结构契约
- **[五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu)**：深入理解测试背后的架构设计
- **[守卫纠偏规则引擎](18-shou-wei-jiu-pian-gui-ze-yin-qing)**：学习守卫规则的完整规则集和执行逻辑