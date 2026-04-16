---
name: demo-classification-credibility-design
description: 将探微当前“链路可跑但分类不可信”的检测结果升级为“演示可信”的混合分类链路设计
type: project
status: proposed
updated_at: 2026-04-16
reason_active: 当前真实样本已能端到端跑通，但控制台主结论仍会出现大面积 `Normal` 误判，直接损伤项目演示可信度
---

# Demo Classification Credibility Design

## Goal

将当前探微项目的效果目标从“链路稳定可运行”升级为“首屏结论可信、可讲述、可演示”。

本轮唯一主目标不是追求学术意义上的最优分类精度，而是优先解决以下问题：

- 真实 demo 样本在控制台首屏不能再出现明显离谱的 `Normal` 结论
- `console` 与 `central-agent` 必须对同一 edge 的主风险结论保持一致
- 首屏需要呈现少量可解释的攻击事件，而不是大量噪声流记录
- 当模型不稳定时，系统必须优先保守地落到 `Suspicious` 或待确认恶意结论，而不是轻率给出 `Normal`

## Context

当前仓库已经完成以下能力闭环：

- `console -> edge-agent -> svm-filter-service / llm-service` 能完成真实样本检测
- `edge-agent -> central-agent` 已能同时上报 `report` 与 `event`
- `multi-edge` 模式下已经可以形成 `1 个 llm-service + 3 个 edge-agent`
- `central-agent` 和 `console` 已能展示 `edge1 / edge2 / edge3`

当前多 edge 还有一个需要明确纠偏的架构语义：

- 校园场景里的 `edge-agent` 应代表不同物理区域或不同网络边界的独立边缘节点
- 单个测试样本默认只应投递到一个被明确选中的 edge
- 将同一个样本同时发往多个 edge 只应作为显式的“广播/压测/对比验证”模式存在
- `central-agent` 的职责是汇聚与关联，不是把一个检测任务复制分发到所有 edge

但当前“效果”层面存在一个非常明显的问题：

- `永恒之蓝.pcapng` 之类真实样本可产出几十条 threat
- 中心侧最新报告中这些 threat 的 `title` 会大面积落成 `Normal`
- 这种结果即使链路完全稳定，也会让整个 demo 显得不可信

当前根因不是单点故障，而是分类链路整体设计偏脆弱：

1. `TrafficTokenizer` 当前使用自由文本提示，输出缺少严格结构约束
2. `parse_llm_response()` 仅通过关键词包含做标签解析，极易被 instruction echo、否定句和杂散词误导
3. SVM 放出的异常流会直接进入逐流 threat 展示，缺少事件级聚合，噪声会淹没有价值的主结论
4. 控制台目前更像展示“原始异常流列表”，而不是展示“一个可信的攻击故事”

因此，本轮要解决的不是“模型为什么不够聪明”，而是“如何用工程化手段把模型、规则和展示整合成可信演示结果”。

## Non-Goals

本轮设计明确不包含以下内容：

- 重训或微调 SVM / LLM 模型
- 更换更大模型或引入新的外部模型服务
- 建立完整 SOC 级研判体系
- 对整个控制台做大规模视觉重设计
- 以降低全部误报为目标的算法层优化
- 让中心侧或控制台直接消费原始 `pcap/payload`
- 默认把一个测试样本自动广播到全部 `edge-agent`

这些能力后续都可以继续演进，但不进入当前交付范围。

## Recommended Approach

采用“混合可信链路”方案：

`SVM 异常流 -> LLM 严格结构化判断 -> guardrail 兜底修正 -> 事件级聚合 -> 分层展示`

推荐该方案的原因是：

- 它符合“允许工程兜底”的约束
- 它比单纯改 prompt 更稳定
- 它比仅在前端遮掩明细更诚实，可同时改善 edge / central / console 的一致性
- 它可以在不重做底层算法的前提下，最快把 demo 拉到“看起来靠谱、能解释”的状态

### Alternative 1: Prompt-Only Improvement

只调整 prompt 和输出格式，尽量减少规则后处理。

优点：

- 代码改动更小
- 更保留模型原生判断

缺点：

- 无法稳定拦住明显离谱的 `Normal`
- 遇到模型回复跑偏、输出不规范时仍然脆弱

### Alternative 2: UI-Only Presentation Fix

底层分类链路先不动，只在 `console` 聚合展示、隐藏噪声。

优点：

