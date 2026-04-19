结构化分类契约是边缘智能体流量检测管道中的核心抽象层,通过**严格的 JSON 格式约束**和**白名单标签验证**确保 LLM 分类结果的稳定性和可预测性,为下游的守卫纠偏、事件聚合和中心研判提供可靠的字段语义保障。

## 设计动机与架构定位

在传统的 LLM 分类场景中,自由文本输出往往导致下游解析的不确定性和脆弱性——关键词匹配容易遗漏变体,正则表达式难以覆盖所有边界情况,而一旦 LLM 返回非预期格式,整个检测链条就会中断。结构化分类契约通过三个核心约束解决这个问题:首先,契约强制 LLM 返回单一 JSON 对象,包含固定字段名(`label`, `confidence`, `rationale`, `evidence_signals`);其次,契约维护一个严格的标签白名单(`Malware`, `Exploit`, `C2`, `Scan`, `DDoS`, `Suspicious`, `Normal`),任何不在白名单中的标签都会被降级为 `Suspicious`;最后,契约为下游消费者提供稳定的字段访问接口(`llm_raw_label`, `llm_confidence`, `final_label`, `final_reason`),避免他们直接解析原始响应。

从架构拓扑来看,契约层位于 LLM 模型服务与守卫纠偏引擎之间,承接 `classification_model_client` 的原始响应,输出结构化的 `ClassificationParseResult`,然后传递给 `classification_guardrails` 进行保守纠偏,最终流入 `incident_aggregator` 和 `report_mapper` 进行事件聚合与报告映射。这种分层设计确保了每层职责单一:模型客户端只负责调用远程服务,契约层只负责格式解析与降级,守卫层只负责业务规则纠偏,聚合层只负责事件分组,映射层只负责字段映射——任何一层的失败都不会导致其他层崩溃。

```mermaid
flowchart TB
    A[模型客户端<br/>OpenAI Compatible] -->|原始响应字符串| B[结构化契约层<br/>classification_contract]
    B -->|ClassificationParseResult| C{parse_status}
    C -->|ok| D[守卫纠偏层<br/>classification_guardrails]
    C -->|parse_failed<br/>invalid_label| E[降级为 Suspicious]
    E -->|guardrail_candidate=True| D
    D -->|final_label<br/>evidence_signals| F[事件聚合器<br/>incident_aggregator]
    F -->|incidents<br/>threats| G[报告映射器<br/>report_mapper]
    G -->|EdgeReportPayload<br/>EventPackageIn| H[中心智能体<br/>central-agent]
    
    style B fill:#e1f5ff
    style D fill:#fff4e1
    style E fill:#ffe1e1
```

契约的核心价值在于**消除下游组件对 LLM 输出格式的脆弱依赖**。在契约引入之前,下游代码充斥着这样的逻辑:如果响应包含 "malware" 或 "Malware" 或 "恶意软件" 就标记为恶意;如果置信度字段缺失就默认 0.5;如果 rationale 字段为空就填充 "N/A"。这种防御性编程不仅难以维护,而且容易遗漏边界情况。契约层统一处理这些边界:JSON 解析失败 → `parse_failed` + `Suspicious`;标签不在白名单 → `invalid_label` + `Suspicious`;置信度字段缺失 → `None` 而非默认值;rationale 字段缺失 → 空字符串。下游消费者只需检查 `parse_status` 字段,或直接读取 `final_label` 与 `final_reason`,无需关心原始响应的任何格式细节。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L1-L161)

## 核心数据结构解析

### ClassificationParseResult:契约结果载体

`ClassificationParseResult` 是一个 `@dataclass`,承载契约解析后的所有语义信息。其设计遵循**显式优于隐式**原则:每个字段都有明确的语义边界和默认值策略。`label` 字段永远是从 `ALLOWED_LABELS` 白名单中选取的值,或降级后的 `"Suspicious"` ——这是契约对下游的**核心承诺**,下游代码可以放心地对 `label` 进行相等性比较,无需担心大小写、拼写变体或非法值。`confidence` 字段是一个可选浮点数(`float | None`),当 LLM 响应缺失该字段或类型错误时,契约返回 `None` 而非猜测值,让下游自行决定如何处理缺失置信度的场景。`rationale` 字段永远是一个非空字符串,即使 LLM 响应缺失该字段,契约也会填充默认值(如 `"LLM returned non-JSON output"` 或 `"LLM returned an invalid label"`),确保下游显示时不会出现空白或 null。

