中心研判闭环测试是验证中心智能体（Central Agent）案件复核流程完整性和正确性的关键测试体系。该测试覆盖从事件接入、案件编排、LLM 分析、证据回拉、动作下发到最终结案的全流程闭环，确保中心侧能够准确纠正边缘侧的分类错误，形成高质量的安全研判闭环。

## 测试架构与职责边界

中心研判闭环测试聚焦于 **中央智能体** 的核心职责——接收边缘侧上报的结构化威胁情报，进行跨边缘关联分析，通过 LLM 复核边缘分类标签，必要时请求更多证据或下发追踪动作，最终形成经过人工确认或自动纠正的案件结论。测试架构分为三层：**存储层测试**验证案件数据持久化和时间线完整性；**复核逻辑测试**验证 ReviewLoop 的分支决策和边缘交互；**API 契约测试**验证端到端的数据流转换和错误处理。

存储层测试通过 `ReportStore` 封装 SQLite 持久化，确保案件、事件、时间线条目和纠正记录的原子写入和查询一致性。复核逻辑测试依赖 `FakeStore` 模拟存储层，隔离外部依赖，专注验证 `ReviewLoop` 的决策分支。API 契约测试通过 FastAPI TestClient 和真实存储实例，验证 HTTP 接口的数据验证、错误响应和业务流程串联。所有测试均遵循 **单职责原则**，每个测试用例只验证一个业务决策点，避免断言爆炸。

