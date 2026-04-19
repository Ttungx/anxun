守卫纠偏规则引擎是边缘智能体流量分类管道中的**保守覆盖层**，位于结构化分类契约解析之后、事件聚合之前。其核心职责是防止明显高风险的流量模式被 LLM 错误标记为 `Normal`，通过规则化判断在 LLM 推理与统计模型之间建立最后一道防线。规则引擎采用**最小介入原则**：仅当多重高置信度信号与 LLM 的 `Normal` 判断形成强烈冲突时才触发覆盖，确保在提升安全性的同时最大程度保留 LLM 推理的灵活性。

## 设计哲学与定位

规则引擎的存在基于一个核心假设：**LLM 在边界情况下的判断可能产生假阴性错误，但统计模型（SVM）和已知攻击模式可以提供交叉验证信号**。这种设计体现了"安全优先、保守纠偏"的理念——宁可产生少量误报，也不放过真实威胁。规则引擎不会独立产生分类结果，而是作为契约层的后处理器，仅对 `guardrail_candidate=True` 的结果进行审查。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L1-L17)

### 契约层与守卫层的协作关系

结构化分类契约在解析 LLM 响应时会标记哪些结果需要守卫审查。根据契约定义，以下两种情况会将 `guardrail_candidate` 设为 `True`：LLM 返回 `Normal` 标签（任何置信度），或解析过程失败（`parse_failed`、`invalid_label` 等状态）。守卫引擎首先检查该标志位，若为 `False` 则直接返回原始结果，避免对非候选结果进行无效检查。

```mermaid
flowchart TD
    A[LLM 响应解析] --> B{解析成功?}
    B -->|是| C{标签为 Normal?}
    B -->|否| D[guardrail_candidate = True<br/>标签降级为 Suspicious]
    C -->|是| E[guardrail_candidate = True]
    C -->|否| F[guardrail_candidate = False]
    
    D --> G[进入守卫规则引擎]
    E --> G
    F --> H[跳过守卫检查]
    
    G --> I{规则触发?}
    I -->|是| J[覆盖 final_label<br/>guardrail_adjusted = True]
    I -->|否| K[保持原始结果]
    
    J --> L[输出最终分类]
    K --> L
    H --> L
```

守卫引擎接收三类输入：流对象的五元组与元数据、契约层输出的分类字典、以及 SVM 异常置信度。其输出为**新的浅拷贝字典**，原始分类对象绝不发生变更，这确保了整个管道的数据不可变性与调试可追溯性。

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L19-L73), [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L18-L35)

## 规则体系详解

规则引擎实现了四条规则，按优先级顺序依次匹配。一旦某条规则触发，引擎立即返回覆盖结果，不再检查后续规则。这种短路设计既保证了执行效率，也明确了规则优先级。

### 规则优先级矩阵

| 规则名称 | 触发条件 | 覆盖标签 | 典型场景 |
|---------|---------|---------|---------|
| SMB 攻击模式 | `dst_port=445` ∧ `packet_count≥3` ∧ `svm_confidence≥0.7` ∧ `llm_confidence<0.8` | Suspicious | SMB 漏洞利用探测 |
| 端口扫描模式 | evidence_signals 含 scan 关键词 ∧ `svm_confidence≥0.7` ∧ `llm_confidence<0.8` | Suspicious | 大量端口探测 |
| SVM 强冲突 | `svm_confidence≥0.9` ∧ `llm_confidence<0.8` ∧ LLM 标签为 Normal | Suspicious | 统计模型与语义模型强分歧 |
| 高置信度保护 | `llm_confidence≥0.8` | 保持原标签 | LLM 确信度足够，不干预 |

### 规则一：SMB 攻击模式识别

SMB（Server Message Block）协议的 445 端口是历史上多种高危漏洞的攻击入口，包括永恒之蓝（EternalBlue）系列。规则一针对这一模式进行专门检测，条件组合为：目的端口 `445`、数据包数量 ≥ 3、SVM 异常置信度 ≥ 0.7、且 LLM 返回 `Normal` 标签但置信度 < 0.8。当所有条件满足时，`final_label` 被覆盖为 `Suspicious`，`guardrail_adjusted` 标记为 `True`，`final_reason` 记录为 `overruled_by_guardrail: smb_exploit_pattern`。

这一规则的设计逻辑在于：SMB 流量本身较为少见，若同时具备多包传输、高统计异常、低 LLM 置信度三个特征，极大概率是攻击尝试。测试用例 `test_guardrails_override_normal_for_smb_exploit_like_flow` 验证了该规则的正确触发，而 `test_guardrails_do_not_override_when_not_smb_port` 与 `test_guardrails_do_not_override_when_packet_count_low` 则验证了其边界条件。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L42-L56), [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L17-L40)

### 规则二：端口扫描模式识别