`evidence_signals` 是一个字符串列表,承载 LLM 从流量特征中提取的证据信号(如 `"dst_port_445"`, `"smb_exploit_pattern"`, `"scan_activity"`)。契约对证据信号进行严格清洗:过滤掉空字符串,确保列表中的每个元素都是非空字符串,且保留原始大小写。这个字段是守卫纠偏引擎的重要输入——例如,守卫规则会检查 `evidence_signals` 中是否包含 `"scan"` 或 `"port_scan"` 关键词,来触发端口扫描检测规则。`parse_status` 是一个四值枚举字段: `"ok"` 表示成功解析且标签合法; `"parse_failed"` 表示 JSON 解码失败; `"invalid_label"` 表示标签不在白名单; `"parse_incomplete"` 保留用于未来扩展。下游监控可以通过统计 `parse_status` 分布来评估 LLM 服务的稳定性:如果 `parse_failed` 比例超过阈值,说明模型服务可能返回了非 JSON 格式的响应(如错误消息或超时文本),需要告警。

`guardrail_candidate` 是一个布尔标志位,决定该解析结果是否需要进入守卫纠偏流程。契约的标记策略非常保守:只有 `"Normal"` 标签或解析失败(`parse_failed`, `invalid_label`)的结果才会标记为 `guardrail_candidate=True`,所有其他威胁标签(`Malware`, `Exploit`, `C2`, `Scan`, `DDoS`)都标记为 `False`。这个设计背后的逻辑是:如果 LLM 已经识别出威胁,我们倾向于信任其判断;但如果 LLM 判断为正常流量,或 LLM 输出格式异常,我们需要守卫规则进行二次检查,避免漏报。`raw_response` 字段截取原始 LLM 响应的前 300 字符,用于调试和审计——当生产环境中出现意外的 `parse_status` 时,运维人员可以通过日志中的 `raw_response` 快速定位问题,而无需回放完整的模型服务调用。

```python
@dataclass
class ClassificationParseResult:
    label: str                                    # 永远来自白名单或 Suspicious
    confidence: float | None                      # None 表示缺失而非猜测
    rationale: str                                # 永远非空,含默认解释
    evidence_signals: list[str] = field(default_factory=list)
    parse_status: str = "ok"                      # ok | parse_failed | invalid_label
    raw_response: str = ""                        # 截断至 300 字符用于调试
    guardrail_candidate: bool = False             # Normal 或解析失败时为 True
```

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L28-L82)

### ALLOWED_LABELS:标签白名单的语义边界

`ALLOWED_LABELS` 是一个冻结集合(`frozenset`),定义了 LLM 分类器可以输出的所有合法标签:`{"Malware", "Exploit", "C2", "Scan", "DDoS", "Suspicious", "Normal"}`。这个白名单的设计遵循**最小完备性原则**:每个标签都有明确的语义边界,覆盖边缘流量检测的主要威胁类型,同时避免标签爆炸导致的分类模糊。`Malware` 表示恶意软件通信特征(如已知恶意 IP、恶意域名、恶意 payload 特征);`Exploit` 表示漏洞利用行为(如 SMB 漏洞利用、HTTP 漏洞探测);`C2` 表示命令与控制通信(如 beacon 行为、心跳包、异常加密流量);`Scan` 表示扫描行为(如端口扫描、服务探测);`DDoS` 表示分布式拒绝服务攻击特征(如 SYN flood、UDP flood);`Suspicious` 是一个**兜底标签**,表示无法确定但存在可疑特征的流量;`Normal` 表示正常流量。

白名单的**大小写敏感性**是一个关键设计决策。契约在 `parse_classification_response` 中使用 `label not in ALLOWED_LABELS` 进行验证,这意味着 `"exploit"` 会被拒绝,只有 `"Exploit"` 才能通过。这个严格约束确保了标签的一致性:下游的事件聚合器可以直接使用 `final_label` 字符串作为分组键,无需归一化处理;报告映射器可以直接将标签映射到显示文本,无需处理变体;中心智能体的纠错记录可以直接比较 `edge_label` 与 `central_label`,无需忽略大小写。测试用例 `test_label_is_case_sensitive` 专门验证了这个行为:LLM 返回 `{"label":"exploit","confidence":0.7}` 会被降级为 `Suspicious`,因为小写的 `"exploit"` 不在白名单中。