- 见效最快

缺点：

- central / console / edge 三方结论仍会失真
- 展示可信度建立在“遮蔽问题”上，不适合继续扩展

## Architecture Changes

### 1. LLM Output Contract Tightening

当前模型输出是自由文本，随后用弱规则解析；本轮需要将它收紧为严格结构化输出。

推荐输出结构：

```json
{
  "label": "Exploit",
  "confidence": 0.86,
  "rationale": "SMB flow shows exploit-like behavior toward port 445.",
  "evidence_signals": ["dst_port_445", "smb_like_payload", "burst_attempts"]
}
```

约束要求：

- 仅允许固定标签集合：`Malware`, `Exploit`, `C2`, `Scan`, `DDoS`, `Suspicious`, `Normal`
- 输出必须是单个 JSON 对象
- 任何额外自然语言都视为格式错误
- 对于无法确认的流，模型必须返回 `Suspicious`，而不是默认 `Normal`

这一步的目标不是让模型“更聪明”，而是让输出可被稳定消费。

### 2. Guardrail Correction Layer

在 LLM 输出之后增加一层轻量 guardrail，仅负责拦截演示中绝不能出现的明显错误。

该层不替代模型，只执行以下几类兜底：

- 若模型输出为空、非 JSON、字段缺失或标签不在白名单内，最终标签降级为 `Suspicious`
- 若 LLM 给出 `Normal`，但流命中特征非常强的高风险模式，则禁止最终落成 `Normal`
- 若 SVM 已判异常，且 LLM 给出 `Normal` 但置信度不足，则优先转为 `Suspicious`
- 若 LLM 与 guardrail 冲突，必须保留“原判”和“修正后标签”以便审计

初始 guardrail 只覆盖少量高价值、高确定性信号，例如：

- 目的端口 `445` 且流行为接近 SMB/横向利用
- 短时间爆发式扫描或探测行为
- 明显的重复连接、失败重试、端口探测模式

### 3. Event Aggregation Layer

当前 threat 是逐流产出的，这导致控制台很容易显示几十条甚至上百条噪声 threat。

本轮新增事件级聚合层，将相近 threat 收敛成少量“攻击事件”：

- 聚合维度：目标端口、时间窗口、源/目标组合、最终标签、关键证据模式
- 聚合结果：`incidents`
- 每个 incident 代表一个可讲述的恶意行为片段，而不是一条单独流

推荐 incident 结构：

- `incident_id`
- `headline`
- `final_label`
- `risk_level`
- `confidence_band`
- `supporting_threat_count`
- `top_evidence_signals`
- `affected_assets`
- `primary_five_tuples`
- `rationale`

这样首屏可以从“91 条 threat”收敛到“少量疑似攻击事件”。

### 4. Presentation Layering

控制台默认视角从 `threats` 切换为 `incidents`：

- 首屏展示事件级主结论
- 次级视图再展开到 threat 级明细
- 明细保留原始异常流，便于追溯

推荐首屏字段：

- 攻击类型
- 风险等级
- 主结论摘要
- 关键证据 2 至 3 条
- 涉及资产 / 端口
- 影响流数

### 5. Test Entry Semantics for Multi-Edge Topology

为了让项目架构和“校园多区域边缘节点”的设想一致，测试入口必须显式区分“定向上传”与“广播上传”。

默认行为应为：

- 控制台上传测试流量时，操作者必须能够选择目标 `edge-agent`
- 单次上传默认只会在一个 edge 上创建检测任务
- 返回结果、状态轮询和最终展示都必须绑定该 `edge_id`

只有在显式启用管理员模式时，系统才允许把同一个样本广播到多个 edge，用于以下目的：

- 多节点压测
- 同样本对比验证
- 演示多 edge 并发共享一个 `llm-service`

该广播模式必须具备两个约束：

- 默认关闭，且在 UI 和接口语义上与普通检测入口明确区分
- 结果展示必须清楚标出这是“多 edge 对比/压测任务”，而不是普通校园边缘检测任务

这意味着本轮后续实现不能继续维持“只有一个固定 `EDGE_AGENT_URL` 的默认上传语义”，而应逐步演进为：

- 支持 edge 列表发现或配置
- 支持按 edge 定向发起检测
- 可选支持显式多 edge 广播
- 所有检测任务在结果里都带上明确的 `edge_id`

### 6. Result Contract Extension