Sources: [test_case_store.py](central-agent/tests/test_case_store.py#L1-L140), [test_review_loop.py](central-agent/tests/test_review_loop.py#L1-L100), [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L1-L100)

## 案件存储层测试

案件存储层是中心研判闭环的数据基础，负责案件全生命周期的状态管理和时间线索引。`ReportStore` 实现了四个核心表：`reports` 存储边缘上报的结构化情报；`cases` 存储案件元数据和状态；`case_events` 存储案件关联的原始事件；`case_timeline` 存储案件处理过程中的所有关键动作（event_ingested、context_requested、edge_action_dispatched、case_reviewed 等）。存储层测试验证以下关键属性：**原子性**确保事件插入同时创建案件和首条时间线；**一致性**确保纠正记录关联的案件和事件必须存在；**时间戳规范化**确保所有时间戳统一转换为 UTC ISO 格式便于排序；**标识符验证**确保 event_id、edge_id、flow_id 等关键字段非空且类型正确。

测试用例 `test_insert_event_creates_case_and_latest_timeline_entry` 验证事件插入的副作用：当边缘上报一个新事件时，存储层自动创建案件，状态初始化为 "new"，并在时间线添加 `event_ingested` 条目。测试用例 `test_insert_correction_rejects_missing_case_or_event` 验证纠正记录的外键约束：尝试向不存在的案件或事件插入纠正记录时抛出 `ValueError`，防止孤儿数据。测试用例 `test_insert_event_normalizes_timestamps_to_utc_for_stable_sorting` 验证时间戳规范化：无论输入使用 `+08:00` 还是 `-05:00` 时区，存储层统一转换为 UTC 时间，确保时间线查询的确定性排序。

```python
# 存储层测试验证案件创建和时间线完整性
def test_insert_event_creates_case_and_latest_timeline_entry(self):
    event = self._event_payload()
    created = self.store.insert_event(event)
    case = self.store.get_case(created["case_id"])
    timeline = self.store.list_case_timeline(created["case_id"])
    
    self.assertEqual(case["status"], "new")
    self.assertEqual(case["edge_ids"], ["edge-a"])
    self.assertEqual(timeline[-1]["entry_type"], "event_ingested")
```

Sources: [test_case_store.py](central-agent/tests/test_case_store.py#L39-L62), [storage.py](central-agent/app/storage.py#L43-L106)

## 复核闭环决策测试

复核闭环的核心逻辑封装在 `ReviewLoop` 类中，实现了一个状态机驱动的决策流程。`review_case` 方法接收案件 ID，从存储层加载案件和事件，构建关联摘要，根据边缘标签、证据充分性和 LLM 分析结果决定执行以下分支之一：**request_more_context**（请求更多证据）、**confirm**（确认边缘标签）、**correct**（纠正边缘标签并记录纠正）。测试通过模拟 `FakeStore`、`AsyncMock` 的 `EdgeClient` 和 `LLMClient`，隔离外部依赖，专注验证决策逻辑的正确性。

测试用例 `test_review_requests_more_context_and_dispatches_increase_observation` 验证证据不足时的决策路径：当边缘标签为 "Botnet"（高置信度 0.94），但 `available_levels` 包含 "summary_plus" 和 "correlated_flows" 时，复核闭环判断需要更多证据，调用 `edge_client.request_context` 请求证据，同时调用 `edge_client.dispatch_action` 下发 `increase_observation` 动作，并在时间线记录 `context_requested` 和 `edge_action_dispatched` 条目。测试断言 LLM 分析未被调用，决策结果为 "request_more_context"。

测试用例 `test_review_writes_correction_when_central_changes_label` 验证标签纠正的完整流程：当边缘标签为 "Botnet"，但 LLM 分析返回 final_label 为 "C2"（命令控制），置信度 0.96 时，复核闭环调用 `store.resolve_case` 更新案件状态，在时间线添加 `case_reviewed` 条目（decision: "correct"），并调用 `store.insert_correction` 记录纠正详情（包括边缘标签、中心标签、纠正原因、初始证据摘要、检索上下文摘要、模型版本等）。测试断言纠正记录正确保存到数据库，且可以通过 `list_corrections` 查询。

```python
# 复核闭环验证标签纠正和时间线记录
async def test_review_writes_correction_when_central_changes_label(self):
    store = FakeStore(event_edge_label="Botnet", available_levels=["summary_plus"])
    llm_client = AsyncMock()
    llm_client.analyze.return_value = {
        "provider_response_id": "resp-001",
        "model": "gpt-4o-mini",
        "analysis": {
            "final_label": "C2",
            "confidence": 0.96,
            "reason": "Cross-edge evidence indicates C2 beaconing pattern.",
        },
    }
    edge_client = AsyncMock()
    loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)
    
    result = await loop.review_case("case-001")
    
    self.assertEqual(result["decision"], "correct")
    self.assertEqual(result["final_label"], "C2")
    self.assertEqual(store.corrections[0]["central_label"], "C2")
    self.assertEqual(store.timeline[-1]["entry_type"], "case_reviewed")
```

Sources: [test_review_loop.py](central-agent/tests/test_review_loop.py#L101-L230), [review_loop.py](central-agent/app/review_loop.py#L58-L150)

## 证据回拉与动作下发测试

证据回拉和动作下发是中心与边缘交互的关键机制，测试验证 `EdgeClient` 的 HTTP 请求构建、错误处理和安全验证。`request_context` 方法向边缘节点发送 GET 请求到 `/api/v1/events/{event_id}/context`，携带 `evidence_id` 和 `level` 参数，边缘节点返回结构化的证据文档（如 `summary_plus` 级别的包计数、会话统计等）。`dispatch_action` 方法向边缘节点发送 POST 请求到 `/api/v1/actions`，携带动作类型（`increase_observation` 或 `track_entity`）、案件 ID、事件 ID 和自定义载荷。

测试验证 `EdgeClient` 的安全约束：**标识符验证**确保 edge_id 符合正则 `^[A-Za-z0-9_-]{1,128}$`，防止路径遍历和注入攻击；**超时控制**通过 `EDGE_CLIENT_TIMEOUT_SECONDS` 环境变量配置默认 10 秒超时；**错误映射**将边缘节点的 HTTP 错误（如 404、503）转换为标准化的 HTTPException，包含 `error_code` 和 `message` 字段，便于上层统一处理。测试通过模拟 `httpx.AsyncClient` 的响应，验证成功路径和各种错误场景。

Sources: [edge_client.py](central-agent/app/edge_client.py#L31-L120), [test_review_loop.py](central-agent/tests/test_review_loop.py#L74-L99)

## API 接口契约测试

API 接口测试验证中心智能体对外暴露的 HTTP 接口的数据验证、错误处理和业务流程串联。测试通过 `tempfile.TemporaryDirectory` 创建隔离的 SQLite 数据库，通过环境变量 `CENTRAL_AGENT_DB_PATH` 注入路径，确保每个测试用例独立运行。测试覆盖以下核心接口：**POST /api/v1/reports** 接收边缘上报的结构化情报；**POST /api/v1/events** 接收边缘上报的事件包；**GET /api/v1/cases** 查询案件列表；**GET /api/v1/cases/{case_id}** 查询案件详情（包括事件、时间线、关联摘要）；**POST /api/v1/cases/{case_id}/review** 触发案件复核；**GET /api/v1/corrections** 查询纠正记录列表。

测试用例 `test_create_event_and_review_case_round_trip` 验证端到端的复核流程：首先通过 `POST /api/v1/events` 创建事件，返回 `case_id`；然后通过 `POST /api/v1/cases/{case_id}/review` 触发复核，模拟 LLM 返回确认边缘标签的分析结果；最后通过 `GET /api/v1/cases/{case_id}` 查询案件详情，验证 `review` 字段包含 decision、final_label、final_confidence 等信息。测试断言决策为 "confirm"，表明中心侧确认了边缘侧的分类结果。

测试用例 `test_create_report_rejects_raw_payload_like_fields` 验证安全契约：边缘上报的结构化情报中禁止包含原始 PCAP 或载荷字段（如 `payload_hex`、`raw_pcap`），Pydantic 模型通过 `validate_structured_intel` 函数递归检查所有字典键，拒绝包含 `DENIED_INTEL_FIELDS` 中列出的字段名（包括各种大小写和下划线变体）。测试断言当输入包含 `payload_hex` 字段时，模型验证抛出 `ValueError`。

```python
# API 测试验证端到端复核流程和数据验证
def test_create_event_and_review_case_round_trip(self):
    async def run_test():
        payload = build_event_payload("edge1", "event-100")
        self.main.llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.89,
                    "reason": "Edge label already matches available evidence.",
                },
            }
        )

        created = await self.main.create_event(self.main.EventPackageIn(**payload))
        reviewed = await self.main.review_case(created.case_id)
        listed = await self.main.list_cases(limit=10)
        detail = await self.main.get_case(created.case_id)

        self.assertEqual(reviewed.decision, "confirm")
        self.assertEqual(detail.review["decision"], "confirm")
```

Sources: [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L150-L230), [main.py](central-agent/app/main.py#L92-L128)

## 契约治理测试

契约治理测试验证边缘智能体生成的上报数据结构是否符合中心智能体的 Pydantic 契约定义。测试通过动态加载边缘侧的 `report_mapper.py` 模块，调用 `build_edge_report_payload` 函数生成模拟的边缘上报数据，然后传递给中心侧的 `EdgeReportIn` 和 `EventPackageIn` 模型进行验证。测试确保边缘侧生成的 JSON 结构能够被中心侧正确解析，避免运行时契约不匹配导致的 400 错误。

测试用例 `test_edge_report_mapper_output_preserves_expected_contract_shape` 验证 `build_edge_report_payload` 函数生成的数据结构包含所有必填字段（如 `edge_id`、`report_id`、`intel.schema_version`），且嵌套结构符合预期（如 `intel.threats[0].threat_id`、`intel.context.analysis_constraints`）。测试用例 `test_forbidden_payload_like_fields_are_rejected_by_central_contract` 验证中心侧的安全拒绝机制：当边缘上报数据中包含 `payload_hex` 字段时，Pydantic 模型抛出 `ValueError`，确保原始载荷数据永远不会被上传到中心侧。

契约治理测试通过跨模块导入实现，体现了 **契约即文档** 的设计理念：边缘侧的 `report_mapper.py` 是数据生产者，中心侧的 `models.py` 是契约定义者，测试用例验证两者的一致性。这种测试模式能够在开发阶段及早发现契约不匹配问题，避免集成测试阶段的昂贵的调试成本。

Sources: [test_contract_governance.py](central-agent/tests/test_contract_governance.py#L150-L220), [security.py](central-agent/app/security.py#L12-L38)

## LLM 分析集成测试

LLM 分析集成测试验证中心智能体与外部 LLM 服务的交互契约和错误处理。`ExternalLLMClient` 封装了 OpenAI 兼容的 Chat Completions API，通过环境变量 `EXTERNAL_LLM_BASE_URL`、`EXTERNAL_LLM_API_KEY` 和 `EXTERNAL_LLM_MODEL` 配置服务端点和模型。测试通过 `AsyncMock` 模拟 LLM 响应，验证系统提示词的正确构建、请求载荷的 JSON 序列化、响应内容的解析和错误处理。

测试验证以下场景：**成功路径**模拟 LLM 返回 JSON 格式的分析结果，包含 `summary`、`findings`、`recommended_actions` 和 `confidence_notes` 字段，断言 `ExternalLLMClient.analyze` 返回的结构包含 `provider_response_id`、`model` 和 `analysis` 字段。**非 JSON 响应**模拟 LLM 返回纯文本响应，断言客户端将其包装为 `{"summary": raw_text, "findings": [], ...}` 结构，避免解析失败。**HTTP 错误**模拟 LLM 服务返回 503 或 429 错误，断言客户端抛出 HTTPException，包含 `error_code` 和 `message` 字段。**未配置场景**当环境变量未设置时，调用 `analyze` 方法抛出 HTTPException，error_code 为 "EXTERNAL_LLM_NOT_CONFIGURED"。

测试用例 `test_analyze_edge_and_network_use_llm_client_with_archived_reports` 验证 `/api/v1/edges/{edge_id}/analyze` 和 `/api/v1/network/analyze` 接口的 LLM 集成：首先创建多个边缘上报记录，然后调用分析接口，断言 LLM 客户端被调用，且传入的 `intel_bundle` 包含正确的边缘 ID 和上报数量。测试断言响应的 `scope` 字段为 "edge" 或 "network"，`analyzed_report_count` 字段反映实际处理的报告数量。

Sources: [llm_client.py](central-agent/app/llm_client.py#L31-L110), [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L98-L145)

## 测试覆盖与质量指标

中心研判闭环测试通过分层测试策略实现高覆盖率和快速反馈循环。**单元测试**覆盖存储层、复核逻辑和客户端封装的核心路径，执行时间小于 1 秒，适合开发阶段的持续集成。**集成测试**验证 API 接口的端到端流程，包括事件创建、案件复核和纠正记录查询，执行时间小于 3 秒。**契约测试**验证跨模块的数据结构一致性，确保边缘侧和中心侧的契约定义同步演进。所有测试均使用内存数据库或临时文件系统，避免测试之间的状态污染。

测试套件遵循 **FIRST 原则**：**Fast**（快速）测试通过模拟外部依赖实现毫秒级执行；**Independent**（独立）测试通过临时数据库和环境变量隔离，无共享状态；**Repeatable**（可重复）测试在任何环境下产生相同结果；**Self-validating**（自验证）测试通过断言自动判断通过或失败；**Timely**（及时）测试与生产代码同步编写，覆盖关键决策分支。测试覆盖率目标：存储层 100% 分支覆盖，复核逻辑 95% 分支覆盖，API 接口 90% 分支覆盖（排除罕见的错误路径）。

Sources: [test_bootstrap.py](central-agent/tests/test_bootstrap.py#L1-L38), [test_case_store.py](central-agent/tests/test_case_store.py#L1-L140)

## 测试执行与调试指南

中心研判闭环测试通过 `pytest` 或 `unittest` 运行器执行，支持单测试、测试文件和整个测试套件的灵活选择。开发环境执行测试前需确保已安装依赖：`pip install -r requirements.txt`，包括 `fastapi`、`httpx`、`pydantic` 等核心库。测试执行命令：`python -m pytest central-agent/tests/ -v` 显示详细输出，`python -m pytest central-agent/tests/test_review_loop.py::ReviewLoopTests::test_review_writes_correction_when_central_changes_label -v` 执行单个测试用例。

调试测试时，可通过在测试用例中插入 `import pdb; pdb.set_trace()` 启动交互式调试器，检查存储状态、时间线条目和纠正记录。对于异步测试，使用 `asyncio.run()` 包装协程调用，或在 `unittest.IsolatedAsyncioTestCase` 子类中使用 `await` 关键字。测试失败时，检查断言错误信息中的预期值和实际值差异，结合日志输出（通过 `logging.getLogger("central-agent")` 配置日志级别为 DEBUG）定位问题根因。

Sources: [test_review_loop.py](central-agent/tests/test_review_loop.py#L1-L50), [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L1-L80)

## 后续学习建议

中心研判闭环测试覆盖了中心智能体的核心业务逻辑，建议按照以下顺序深入学习相关主题：

- **[案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)** 了解 ReviewLoop 的完整业务流程和状态机设计
- **[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)** 深入理解 EdgeClient 的请求构建和安全验证机制
- **[端云协作契约测试](38-duan-yun-xie-zuo-qi-yue-ce-shi)** 学习边缘侧和中心侧的契约治理和跨模块验证策略