白名单的**不可变性**通过 `frozenset` 保证。这意味着运行时无法动态添加或删除标签,避免了配置错误或代码注入导致的标签污染。如果需要扩展标签集,必须修改源代码并重新部署,这虽然降低了灵活性,但确保了所有环境(开发、测试、生产)的标签一致性,也便于代码审查和版本控制。白名单也作为 `build_classification_prompt` 的输入:提示词会显式列出所有合法标签,引导 LLM 在约束空间内输出,减少越界输出的概率。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L20-L24)

### 便捷属性:稳定字段映射

`ClassificationParseResult` 提供了三个便捷属性(`@property` 方法),为下游消费者提供语义清晰的字段访问接口。`llm_raw_label` 属性返回 LLM 的原始标签判断,在成功解析时等于 `self.label`,在解析失败时为 `"Suspicious"`。这个属性的价值在于**区分 LLM 判断与契约降级**:当 `parse_status="ok"` 时,`llm_raw_label` 与 `label` 完全相同;但当 `parse_status="invalid_label"` 时,`llm_raw_label` 实际上是非法标签(如 `"Ransomware"`),而 `label` 已经被降级为 `"Suspicious"`。守卫纠偏引擎可以通过比较这两个字段,判断是否存在标签降级行为,并据此调整纠偏策略。

`llm_confidence` 属性简单地返回 `self.confidence`,但在命名上明确指向 LLM 的置信度判断。这个命名约定让下游代码更易读:当读取 `classification.llm_confidence` 时,读者立刻知道这是模型输出的置信度,而非其他来源(如 SVM 模型)的置信度。`final_label` 属性在当前实现中等于 `self.label`,但预留了**后处理扩展空间**:未来可以在契约层引入额外的标签转换逻辑(如将低置信度的 `Malware` 降级为 `Suspicious`),而无需修改下游代码。这个设计遵循了**接口隔离原则**:下游消费者依赖稳定的属性名,而非不稳定的内部实现。

`final_reason` 属性返回 `self.rationale`,同样在命名上明确指向最终呈现的解释文本。这个字段有三个用途:第一,作为事件聚合器生成事件标题的输入(如 `"{label} activity toward {dst_ip}:{dst_port}"`);第二,作为中心智能体复核时的上下文信息;第三,作为控制台展示时的威胁描述。契约保证 `final_reason` 永远非空:如果 LLM 响应缺失该字段,契约会填充默认解释;如果解析失败,契约会填充失败原因(如 `"LLM returned non-JSON output"`),确保下游显示层无需处理 null 或空字符串。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L56-L81)

## 契约执行流程与提示构建

### build_classification_prompt:结构化提示生成

`build_classification_prompt` 函数负责生成结构化的分类提示,引导 LLM 在约束空间内输出 JSON 响应。提示词的设计遵循**最小约束原则**:只指定必须遵守的格式和标签集,不限制推理过程,保留 LLM 的推理自由度。提示词的核心组成部分包括:角色定位(`"You are a network traffic classifier"`),输出格式约束(`"Return JSON only"`),标签白名单(`'Use one label from ["Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal"]'`),JSON 模式说明(`'Output schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}'`),输入上下文(五元组信息和流文本)。

提示词中的 JSON 模式说明起到了**格式锚定**作用。通过显式展示 `confidence` 为浮点数、`evidence_signals` 为字符串数组,提示词降低了 LLM 输出类型错误的概率。例如,如果没有这个模式说明,LLM 可能会将 `confidence` 输出为字符串 `"high"`,或将 `evidence_signals` 输出为单个字符串而非数组。提示词中的 `"Return JSON only"` 约束也非常关键:它告诉 LLM 不要输出任何前缀或后缀文本(如 `"Classification result: {...}"` 或 `"Based on the analysis, ..."`),直接返回 JSON 对象,简化了后端的 JSON 解析逻辑。

提示词的**输入上下文部分**通过参数注入,确保每次调用都携带具体的流量信息。`five_tuple` 参数是一个字典,包含源目 IP、源目端口和协议类型,通过 `json.dumps(five_tuple, ensure_ascii=False)` 序列化为 JSON 字符串嵌入提示词。`flow_text` 参数是流重组后的文本表示,包含流量分词后的 token 序列(如 `"<pck>deadbeef<pck>cafebabe"`),这些 token 是 LLM 进行推理的核心依据。提示词不限制 `flow_text` 的长度或格式,因为长度控制已在流处理器层通过双重截断机制完成,而格式由流量分词器保证。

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

