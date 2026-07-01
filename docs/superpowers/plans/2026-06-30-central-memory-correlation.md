# Central 结构化记忆与关联检索实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 central-agent 从“单次 event/case 判读”升级为“结构化记忆 + 关联检索 + 案件裁决”系统，使后到的相关流能够复用前序证据、更新案件视图、并保持可审计与低带宽边界。

**Architecture:** 中央侧新增一层结构化 memory / relation / retrieval 能力：事件 ingest 先做规范化与候选召回，再决定 attach / link / merge；案件 review 只消费 case view bundle；LLM 仅负责裁决与补证。整个路径保留现有 edge 独立闭环、禁 raw payload 上云、工具调用审计的边界。

**Tech Stack:** 复用现有 central-agent 代码与测试栈，新增最小必要的数据结构、检索逻辑和回归测试。保持现有运行时约束与接口契约。

**第一性原理依据:** 网络攻击的关联性主要存在于实体、行为、时间与关系边，而不是单条流的局部语义。LLM 不应当承担长期记忆；它应该在被召回的结构化证据上做裁决。central 的本质价值是“把分散证据连成可解释的案件图谱”，不是“记住一切”。

---

## 范围说明

本计划只覆盖 central 的结构化记忆、关联检索、案件归属和裁决视图。

完成后，central 应具备以下能力：

- 新事件可以被检索到相关历史案件或事件。
- 同一行为链的后到流能够复用前序证据。
- 关联关系可以被审计、回放和测试。
- LLM 裁决输入始终是 case-level bundle，而不是全局长上下文。

---

## File Structure

| 文件 | 职责 | 动作 |
|------|------|------|
| `services/central-agent/app/memory_schema.py` | 结构化记忆与关系的归一化结构、关系类型枚举、case view 组装辅助 | Create |
| `services/central-agent/app/retrieval.py` | 候选召回、排序、attach/link/merge 决策 | Create |
| `services/central-agent/app/main.py` | ingest / review 路径接入 case view 与 retrieval | Modify |
| `services/central-agent/app/storage.py` | 增强事件 / 案件 / 关系存储与查询能力 | Modify |
| `services/central-agent/tests/test_memory_schema.py` | 结构化记忆模型测试 | Create |
| `services/central-agent/tests/test_retrieval.py` | 关联召回与 attach/link/merge 决策测试 | Create |
| `services/central-agent/tests/test_case_view.py` | case view 组装与裁决输入测试 | Create |

**设计原则:**

- 所有检索与关系决策都必须可解释，不能只返回“相似”。
- 召回必须有上限，默认只输出 top-K 候选。
- 关系优先保留为软链接；硬合并只在高置信条件下发生。
- 任何裁决输入都应能从 case timeline 与 relation history 回放。
- 设计应与现有 event package、retrieval handle、case_timeline 契约兼容。

---

## Task 1: 结构化记忆模型

**Files:**
- Create: `services/central-agent/app/memory_schema.py`
- Test: `services/central-agent/tests/test_memory_schema.py`

**为什么先做这个:** 没有统一记忆模型，就无法稳定表达实体、行为、案件与关系，也无法构建可测试的关联层。

- [ ] 定义 memory record 数据结构
- [ ] 定义 relation 类型与必要字段
- [ ] 定义 case view bundle 的最小字段
- [ ] 为结构化记忆模型补充测试

**验收:**

- 能表达事件、案件、关系、召回理由与裁决摘要。
- 结构体字段稳定、可序列化、可审计。
 - relation 与 case view 的字段应足以支撑后续回放与测试，不依赖隐式约定。

---

## Task 2: 关联召回与案件归属

**Files:**
- Create: `services/central-agent/app/retrieval.py`
- Modify: `services/central-agent/app/storage.py`
- Test: `services/central-agent/tests/test_retrieval.py`

**为什么这是核心:** 这是流 a / 流 b 不再孤立的关键。第二个事件到达时，系统必须能找到它和历史事实的关系，并给出 attach / link / merge 的明确决定。

- [ ] 为强规则召回写测试
- [ ] 为行为召回写测试
- [ ] 为 attach / link / merge 三种结果写测试
- [ ] 实现候选召回排序
- [ ] 实现保守默认的关联决策

**验收:**

- 新事件可找到相关历史案件。
- 相关性不足时不会误合并。
- 召回结果带解释字段。
 - attach / link / merge 的决策理由必须可从输入证据复现。

---

## Task 3: case view 组装与裁决输入

**Files:**
- Modify: `services/central-agent/app/main.py`
- Test: `services/central-agent/tests/test_case_view.py`

**为什么要单独拆出来:** LLM 不能直接吃全库历史，必须吃 case view bundle。case view 是“召回后的最小决策包”，它决定裁决质量和成本。

- [ ] 组装 case header / event / correlation / timeline
- [ ] 引入相关历史案件摘要
- [ ] 限制输入规模为 top-K 证据
- [ ] 为 review 路径补充 case view 测试

**验收:**

- `review` 路径只消费结构化 case view。
- 后到事件能推动 case view 更新。
- 输入规模受控，不退化为长上下文堆叠。
 - case view 应以 deterministic 规则构建，不依赖隐式 prompt 拼接顺序。

---

## Task 4: 审计、降级与性能边界

**Files:**
- Modify: `services/central-agent/app/storage.py`
- Modify: `services/central-agent/app/main.py`
- Modify: `docs/design-docs/architecture.md`（如需补充最终契约）
- Test: `services/central-agent/tests/test_retrieval.py`

**为什么必须做:** 关联检索不是越强越好，而是越可控越好。中心系统一旦失去审计和降级边界，就会把所有案件都拖进黑箱。

- [ ] 记录 relation writeback 与 merge 轨迹
- [ ] 为检索失败定义保守降级策略
- [ ] 为 top-K 召回和输入上限补测试
- [ ] 确保失败不影响 edge 闭环

**验收:**

- 任何关系变化都可回放。
- 检索异常时系统仍可保守裁决。
- 性能边界与输入边界有测试覆盖。
 - 失败路径必须显式标记 degraded，而不是静默吞掉召回结果。

---

## 回归验证

```bash
./scripts/test.sh
```

## 红线提醒

- 禁止 raw pcap / payload / packet window 上云。
- edge 必须可独立检测、独立上报、独立闭环。
- central 只能在结构化情报上做关联与裁决。
- LLM 不能替代关系数据库、索引和案件图谱。
