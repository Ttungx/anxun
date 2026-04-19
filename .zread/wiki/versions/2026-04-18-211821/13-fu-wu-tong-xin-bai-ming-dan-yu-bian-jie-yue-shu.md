本章节深入解析探微系统的服务通信拓扑与安全边界约束机制。系统采用**显式白名单策略**与**字段级黑名单防护**的双层防御架构，确保跨服务通信的可靠性、可审计性与数据安全隔离。核心设计理念源于"最小权限原则"——每个服务仅能访问预设的上下游端点，所有上报数据必须经过结构化契约校验，原始流量数据严禁上传至云侧。

## 服务通信拓扑白名单

系统采用 Docker Compose 编排的**固定网络拓扑**，所有服务部署于隔离的内部网络 `tanwei-internal`，服务间通信通过环境变量硬编码的 URL 实现，无动态服务发现机制，彻底规避服务伪装与地址劫持风险。

```mermaid
graph LR
    subgraph tanwei-internal["内部隔离网络 (tanwei-internal)"]
        SVM["SVM 过滤服务<br/>:8001"]
        MODEL["分类模型服务<br/>:8090"]
        EDGE1["Edge-Agent 1<br/>:8002"]
        EDGE2["Edge-Agent 2<br/>:8004"]
        EDGE3["Edge-Agent 3<br/>:8005"]
        CENTRAL["Central-Agent<br/>:8003"]
        CONSOLE["Console<br/>:3000"]
    end
    
    SVM -->|"白名单: SVM_SERVICE_URL"| EDGE1
    MODEL -->|"白名单: CLASSIFICATION_MODEL_BASE_URL"| EDGE1
    EDGE1 -->|"白名单: CENTRAL_AGENT_URL"| CENTRAL
    CONSOLE -->|"白名单: EDGE_AGENT_URL"| EDGE1
    CONSOLE -->|"白名单: CENTRAL_AGENT_URL"| CENTRAL
    
    SVM -.->|"共享服务"| EDGE2
    MODEL -.->|"共享服务"| EDGE2
    SVM -.->|"共享服务"| EDGE3
    MODEL -.->|"共享服务"| EDGE3
    EDGE2 -.->|"白名单"| CENTRAL
    EDGE3 -.->|"白名单"| CENTRAL
    
    style SVM fill:#f9f,stroke:#333,stroke-width:2px
    style MODEL fill:#9ff,stroke:#333,stroke-width:2px
    style EDGE1 fill:#ff9,stroke:#333,stroke-width:3px
    style CENTRAL fill:#99f,stroke:#333,stroke-width:3px
```

**环境变量白名单约束表**展示了各服务的固定通信端点配置，所有 URL 采用 Docker 内部 DNS 解析，确保服务发现不可被外部篡改：

| 服务名称 | 环境变量 | 固定 URL | 通信目标 | 网络层级 |
|---------|---------|---------|---------|---------|
| edge-agent | `SVM_SERVICE_URL` | `http://svm-filter-service:8001` | SVM 过滤服务 | Edge → 模型服务 |
| edge-agent | `CLASSIFICATION_MODEL_BASE_URL` | `http://central-edge-model-service:8090` | LLM 分类服务 | Edge → 模型服务 |
| edge-agent | `CENTRAL_AGENT_URL` | `http://central-agent:8003` | 中心智能体 | Edge → 云侧 |
| console | `EDGE_AGENT_URL` | `http://edge-agent:8002` | 边缘智能体 | Console → Edge |
| console | `CENTRAL_AGENT_URL` | `http://central-agent:8003` | 中心智能体 | Console → 云侧 |
| central-agent | `EDGE_CONTEXT_URL_MAP` | JSON 映射字典 | 多 Edge 回拉 | 云侧 → Edge |

**多 Edge 协同白名单机制**通过 `EDGE_CONTEXT_URL_MAP` 实现，该环境变量需显式配置为 JSON 映射字典，格式为 `{"edge1": "http://edge-agent:8002", "edge2": "http://edge-agent-edge2:8002"}`，未配置的 edge_id 将被请求拦截层拒绝。配置示例已集成于系统 README 文档，生产环境需在启动前通过 `.env` 文件注入。