测试用例验证了提示词的关键行为:`test_includes_json_instruction` 确认提示词包含 "JSON" 和 "label" 关键词;`test_includes_five_tuple` 确认五元组信息(如端口号 445、IP 地址)被正确嵌入;`test_includes_flow_text` 确认流文本 token 被正确嵌入;`test_mentions_allowed_labels` 确认所有白名单标签都被显式列出。这些测试确保了提示词生成逻辑的稳定性,避免因重构或优化导致的意外变化。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L84-L96)

### parse_classification_response:解析与降级策略

`parse_classification_response` 是契约的核心执行函数,负责将 LLM 原始响应字符串解析为结构化的 `ClassificationParseResult`。函数的执行流程分为三个阶段:**JSON 解码阶段**、**标签验证阶段**、**字段提取阶段**。每个阶段都有明确的失败处理路径,确保任何异常输入都能产生有效的输出对象。

**JSON 解码阶段**首先尝试使用 `json.loads(response)` 解析响应字符串。如果响应不是合法的 JSON(如 `"Classification: not normal"` 或 `"Error: timeout"`),函数捕获 `JSONDecodeError` 或 `TypeError`,立即返回一个降级结果:标签为 `"Suspicious"`,置信度为 `None`,解释为 `"LLM returned non-JSON output"`,解析状态为 `"parse_failed"`,守卫候选标志为 `True`。这个降级策略确保了即使 LLM 服务出现异常,下游管道也能继续运行,同时通过 `guardrail_candidate=True` 触发守卫规则的二次检查。

**标签验证阶段**从解析后的 JSON 对象中提取 `label` 字段,并进行白名单验证。首先,通过 `payload.get("label", "")` 获取标签值,如果字段缺失则返回空字符串。然后,使用 `str(...).strip()` 进行类型转换和空白去除,确保即使 LLM 返回数字或其他类型,也能转换为字符串。最后,通过 `label not in ALLOWED_LABELS` 检查标签是否在白名单中。如果标签非法(如 `"Ransomware"`, `"exploit"` 小写,或空字符串),函数返回降级结果:标签为 `"Suspicious"`,解释为 `"LLM returned an invalid label"`,解析状态为 `"invalid_label"`,守卫候选标志为 `True`。

**字段提取阶段**在标签验证通过后执行,从 JSON 对象中提取其他字段。`confidence` 字段通过 `payload.get("confidence")` 获取,如果字段缺失则返回 `None`;如果字段存在但类型错误(如字符串 `"high"`),通过 `try-except` 捕获转换错误,同样返回 `None`。这个设计避免了类型错误导致的解析中断,同时通过 `None` 明确告知下游该字段缺失。`rationale` 字段通过 `str(payload.get("rationale", "")).strip()` 获取,确保永远返回字符串,即使字段缺失或类型错误。`evidence_signals` 字段通过列表推导式提取,过滤掉空字符串和空白字符串,确保列表中的每个元素都是非空字符串。

```python
# 标签验证失败示例
response = '{"label":"Ransomware","confidence":0.9,"rationale":"test"}'
result = parse_classification_response(response)
# result.label = "Suspicious"
# result.parse_status = "invalid_label"
# result.guardrail_candidate = True

# 成功解析示例
response = '{"label":"Exploit","confidence":0.88,"rationale":"SMB exploit pattern","evidence_signals":["dst_port_445"]}'
result = parse_classification_response(response)
# result.label = "Exploit"
# result.confidence = 0.88
# result.rationale = "SMB exploit pattern"
# result.evidence_signals = ["dst_port_445"]
# result.parse_status = "ok"
# result.guardrail_candidate = False
```

`guardrail_candidate` 标志的设置逻辑体现了契约的**保守纠偏策略**:只有 `"Normal"` 标签或解析失败(`parse_failed`, `invalid_label`)的结果才会进入守卫纠偏流程。这个设计基于一个重要假设:如果 LLM 已经识别出威胁(`Malware`, `Exploit`, `C2`, `Scan`, `DDoS`),我们倾向于信任其判断,不进行二次检查,避免守卫规则误将真实威胁降级为正常流量。但如果 LLM 判断为正常流量,或输出格式异常,我们需要守卫规则进行保守纠偏,防止漏报。`Suspicious` 标签是一个特殊情况:虽然它表示可疑流量,但因为它是降级后的标签,可能隐藏了 LLM 的真实判断,所以也需要进入守卫流程。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L99-L160)