为避免“只在前端聚合”，需要在结果结构中显式增加分层信息：

- 保留 `result.threats`
- 新增 `result.incidents`
- 对 threat 增加以下字段：
  - `llm_raw_label`
  - `llm_confidence`
  - `guardrail_adjusted`
  - `final_label`
  - `final_reason`

这样 edge、central、console 都能消费同一套可信结果，而不是各自猜测。

## Error Handling

### LLM Output Errors

- 非 JSON 输出：标记为 `parse_failed`
- JSON 缺字段：标记为 `parse_incomplete`
- 标签非法：标记为 `invalid_label`
- 上述情况最终统一降级到 `Suspicious`

### Guardrail Overrides

- 若 guardrail 拦截 `Normal` 并修正标签，必须保留 `overruled_by_guardrail`
- 最终结果中同时记录 LLM 原判和修正后的最终标签

### Service Degradation

- 若 LLM 服务超时或异常，任务不应失败；系统应落成保守研判结果
- 控制台应提示“模型判断未完全可用，已采用保守结论”
- 若聚合层失败，回退到精简 threat 摘要，而不是页面空白

## Testing Strategy

本轮测试重点应放在“演示可信度契约”，而非纯单元覆盖率。

### Contract Tests

- LLM 输出合法 JSON 时能被稳定解析
- 非 JSON / 无效 JSON / 非法标签时会正确降级到 `Suspicious`
- 命中高风险 guardrail 的流不会最终落成 `Normal`

### Aggregation Tests

- 多条相似 threat 能聚为单个 incident
- incident 的主结论、证据与 threat 明细保持一致
- incident 数量显著少于原始 threat 数量

### End-to-End Demo Tests

至少覆盖 `data/test_traffic/demo_show/永恒之蓝.pcapng`：

- 控制台首屏主结论不能是 `Normal`
- 首屏展示应为少量 incident，而不是数十条同级 threat
- `central-agent` 与 `console` 对主风险结论一致
- 当模型输出异常时，系统会退到 `Suspicious` 而非 `Normal`

### Multi-Edge Entry Tests

- 单次普通上传必须只命中一个被选中的 edge
- 未启用广播模式时，其余 edge 不应创建检测任务
- 启用广播模式时，系统必须显式返回被投递的 edge 列表
- 控制台结果页必须能区分“单 edge 检测”与“多 edge 广播对比”

## Acceptance Criteria

本轮完成的判断标准如下：

1. `永恒之蓝.pcapng` 首屏主结论不再是 `Normal`
2. 控制台默认展示少量 incident，而不是直接铺开全部 threat
3. 每个 incident 都包含：
   - 攻击类型
   - 风险等级
   - 原因摘要
   - 关键证据
4. 当 LLM 不稳定或输出非法时，系统会稳定降级到 `Suspicious`
5. `central-agent` 和 `console` 对同一 edge 的主风险结论一致
6. 默认测试上传必须只能命中一个被选中的 edge
7. 多 edge 广播只能在显式启用时发生

## Implementation Boundary

本轮只做与“演示可信”直接相关的最小闭环：

- 收紧 LLM 输出格式
- 替换脆弱解析器
- 加入最小 guardrail
- 新增 incident 聚合
- 调整 console 默认展示层次
- 补正测试入口的多 edge 语义，支持按 edge 定向上传
- 用真实 demo 样本验收

明确不在本轮中顺手做的事情：

- 深入重构整个检测算法
- 扩展到所有流量样本类型的普适最优效果
- 全量重新设计 central 研判模型
- 大规模 UI 重写

## Risks

### Risk 1: Guardrail 过强导致“看起来太人工”

缓解方式：

- 明确保留 `llm_raw_label` 与 `final_label`
- 仅对极少数高确定性信号做兜底

### Risk 2: Incident 聚合把不同攻击揉在一起

缓解方式：

- 初始聚合维度保守
- 优先“少量合理合并”，不追求激进压缩

### Risk 3: Console 与 Central 消费层不同步

缓解方式：

- 将 `incidents` 放入统一结果契约
- 禁止只在某一层前端单独拼装展示结论

## Follow-Through

在本设计得到确认后，下一步应进入实现计划阶段，拆分为：

1. LLM 结构化输出与解析契约
2. Guardrail 判定层
3. Incident 聚合层
4. Console 消费与展示切换
5. 多 edge 测试入口语义修正
6. 真实样本验收路径