端口扫描是网络侦察阶段的典型行为，其特征是短时间内出现大量不同目的端口的连接尝试。规则二通过检查 `evidence_signals` 字段中是否包含 `scan` 或 `port_scan` 关键词来识别这一模式。当检测到扫描信号、SVM 置信度 ≥ 0.7、LLM 返回 `Normal` 且置信度 < 0.8 时，结果被覆盖为 `Suspicious`，原因标记为 `overruled_by_guardrail: port_scan_pattern`。

`evidence_signals` 字段由 LLM 在分类时主动提取，可能包含如 `dst_port_445`、`tcp_syn_scan`、`burst_pattern` 等信号描述。守卫引擎通过字符串匹配检测这些关键词，保持了契约层的灵活性——LLM 可以根据流量特征动态添加新的信号类型，守卫规则无需修改代码即可识别。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L58-L66)

### 规则三：SVM 强冲突覆盖

当统计模型（SVM）与语义模型（LLM）产生强烈分歧时，规则三作为最后的兜底机制介入。触发条件为：SVM 异常置信度 ≥ 0.9、LLM 返回 `Normal` 标签、且 LLM 置信度 < 0.8。与前两条规则不同，规则三不依赖特定端口或信号关键词，而是纯粹基于模型置信度的冲突判断。

这一设计体现了统计模型与语义模型的互补性：SVM 基于 32 维统计特征向量（如包大小均值、包间到达时间方差等）进行判断，对未知攻击模式可能不如 LLM 敏感，但在已知攻击特征空间内具有高度可靠性。当 SVM 置信度达到 0.9 以上时，其判断具有较强参考价值，值得覆盖 LLM 的低置信度 Normal 结论。测试用例 `test_guardrails_override_normal_when_svm_very_high` 验证了该规则在非 SMB 端口场景下的正确触发。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L68-L77), [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L114-L131)

### 规则四（隐含）：高置信度 LLM 保护

虽然代码中没有显式的规则四，但通过条件组合自然形成了一个保护机制：当 LLM 对 Normal 标签的置信度 ≥ 0.8 时，所有规则都不会触发。这个阈值被嵌入在每条规则的条件判断中，确保 LLM 的高确信判断不受统计模型的干扰。测试用例 `test_guardrails_preserve_high_confidence_normal` 专门验证了这一行为：即使流量匹配 SMB 端口、包数达标、SVM 置信度高达 0.91，只要 LLM 置信度 ≥ 0.8，守卫引擎就不会覆盖结果。

这种设计平衡了自动化与人工干预的关系：当 LLM 有足够把握时，系统信任语义理解；当 LLM 犹豫时，统计信号和已知攻击模式提供额外的安全网。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L49-L50), [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L72-L87)

## 实现细节与鲁棒性设计

### 不可变数据处理

守卫引擎的核心函数 `apply_guardrails` 严格遵循函数式编程原则，返回输入字典的**浅拷贝**而非修改原对象。代码中的 `result = dict(classification)` 创建新字典，所有字段修改都在副本上进行。测试用例 `test_guardrails_return_new_dict` 明确验证了这一契约：即使规则触发并修改了 `final_label`，原始 `classification` 字典的 `final_label` 字段保持不变。

这一设计对调试和审计至关重要：下游组件可以通过比较原始分类与守卫后结果，明确识别哪些流量经过了规则覆盖，覆盖原因是什么。同时，它也简化了测试逻辑——每个测试用例都可以从已知的初始状态开始，无需担心状态污染。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L36-L38), [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L133-L151)

### 缺失字段优雅降级

边缘计算环境中，数据缺失是常态而非异常。守卫引擎在提取五元组和流元数据时使用了防御性编程：

```python
five_tuple = flow.get("five_tuple") or {}
flow_metadata = flow.get("flow_metadata") or {}
dst_port = int(five_tuple.get("dst_port") or 0)
packet_count = int(flow_metadata.get("packet_count") or 0)
```

这种链式默认值处理确保了即使 `flow` 字典为空、`five_tuple` 键缺失或值为 `None`，代码也不会抛出异常，而是退化为合理的默认值（端口 0、包数 0）。测试用例 `test_guardrails_handle_missing_fields_gracefully` 验证了空字典输入时引擎仍能正常工作并返回原始结果。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L40-L44), [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L200-L218)

### 非候选跳过优化

守卫引擎在函数开头检查 `guardrail_candidate` 标志位，若为 `False` 则立即返回，跳过所有规则匹配逻辑。这一优化避免了无意义的计算开销：对于 LLM 已明确判定为 `Exploit`、`C2`、`Malware` 等威胁标签的结果，守卫引擎不会浪费 CPU 周期去检查 SMB 端口或扫描信号。