## 失败处理与降级策略

### 三种解析失败模式

契约定义了三种解析失败模式,每种模式都有明确的语义和后续处理路径。**`parse_failed` 模式**发生在 JSON 解码失败时,表示 LLM 返回了非 JSON 格式的响应,可能是错误消息(如 `"Error: model timeout"`)、自由文本解释(如 `"This traffic appears to be normal because..."`),或空字符串。这种情况下,契约无法提取任何语义信息,只能降级为 `"Suspicious"` 标签,置信度为 `None`,解释为 `"LLM returned non-JSON output"`。测试用例 `test_downgrades_non_json_to_suspicious` 验证了这个行为:输入 `"Classification: not normal"`,输出标签为 `"Suspicious"`,解析状态为 `"parse_failed"`。

**`invalid_label` 模式**发生在 JSON 解码成功但标签验证失败时,表示 LLM 返回了不在白名单中的标签。这可能是拼写错误(如 `"Malwar"`)、大小写变体(如 `"exploit"` 小写)、或越界标签(如 `"Ransomware"`, `"Botnet"`)。这种情况下,契约能够解析 JSON 对象,可以提取其他字段(如 `confidence`, `rationale`),但核心标签字段不可信,因此降级为 `"Suspicious"`。测试用例 `test_downgrades_invalid_label_to_suspicious` 验证了越界标签的处理,`test_label_is_case_sensitive` 验证了大小写敏感性,`test_handles_missing_label_field` 验证了标签字段缺失的情况。

**`parse_incomplete` 模式**保留用于未来扩展,当前代码中未使用。这个模式可以用于处理部分字段缺失但不影响核心判断的情况,例如 `confidence` 字段缺失但 `label` 和 `rationale` 有效。当前实现中,这种情况会被归类为 `parse_status="ok"`,因为缺失的字段会被填充默认值(`confidence=None`, `evidence_signals=[]`),不影响核心判断。这种设计体现了契约的**宽松解析原则**:只要核心字段(`label`)有效,就认为解析成功,避免过度严格的验证导致大量降级。

```mermaid
flowchart TD
    A[LLM 原始响应] --> B{JSON 解码}
    B -->|成功| C{标签在白名单?}
    B -->|失败| D[parse_failed]
    D --> E[降级为 Suspicious<br/>guardrail_candidate=True]
    C -->|是| F{标签是否 Normal?}
    C -->|否| G[invalid_label]
    G --> E
    F -->|是| H[guardrail_candidate=True]
    F -->|否| I[guardrail_candidate=False]
    H --> J[parse_status=ok]
    I --> J
    
    style D fill:#ffe1e1
    style G fill:#ffe1e1
    style E fill:#ffcccc
    style J fill:#e1ffe1
```

### 字段缺失的宽松处理

契约对字段缺失采取**宽松处理策略**:只有 `label` 字段是强制要求的,其他字段(`confidence`, `rationale`, `evidence_signals`)都有默认值。`confidence` 字段缺失时返回 `None`,明确表示该字段不可用,让下游决定如何处理缺失置信度的场景。测试用例 `test_handles_missing_confidence_gracefully` 验证了这个行为:输入 `{"label":"Scan","rationale":"port sweep"}`,输出标签为 `"Scan"`,置信度为 `None`,解析状态为 `"ok"`。这个设计允许 LLM 在不确定置信度时省略该字段,而不是猜测一个值。

`rationale` 字段缺失时返回空字符串,但这在实际中很少发生,因为提示词明确要求输出该字段。如果 LLM 返回了空的 `rationale`(如 `{"label":"Malware","rationale":""}`),契约会保留空字符串,让下游决定是否显示或填充默认文本。`evidence_signals` 字段缺失时返回空列表,这是最常见的场景:许多 LLM 可能不主动输出证据信号,除非提示词明确要求。测试用例 `test_missing_evidence_signals_defaults_to_empty_list` 验证了这个行为:输入 `{"label":"Scan","confidence":0.4,"rationale":"port scan"}`,输出 `evidence_signals` 为空列表。