Sources: [docker-compose.yml](docker-compose.yml#L1-L200) [edge-agent/app/main.py](edge-agent/app/main.py#L62-L65) [README.md](README.md#L150-L160)

## Edge ID 标识符白名单验证

Central-Agent 接收 Edge 上报数据时，对 edge_id 字段执行**正则表达式白名单校验**，仅接受符合预设字符集与长度约束的标识符，防止注入攻击与服务伪装。

```python
# 白名单正则表达式定义
SAFE_EDGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
```

**校验规则**强制执行以下约束：
- **字符集**：仅允许大小写字母（A-Z, a-z）、数字（0-9）、下划线（_）、连字符（-）
- **长度限制**：最小 1 字符，最大 128 字符
- **拒绝策略**：空字符串、超长标识符、包含特殊字符（如 `/`, `?`, `#`, `&`）均返回 HTTP 400 错误

验证流程在 `EdgeClient._validate_edge_id()` 方法中实现，任何不符合白名单的 edge_id 将触发 `EDGE_CONTEXT_UNSAFE_EDGE_ID` 错误码，阻止后续请求处理。该设计有效规避了 URL 路径注入、跨服务请求伪造等安全风险。

**Edge ID 校验流程图**展示了白名单验证的完整决策路径：

```mermaid
flowchart TD
    A["接收 edge_id 参数"] --> B{"是否为字符串?"}
    B -->|"否"| C["HTTP 400<br/>edge_id must be a string"]
    B -->|"是"| D["去除首尾空格"]
    D --> E{"是否匹配白名单正则?"}
    E -->|"否"| F["HTTP 400<br/>does not match safe edge identifier policy"]
    E -->|"是"| G["返回规范化 edge_id"]
    G --> H["查询 EDGE_CONTEXT_URL_MAP"]
    H --> I{"URL 映射是否存在?"}
    I -->|"否"| J["HTTP 400<br/>edge_id not mapped"]
    I -->|"是"| K["构建请求 URL"]
    
    style C fill:#f66,stroke:#333
    style F fill:#f66,stroke:#333
    style J fill:#f66,stroke:#333
    style K fill:#6f6,stroke:#333
```

**白名单校验的错误码映射表**定义了各验证失败场景的 HTTP 状态码与错误消息：

| 验证阶段 | 失败条件 | HTTP 状态码 | 错误码 | 错误消息 |
|---------|---------|------------|--------|---------|
| 类型检查 | edge_id 不是字符串 | 400 | `EDGE_CONTEXT_UNSAFE_EDGE_ID` | edge_id must be a string |
| 格式校验 | 不匹配正则表达式 | 400 | `EDGE_CONTEXT_UNSAFE_EDGE_ID` | does not match safe edge identifier policy |
| 映射查询 | edge_id 未在 URL_MAP 中 | 400 | `EDGE_CONTEXT_UNMAPPED_EDGE` | edge_id not mapped in EDGE_CONTEXT_URL_MAP |

Sources: [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L10-L12) [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L209-L225)

## 分类标签白名单约束

边缘侧 LLM 分类推理结果必须遵守**严格标签白名单**，任何不在预设集合中的标签将被自动降级为 `Suspicious`，确保下游系统处理的分类结果始终可控。

```python
# 分类标签白名单定义
ALLOWED_LABELS: frozenset[str] = frozenset(
    {"Malware", "Exploit", "C2", "Scan", "DDoS", "Suspicious", "Normal"}
)
```

**白名单标签语义表**定义了七个允许的分类标签及其威胁语义：

| 标签名称 | 威胁语义 | 典型特征 | 置信度阈值建议 |
|---------|---------|---------|--------------|
| Malware | 恶意软件传播 | 可执行文件下载、可疑载荷 | ≥0.85 |
| Exploit | 漏洞利用攻击 | CVE 特征 Payload、异常协议行为 | ≥0.90 |
| C2 | 命令与控制通信 | 定时心跳、加密指令通道 | ≥0.80 |
| Scan | 端口扫描侦察 | 多端口探测、SYN Flood | ≥0.75 |
| DDoS | 分布式拒绝服务 | 高频请求、流量放大 | ≥0.85 |
| Suspicious | 可疑行为（兜底） | 异常但不明确、需人工复核 | ≥0.60 |
| Normal | 正常流量 | 无威胁特征、标准协议 | ≥0.70 |

**标签校验与降级机制**在 `parse_classification_response()` 函数中实现，处理逻辑如下：
1. **JSON 解析失败** → 返回 `Suspicious`，parse_status 设为 `parse_failed`
2. **标签不在白名单** → 返回 `Suspicious`，parse_status 设为 `invalid_label`
3. **缺失 label 字段** → 返回 `Suspicious`，parse_status 设为 `invalid_label`
4. **白名单内标签** → 返回原标签，parse_status 设为 `ok`

该设计确保即使 LLM 返回异常输出（如幻觉标签、格式错误），系统仍能保持稳定运行，避免未定义分类结果传播至下游聚合与复核流程。

Sources: [edge-agent/app/classification_contract.py](edge-agent/app/classification_contract.py#L22-L26) [edge-agent/app/classification_contract.py](edge-agent/app/classification_contract.py#L100-L135)

## 数据字段黑名单防护

Central-Agent 接收 Edge 上报的结构化情报时，执行**字段级黑名单校验**，拦截所有原始流量数据字段，防止敏感网络载荷上传至云侧数据库。

```python
# 禁止上传的原始数据字段黑名单
DENIED_INTEL_FIELDS = {
    "pcap", "pcapbase64", "pcapbytes", "pcapfile", "rawpcap",
    "payload", "payloadbase64", "payloadbytes", "payloadhex", "rawpayload",
    "flowtext", "packetbytes", "packethex", "rawpackets", "rawpacket",
    "applicationpayload", "fulll7content", "rawpayloadhex"
}
```

**黑名单字段分类表**展示了禁止上传的原始数据类型及其防护目的：

| 字段类别 | 黑名单字段示例 | 防护目的 | 潜在风险 |
|---------|--------------|---------|---------|
| PCAP 原始包 | `pcap`, `pcapfile`, `rawpcap` | 防止完整网络包上传 | 数据泄露、隐私违规 |
| Payload 载荷 | `payload`, `payloadbase64`, `payloadhex` | 阻止应用层原始数据 | 敏感信息暴露 |
| 流量文本 | `flowtext`, `fulll7content` | 禁止未分词的流文本 | 存储成本、带宽浪费 |
| 包字节序列 | `packetbytes`, `packethex`, `rawpackets` | 拦截二进制数据 | 大对象存储、解析延迟 |

**字段名规范化机制**通过 `normalize_field_name()` 函数执行，将所有字段名转换为小写并移除非字母数字字符，防止攻击者通过大小写变换、特殊字符插入绕过黑名单：

```python
def normalize_field_name(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())
```

校验流程在 `validate_structured_intel()` 函数中递归执行，深入 JSON 对象的嵌套层级，确保任何深度的字段名均被扫描。一旦发现黑名单字段，立即抛出 `ValueError` 并阻断数据入库。

**黑名单校验递归流程图**展示了深度扫描的数据结构遍历路径：

```mermaid
flowchart TD
    A["接收 JSON 数据"] --> B{"数据类型判断"}
    B -->|"dict"| C["遍历所有键"]
    C --> D["规范化键名"]
    D --> E{"键名在黑名单?"}
    E -->|"是"| F["抛出 ValueError<br/>Raw pcap/payload fields not allowed"]
    E -->|"否"| G["递归校验嵌套值"]
    B -->|"list"| H["遍历数组元素"]
    H --> I["递归校验元素"]
    B -->|"基础类型"| J["返回通过"]
    
    G --> B
    I --> B
    
    style F fill:#f66,stroke:#333
    style J fill:#6f6,stroke:#333
```

Sources: [central-agent/app/security.py](central-agent/app/security.py#L6-L25) [central-agent/app/security.py](central-agent/app/security.py#L28-L54)

## URL 端点白名单校验

Central-Agent 回拉 Edge 侧证据数据时，对目标 URL 执行**严格的端点白名单校验**，仅允许 HTTP/HTTPS 协议，禁止携带凭证、查询参数、路径片段等危险元素。

```python
def _normalize_base_url(self, candidate: str) -> str | None:
    parsed = urlparse(candidate)
    # 协议白名单：仅允许 http/https
    if parsed.scheme not in {"http", "https"}:
        return None
    # 必须包含网络位置
    if not parsed.netloc:
        return None
    # 禁止 URL 凭证（防止认证信息泄露）
    if parsed.username or parsed.password:
        return None
    # 路径必须为根路径（防止路径注入）
    if parsed.path not in {"", "/"}:
        return None
    # 禁止查询参数、片段、参数（防止参数篡改）
    if parsed.params or parsed.query or parsed.fragment:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
```

**URL 白名单校验规则表**定义了各 URL 组成部分的允许策略：

| URL 组成部分 | 白名单策略 | 拒绝示例 | 安全目的 |
|------------|----------|---------|---------|
| Scheme 协议 | 仅 `http`, `https` | `ftp://`, `file://` | 防止协议逃逸 |
| Netloc 网络位置 | 必须存在且不含凭证 | `user:pass@host` | 防止凭证泄露 |
| Path 路径 | 仅允许空或 `/` | `/api/v1/malicious` | 防止路径注入 |
| Query 查询参数 | 禁止任何参数 | `?token=secret` | 防止参数篡改 |
| Fragment 片段 | 禁止任何片段 | `#section` | 防止片段注入 |

校验流程在 `_load_edge_url_map()` 方法中批量执行，所有不符合白名单的 URL 将被静默过滤，不进入运行时映射表，确保 `EDGE_CONTEXT_URL_MAP` 配置错误不会触发运行时异常。

**URL 规范化与白名单校验流程**展示了完整的端点验证决策树：

```mermaid
flowchart TD
    A["解析候选 URL"] --> B{"协议是否为 http/https?"}
    B -->|"否"| C["返回 None<br/>拒绝非白名单协议"]
    B -->|"是"| D{"网络位置是否存在?"}
    D -->|"否"| E["返回 None<br/>缺少有效主机"]
    D -->|"是"| F{"是否包含用户名/密码?"}
    F -->|"是"| G["返回 None<br/>拒绝 URL 凭证"]
    F -->|"否"| H{"路径是否为空或根路径?"}
    H -->|"否"| I["返回 None<br/>拒绝路径注入"]
    H -->|"是"| J{"是否存在参数/查询/片段?"}
    J -->|"是"| K["返回 None<br/>拒绝附加元素"]
    J -->|"否"| L["返回规范化 URL<br/>scheme://netloc"]
    
    style C fill:#f66,stroke:#333
    style E fill:#f66,stroke:#333
    style G fill:#f66,stroke:#333
    style I fill:#f66,stroke:#333
    style K fill:#f66,stroke:#333
    style L fill:#6f6,stroke:#333
```

Sources: [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L235-L268) [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L157-L186)

## API 输入契约白名单

所有端云通信的 API 请求体均采用 **Pydantic 严格契约模型**，配置 `extra="forbid"` 禁止未定义字段，配合字段级白名单校验，构建三层防御体系。

**契约模型三层防御架构图**展示了从请求接收到数据入库的完整校验链：

```mermaid
flowchart TD
    A["接收 HTTP POST 请求"] --> B["Pydantic 模型解析"]
    B --> C{"extra 字段检查"}
    C -->|"存在未定义字段"| D["HTTP 422<br/>Extra fields not allowed"]
    C -->|"所有字段已定义"| E["字段类型校验"]
    E --> F{"字段值校验"}
    F -->|"类型不匹配"| G["HTTP 422<br/>Validation error"]
    F -->|"类型匹配"| H["白名单/黑名单校验"]
    H --> I{"安全校验通过?"}
    I -->|"否"| J["HTTP 400<br/>Field not allowed / Invalid value"]
    I -->|"是"| K["数据入库成功"]
    
    style D fill:#f66,stroke:#333
    style G fill:#f66,stroke:#333
    style J fill:#f66,stroke:#333
    style K fill:#6f6,stroke:#333
```

**API 契约字段白名单表**展示了核心数据模型的字段约束与校验规则：

| 数据模型 | 白名单字段 | 字段约束 | 安全校验 |
|---------|----------|---------|---------|
| `EdgeReportIn` | edge_id, report_id, source, intel | 字符串长度 1-128 | 黑名单字段扫描 |
| `EventPackageIn` | event_id, flow_id, session_id, case_id | 必填，长度限制 | 递归 JSON 校验 |
| `ThreatItem` | title, severity, confidence, evidence | 长度 256-4000 | evidence 字段黑名单 |
| `IncidentItem` | incident_id, headline, rationale | 长度 128-4000 | 五元组格式校验 |
| `EventEnvelope` | identity, flow_summary, edge_assessment | 必填字典 | 全字段黑名单扫描 |

所有契约模型的 `@field_validator` 装饰器均调用 `validate_structured_intel()` 函数，在 Pydantic 解析阶段执行安全校验，确保未通过黑名单检查的数据无法进入业务逻辑层。

Sources: [central-agent/app/models.py](central-agent/app/models.py#L11-L35) [central-agent/app/models.py](central-agent/app/models.py#L65-L95) [central-agent/app/models.py](central-agent/app/models.py#L115-L145)

## 网络隔离白名单架构

系统采用 **Docker 内部网络隔离**策略，所有服务容器通过 `tanwei-internal` 桥接网络通信，网络配置为 `internal: false` 仅允许外部访问控制台端口，其余服务端口仅内部可达。

**网络隔离白名单规则**定义了各服务的网络访问策略：
- **Console (3000)**：允许外部访问，暴露给管理员浏览器
- **Edge-Agent (8002/8004/8005)**：仅内部访问，Console 通过 Docker DNS 回拉
- **Central-Agent (8003)**：仅内部访问，Edge 通过内部 URL 上报
- **Model Services (8001/8090)**：仅内部访问，Edge 通过白名单 URL 调用

**网络白名单端口映射表**展示了各服务的端口暴露策略与访问控制：

| 服务名称 | 内部端口 | 外部映射 | 访问控制 | 网络层级 |
|---------|---------|---------|---------|---------|
| console | 8000 | 3000 | 外部可访问 | 管理入口 |
| edge-agent | 8002 | 8002 | 仅内部访问 | 边缘侧 |
| edge-agent-edge2 | 8002 | 8004 | 仅内部访问 | 边缘侧（多实例） |
| edge-agent-edge3 | 8002 | 8005 | 仅内部访问 | 边缘侧（多实例） |
| central-agent | 8003 | 8003 | 仅内部访问 | 云侧 |
| svm-filter-service | 8001 | 8001 | 仅内部访问 | 模型服务 |
| central-edge-model-service | 8090 | 8090 | 仅内部访问 | 模型服务 |

该架构确保即使攻击者突破单个容器边界，也无法横向访问其他服务端口，网络层白名单提供物理隔离防护。

Sources: [docker-compose.yml](docker-compose.yml#L311-L328)

## 守卫规则引擎白名单

边缘侧的守卫纠偏引擎采用**规则白名单策略**，仅对预设的高风险模式执行标签降级，避免过度干预 LLM 分类结果，保证系统误报率可控。

**守卫规则白名单表**定义了四条允许执行的纠偏规则及其触发条件：

| 规则名称 | 触发条件 | 降级结果 | 白名单约束 |
|---------|---------|---------|----------|
| SMB 漏洞模式 | dst_port=445 + packet≥3 + SVM 异常 + LLM Normal | Suspicious | 端口 445 必须精确匹配 |
| 端口扫描模式 | evidence 含 scan 信号 + LLM Normal + SVM ≥0.7 | Suspicious | 仅扫描类信号触发 |
| SVM-LLM 冲突 | LLM Normal + 置信度<0.8 + SVM ≥0.9 | Suspicious | SVM 置信度阈值硬编码 |
| 低置信度 Normal | LLM Normal + 置信度缺失或<0.8 | 不降级 | 仅标记为候选，不强制干预 |

守卫规则引擎通过 `apply_guardrails()` 函数执行，仅在 `guardrail_candidate=True` 时触发检查，避免对所有分类结果执行全量规则扫描，提升边缘侧处理效率。

**守卫规则决策流程图**展示了白名单规则的应用逻辑：

```mermaid
flowchart TD
    A["接收分类结果"] --> B{"guardrail_candidate?"}
    B -->|"False"| C["直接返回原结果"]
    B -->|"True"| D["提取五元组与元数据"]
    D --> E{"dst_port == 445<br/>且 packet_count ≥3?"}
    E -->|"是"| F{"LLM Normal + SVM ≥0.7?"}
    F -->|"是"| G["降级为 Suspicious<br/>overruled_by_guardrail: smb_exploit_pattern"]
    F -->|"否"| H["检查端口扫描模式"]
    E -->|"否"| H
    H --> I{"evidence 含 scan 信号?"}
    I -->|"是"| J["降级为 Suspicious<br/>overruled_by_guardrail: port_scan_pattern"]
    I -->|"否"| K["检查 SVM-LLM 冲突"]
    K --> L{"LLM Normal + SVM ≥0.9?"}
    L -->|"是"| M["降级为 Suspicious<br/>overruled_by_guardrail: svm_llm_conflict"]
    L -->|"否"| N["返回原结果"]
    
    style C fill:#6f6,stroke:#333
    style G fill:#ff9,stroke:#333
    style J fill:#ff9,stroke:#333
    style M fill:#ff9,stroke:#333
    style N fill:#6f6,stroke:#333
```

Sources: [edge-agent/app/classification_guardrails.py](edge-agent/app/classification_guardrails.py#L22-L98)

## 配置契约测试白名单

系统通过 `test_container_slimming_contracts.py` 测试文件定义了**容器配置白名单契约**，确保 Docker Compose 与 Dockerfile 配置符合预设安全标准，任何偏离契约的配置将触发构建测试失败。

**配置契约白名单测试表**展示了核心配置校验规则：

| 测试名称 | 契约白名单 | 校验对象 | 失败影响 |
|---------|----------|---------|---------|
| `test_dockerignore_excludes_heavy_directories` | TrafficLLM-master, .venv, .git, node_modules, model | .dockerignore 文件 | 构建镜像体积超标 |
| `test_compose_uses_narrow_build_contexts` | 仅允许 ./service-name 子目录 | context 配置 | 构建上下文污染 |
| `test_service_dockerfiles_use_local_copy` | 仅允许 COPY requirements.txt + app/ | Dockerfile COPY 指令 | 违规文件复制 |
| `test_compose_uses_central_edge_model_service` | CLASSIFICATION_MODEL_BASE_URL 必须指向 central-edge-model-service | 环境变量配置 | 服务发现错误 |
| `test_multi_edge_profiles_keep_shared_model_service` | 所有 Edge 实例必须使用共享模型服务 | 多 Edge 配置 | 资源浪费 |

配置契约测试在 CI/CD 流程中自动执行，确保任何配置变更均符合白名单约束，防止构建产物引入安全隐患或性能隐患。

Sources: [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L1-L150)

---

本章节系统阐述了探微架构的多层白名单与边界约束机制，从网络拓扑、服务发现、标识符校验、分类标签、数据字段、URL 端点、API 契约到守卫规则，构建了纵深防御体系。建议后续阅读 [端云数据安全红线](14-duan-yun-shu-ju-an-quan-hong-xian) 以深入理解数据安全策略的工程实践，或跳转至 [跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi) 探索白名单约束下的多节点协同机制。