测试用例 `test_guardrails_skip_when_not_candidate` 验证了这一行为：即使流量完全符合 SMB 攻击模式（445 端口、10 个包、SVM 置信度 0.91），只要 `guardrail_candidate=False`（因为 LLM 已判定为 `Exploit`），守卫引擎就不会介入。

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L39-L41), [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L89-L105)

## 集成管道与数据流

守卫引擎在边缘智能体的检测管道中位于 LLM 分类之后、事件聚合之前。主流程代码展示了这一集成：

```python
# 解析 LLM 响应
classification = tokenizer.parse_llm_response(content)

# Apply guardrails — may override final_label for risky flows
classification = apply_guardrails(
    flow={
        "five_tuple": flow.five_tuple.to_dict(),
        "flow_metadata": {"packet_count": flow.packet_count},
    },
    classification=classification,
    svm_confidence=anomaly["svm_confidence"],
)
```

守卫后的 `classification` 字典包含了契约层定义的所有标准字段（`llm_raw_label`、`llm_confidence`、`final_label`、`final_reason`、`parse_status`、`guardrail_candidate`、`evidence_signals`）以及守卫层新增的 `guardrail_adjusted` 标志。这些字段随后被组装到威胁信息结构中，传递给下游的事件聚合器。

Sources: [main.py](edge-agent/app/main.py#L588-L599)

### 字段映射与下游消费

守卫引擎输出的字段被映射到威胁对象的 `classification` 子结构中：

```python
"classification": {
    "primary_label": classification.get("final_label", "Unknown"),
    "confidence": classification.get("llm_confidence", anomaly["svm_confidence"]),
    "llm_raw_label": classification.get("llm_raw_label", "Unknown"),
    "llm_confidence": classification.get("llm_confidence"),
    "final_label": classification.get("final_label", "Unknown"),
    "final_reason": classification.get("final_reason", ""),
    "parse_status": classification.get("parse_status", "ok"),
    "guardrail_candidate": classification.get("guardrail_candidate", False),
    "guardrail_adjusted": classification.get("guardrail_adjusted", False),
    "evidence_signals": classification.get("evidence_signals", []),
}
```

这种字段映射设计保留了完整的审计链：`llm_raw_label` 记录 LLM 原始判断，`final_label` 记录最终结果（可能被守卫覆盖），`guardrail_adjusted` 标识是否发生过覆盖。下游的事件聚合器可以根据 `guardrail_adjusted` 标志对守卫覆盖的威胁进行特殊处理，例如提高优先级或标记为"需人工复核"。

Sources: [main.py](edge-agent/app/main.py#L602-L622)

## 测试覆盖与质量保证

守卫引擎的测试套件实现了完整的边界条件覆盖，包括正常触发、边界条件不触发、非候选跳过、空值处理等多个维度。测试设计遵循 Given-When-Then 模式，每个用例都有明确的描述字符串说明验证意图。

测试覆盖矩阵展示了各规则的测试点分布：

| 规则 | 触发验证 | 边界不触发验证 | 空值验证 |
|-----|---------|--------------|---------|
| SMB 模式 | ✓ 端口+包数+SVM 置信度组合 | ✓ 非端口/少包/低 SVM | - |
| 扫描模式 | ✓ 信号关键词+SVM 置信度 | - | - |
| SVM 强冲突 | ✓ 高 SVM+低 LLM 置信度 | - | - |
| 高置信度保护 | - | ✓ 高 LLM 置信度不变 | - |
| 非候选跳过 | - | ✓ 非候选直接返回 | - |
| 数据不可变 | ✓ 原始对象未修改 | - | - |
| 缺失字段 | - | - | ✓ 空字典不崩溃 |

测试套件还验证了多个"负面案例"——确保规则不会在不该触发时误触发。例如 `test_guardrails_do_not_override_when_not_smb_port` 验证了非 445 端口的流量即使其他条件都满足也不会被规则一覆盖，而 `test_guardrails_do_not_override_when_svm_low` 验证了低 SVM 置信度时规则不会触发。

Sources: [test_classification_guardrails.py](edge-agent/tests/test_classification_guardrails.py#L1-L218)

---

**延伸阅读**：守卫纠偏规则引擎是结构化分类契约的下游消费者。要完整理解分类管道，建议按顺序阅读 [结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji) 了解 LLM 响应解析机制，本文档理解守卫纠偏逻辑，最后阅读 [事件聚合与威胁叙事](19-shi-jian-ju-he-yu-wei-xie-xu-shi) 了解覆盖结果如何被聚合成完整的事件报告。对于 SVM 统计模型的特征工程细节，可参考 [32 维特征向量工程](15-32-wei-te-zheng-xiang-liang-gong-cheng)。如需了解 SVM 置信度如何影响规则触发阈值，请参阅 [SVM 模型训练与优化](16-svm-mo-xing-xun-lian-yu-you-hua)。