**空字符串过滤**是 `evidence_signals` 处理的一个重要细节。即使 LLM 返回了证据信号列表,也可能包含空字符串或空白字符串(如 `["sig1", "", "sig2"]`)。契约通过列表推导式 `[str(item) for item in payload.get("evidence_signals", []) if str(item).strip()]` 过滤掉这些无效元素,确保最终列表中只包含非空字符串。测试用例 `test_evidence_signals_filters_empty_strings` 验证了这个行为:输入包含空字符串的列表,输出被过滤后的列表 `["sig1", "sig2"]`。这个设计避免了下游守卫规则因空字符串匹配而触发误报。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L138-L160)

### raw_response 截断机制

`raw_response` 字段截取 LLM 原始响应的前 300 字符,用于调试和审计。这个截断机制平衡了**调试需求**与**存储开销**:完整的 LLM 响应可能长达数千字符(尤其是包含详细 rationale 时),而大多数调试场景只需要查看响应的开头部分。测试用例 `test_raw_response_is_preserved_truncated` 验证了这个行为:输入 500+ 字符的长响应,输出 `raw_response` 长度不超过 300,且以原始响应的开头部分开始(如 `'{"label":"C2"'`)。

`raw_response` 的用途包括:第一,**异常诊断**:当生产环境中出现大量 `parse_failed` 或 `invalid_label` 时,运维人员可以通过日志中的 `raw_response` 快速定位 LLM 服务是否返回了错误消息或异常格式。第二,**模型调优分析**:通过收集不同 `parse_status` 的 `raw_response`,可以分析 LLM 在特定流量模式下的输出倾向,优化提示词或调整模型参数。第三,**审计追溯**:在安全审计场景中,`raw_response` 提供了 LLM 判断的原始证据,可用于复现分类结果或验证纠错记录。

截断长度 300 字符的选择基于经验值:大多数 JSON 响应的前 300 字符已经包含了 `label` 和 `confidence` 字段,足以判断响应的基本格式;同时,300 字符对于日志存储和检索都是合理的开销。如果需要完整响应,可以通过 `classification_model_client` 层的日志获取,但这会增加存储开销,因此只在调试需要时开启。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L116-L123)

## 与下游组件的集成模式

### 守卫纠偏引擎的输入契约

守卫纠偏引擎(`classification_guardrails`)是契约层的直接下游消费者,接收契约输出的 `ClassificationParseResult` 字典表示,应用业务规则进行保守纠偏。守卫引擎的输入参数包括:`flow`(流量字典,包含五元组和元数据)、`classification`(分类结果字典,由契约层转换而来)、`svm_confidence`(可选的 SVM 模型置信度)。`classification` 字典包含契约输出的所有字段,但守卫引擎主要关注以下字段:`llm_raw_label`、`llm_confidence`、`final_label`、`final_reason`、`guardrail_candidate`、`evidence_signals`。

守卫引擎的**候选过滤机制**依赖契约的 `guardrail_candidate` 标志。在 `apply_guardrails` 函数开头,代码检查 `if not result.get("guardrail_candidate", False): return result`,表示如果契约标记为不需要纠偏,守卫引擎直接返回原结果,不执行任何规则。这个设计实现了**快速路径优化**:大多数威胁标签(`Malware`, `Exploit`, `C2`, `Scan`, `DDoS`)直接跳过守卫引擎,只有 `"Normal"` 或解析失败的结果才进入规则检查,降低了计算开销。

守卫引擎的**规则应用示例**展示了如何使用契约字段进行业务逻辑判断。规则一(SMB 漏洞利用检测)检查三个条件:目标端口为 445(`dst_port == 445`)、包数量 >= 3(`packet_count >= 3`)、SVM 模型判定为异常(`svm_confidence >= 0.7`)、LLM 判定为正常且置信度低(`llm_raw_label == "Normal" and llm_confidence < 0.8`)。如果所有条件满足,守卫引擎将 `final_label` 覆盖为 `"Suspicious"`,设置 `guardrail_adjusted=True`,并将 `final_reason` 改为 `"overruled_by_guardrail: smb_exploit_pattern"`。这个示例展示了契约字段如何被业务规则消费:LLM 的原始判断(`llm_raw_label`, `llm_confidence`)与 SVM 模型判断(`svm_confidence`)结合,形成更全面的威胁评估。

```python
# 守卫纠偏示例
flow = {
    "five_tuple": {"dst_port": 445, "src_ip": "10.0.0.1", ...},
    "flow_metadata": {"packet_count": 5, ...}
}
classification = {
    "llm_raw_label": "Normal",
    "llm_confidence": 0.7,
    "final_label": "Normal",
    "final_reason": "benign SMB traffic",
    "guardrail_candidate": True,
    "evidence_signals": []
}
result = apply_guardrails(
    flow=flow,
    classification=classification,
    svm_confidence=0.85
)
# result["final_label"] = "Suspicious"
# result["guardrail_adjusted"] = True
# result["final_reason"] = "overruled_by_guardrail: smb_exploit_pattern"
```

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L18-L97)

### 事件聚合器的分组键

事件聚合器(`incident_aggregator`)是契约层的间接下游消费者,通过 `report_mapper` 传递分类结果。聚合器的核心逻辑是将多个威胁流分组为更小的 **事件**(incident)集合,分组键为 `(final_label, dst_ip, dst_port)`。这个设计确保了相同目标 IP 和端口的相同类型威胁被聚合为一个事件,避免告警风暴。

聚合器通过 `threat.get("classification")` 字典获取分类结果,然后提取 `final_label` 字段作为分组键的一部分。这个设计对契约的依赖体现在两点:第一,`final_label` 字段的存在性和合法性由契约保证,聚合器无需进行空值检查或白名单验证;第二,`final_label` 的稳定性确保了分组的一致性——相同威胁类型总是映射到相同的事件组,不会因为大小写或拼写变体导致分组碎片化。

聚合器还从 `classification.get("evidence_signals")` 提取证据信号,收集每个威胁流的信号,去重后取前 5 个作为事件的 `top_evidence_signals`。这个字段在控制台展示中作为威胁特征的摘要,帮助运维人员快速理解事件的性质。契约对 `evidence_signals` 的清洗(过滤空字符串)在这里发挥了作用:聚合器无需担心空字符串污染去重逻辑,可以直接对信号列表进行集合操作。

Sources: [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L15-L100)

### 报告映射器的字段转换

报告映射器(`report_mapper`)负责将边缘检测结果转换为标准化的报告格式(`EdgeReportPayload`)和事件包(`EventPackageIn`),供中心智能体消费。映射器从 `threat.get("classification")` 字典提取多个字段,进行格式转换和归一化:

- `primary_label` → 威胁标题和分类
- `secondary_label` → 次要标签和摘要
- `confidence` → 置信度和严重性级别
- `llm_confidence` → LLM 置信度字段
- `final_label` → 最终标签字段
- `final_reason` → 解释文本字段
- `evidence_signals` → 证据信号列表

映射器的**字段归一化逻辑**依赖于契约提供的稳定性保证。例如,`_normalize_label` 函数处理标签字段的空值和空白情况,但契约已经保证 `final_label` 永远非空且来自白名单,因此映射器可以直接使用该字段,无需额外的验证逻辑。同样,`_as_float` 函数处理置信度字段的类型转换,但契约已经将无效置信度转换为 `None`,映射器只需处理 `None` 情况,无需处理字符串或其他异常类型。

映射器生成的 **事件包** 包含 `edge_assessment` 字段,存储边缘评估的详细信息:边缘标签(`edge_label`)、边缘置信度(`edge_confidence`)、LLM 标签(`llm_label`)、LLM 置信度(`llm_confidence`)、规则命中(`rule_hits`)、特征摘要(`feature_summary`)、模型版本(`model_versions`)。这些字段为中心智能体提供了完整的边缘判断上下文,支持复核和纠错流程。契约的 `llm_raw_label` 和 `llm_confidence` 属性在这里被转换为 `llm_label` 和 `llm_confidence`,保持了字段名的语义一致性。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L1-L228)

## 设计权衡与最佳实践

### 严格约束与灵活性的平衡

契约的设计在**严格约束**与**灵活性**之间做出了明确权衡。严格约束体现在三个方面:JSON 格式强制、标签白名单、字段类型验证。这些约束确保了下游消费者可以依赖稳定的接口,无需编写防御性代码处理格式异常。但严格约束也带来了成本:如果 LLM 返回了不在白名单中的有效标签(如 `"Ransomware"`, `"Phishing"`, `"DataExfiltration"`),契约会降级为 `"Suspicious"`,可能丢失细粒度的威胁分类。

这个权衡背后的设计哲学是:在边缘检测场景中,**稳定性优先于精度**。边缘智能体的核心职责是快速检测可疑流量并上报中心,而非提供完美的分类精度。如果 LLM 返回了越界标签,说明模型可能对当前流量类型不确定,降级为 `"Suspicious"` 并触发守卫规则二次检查,是一个保守但安全的策略。细粒度的分类可以留待中心智能体复核时完成,中心有更丰富的上下文(跨 Edge 关联、历史案件、威胁情报)来做出更准确的判断。

**未来扩展**可以通过以下方式增强契约的灵活性,而不破坏现有接口:第一,引入标签映射表,将细粒度标签映射到白名单标签(如 `"Ransomware" → "Malware"`, `"Phishing" → "C2"`),保留原始标签作为 `raw_label` 字段;第二,引入置信度加权,当 LLM 返回越界标签但置信度很高时,动态添加到临时白名单;第三,引入标签别名机制,允许大小写不敏感的匹配(如 `"exploit"` 映射到 `"Exploit"`)。这些扩展需要权衡实现复杂度和收益,当前版本的契约选择了最简单的严格白名单策略。

### 降级策略的保守性原则

契约的降级策略遵循**保守性原则**:任何异常情况都降级为 `"Suspicious"` 并标记 `guardrail_candidate=True`,触发后续检查。这个设计基于一个关键假设:在威胁检测场景中,**漏报的成本远高于误报**。漏报可能导致攻击者成功入侵,造成数据泄露或系统损坏;误报只是增加运维人员的审查负担,但不会导致直接的安全后果。

保守性原则体现在三个层面:第一,**JSON 解析失败**降级为 `"Suspicious"`,而不是抛出异常中断流程或返回 `None` 导致下游崩溃。第二,**标签验证失败**降级为 `"Suspicious"`,而不是尝试模糊匹配或猜测标签。第三,**字段缺失**填充默认值而非中断解析,确保下游总能获得完整的 `ClassificationParseResult` 对象。这些降级行为都通过 `guardrail_candidate=True` 标记,确保守卫引擎有机会进行二次检查,避免因 LLM 服务异常导致的漏报。

保守性原则的**例外情况**是 `"Normal"` 标签的处理。虽然 `"Normal"` 是合法标签,但契约仍然将其标记为 `guardrail_candidate=True`,因为 LLM 判断为正常流量可能意味着漏报。守卫规则会检查 `"Normal"` 判断是否符合已知的安全模式,如果存在矛盾信号(如目标端口 445、SVM 高异常分数),会覆盖为 `"Suspicious"`。这个设计确保了即使 LLM 判断错误,系统也有机会纠正。

### 测试驱动的设计验证

契约的实现采用了**测试驱动开发(TDD)**方法,测试用例覆盖了所有边界情况和失败模式。测试文件 `test_classification_contract.py` 包含 17 个测试用例,分为三类:**解析逻辑测试**(验证成功解析、JSON 解析失败、标签验证失败、字段缺失等场景)、**提示构建测试**(验证提示词包含所有必要信息)、**数据结构测试**(验证 `ClassificationParseResult` 的默认值和属性访问)。

测试用例的设计遵循**边界值分析**和**等价类划分**原则。例如,`test_all_allowed_labels_parse_correctly` 遍历所有白名单标签,验证每个标签都能被正确解析,这确保了白名单的一致性——如果添加新标签但忘记更新测试,测试会立即失败。`test_label_is_case_sensitive` 验证大小写敏感性,确保 `"exploit"` 小写被拒绝,这防止了未来重构时意外引入大小写不敏感逻辑。`test_handles_missing_confidence_gracefully` 验证字段缺失的处理,确保 `confidence` 缺失时返回 `None` 而非默认值。

测试用例还验证了**防御性编程**场景。`test_evidence_signals_filters_empty_strings` 验证空字符串过滤,确保即使 LLM 返回脏数据,契约也能输出干净的结果。`test_raw_response_is_preserved_truncated` 验证截断机制,确保长响应不会导致内存或存储问题。这些测试确保了契约在面对异常输入时的鲁棒性,也为未来重构提供了安全网——任何破坏现有行为的修改都会导致测试失败。