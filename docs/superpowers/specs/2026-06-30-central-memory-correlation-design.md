# Central 结构化记忆与关联检索设计

> 状态：Design Spec
>
> 目标：为 central-agent 建立一套面向网络流量安全场景的长期结构化记忆与关联检索机制，使不同时间到达的流 a / 流 b / 事件包能够在 central 侧被识别为同一行为链、同一案件或同一活动簇，而不是彼此孤立地被 LLM 单次判读。

## 1. 问题定义

当前 central 的输入是一次次独立的 event package / case snapshot。若流 a 先到、流 b 后到，且二者在实体、行为、时间或 IOC 上存在关联，系统必须能够：

1. 在第二次输入到来时找回第一次留下的结构化事实。
2. 在 case 级别而不是单 flow 级别做裁决。
3. 让 LLM 只处理被召回的高信号证据，而不是承担长期记忆职责。

这不是普通文本 RAG 问题。网络安全的关联主要来自实体、拓扑、时间序列、行为模式和案件历史，而不是自然语言相似度。

## 2. 设计原则

1. **状态显式化**：记忆必须落到可查询的结构化状态中，不能只存在于 prompt 或 LLM 隐式上下文里。
2. **关联先于裁决**：先做候选召回与案件归属，再让 LLM 判断。
3. **证据最小化**：central 只消费结构化情报和摘要，不接收 raw payload。
4. **可审计优先**：每次关联、合并、裁决都要能回放。
5. **渐进式降级**：检索失败时回退到保守裁决，而不是扩大上下文边界。
6. **边缘优先**：edge 负责就地分析与行为融合，central 负责横向关联与 second opinion。

## 3. 设计目标

1. 让 central 能够从单个事件出发，找回其历史上相关的结构化事实。
2. 让后到的流能够更新已存在的案件视图，而不是重复制造孤立 case。
3. 让案件裁决始终基于可回放的证据包，而不是不可见的 prompt 历史。
4. 让关联过程具备明确边界、明确解释和明确降级策略。

## 4. 非目标

以下内容不在本次设计范围内：

- 改变 edge 的本地检测主链。
- 引入 raw payload 上云。
- 让 central 自动执行全网综合研判。
- 用通用文本相似度替代网络语义关联。
- 把 LLM 变成长期事实存储或全库检索引擎。

## 5. 推荐架构

```text
edge behavior fusion
  -> structured event package
  -> central ingest
  -> normalize + fingerprint
  -> candidate retrieval
  -> case assignment / link / optional merge
  -> case view assembly
  -> LLM adjudication
  -> correction / timeline / relation writeback
```

central 的角色是“案件图谱上的裁决层”，不是“全局上下文容器”。

## 6. 结构化记忆模型

central 至少应维护四类记忆：

### 4.1 实体记忆

记录可稳定识别的实体：

- `edge_id`
- `case_id`
- `event_id`
- `flow_id`
- `session_id`
- `src_ip` / `dst_ip`
- `domain` / `host_id`
- `asset_id` / `user_id`
- IOC / hash / token fingerprint

### 4.2 行为记忆

记录流量行为特征，而不是原始包：

- 时间间隔分布
- burst / fanout / periodicity
- 协议与端口稳定性
- label / confidence 演化
- feature vector 或其摘要

### 4.3 案件记忆

记录案件级结论与复核历史：

- `case_id`
- `primary_event_id`
- `status`
- `final_label`
- `final_confidence`
- `resolution_reason`
- `case_reviewed` timeline
- correction record

### 4.4 关系记忆

记录可解释的关联边：

- `same_session`
- `shared_identity`
- `shared_ioc`
- `same_dst_ip`
- `same_domain`
- `similar_behavior_signature`
- `cross_edge_campaign`

每条关系应包含：

- `relation_type`
- `source_id`
- `target_id`
- `confidence`
- `evidence_paths`
- `created_at`

## 7. 关联与检索策略

### 7.1 候选召回优先级

检索必须是混合式的，优先顺序如下：

1. **强规则召回**：同 session、同 host、同 dst_ip、同 IOC、同 domain。
2. **行为召回**：相近周期性、burst、fanout、端口/协议稳定模式。
3. **案件图扩展**：从相关 event / entity 扩展到 case，再扩展到历史 correction。
4. **摘要相似度补充**：仅作为补充，不作为唯一来源。

### 7.2 召回结果形式

召回结果必须是可读、可审计的 case view，而不是原始全文堆叠：

- top-K 相关事件
- top-K 相关案件
- 每个候选的命中原因
- 相关关系边
- 最近一次裁决与修正摘要

### 7.3 关联决策

系统应区分三种结果：

1. **attach**：新事件归入既有案件。
2. **link**：新案件与历史案件建立软关联。
3. **merge**：仅在高置信、低歧义、可操作性明确时做硬合并。

默认策略应偏保守：优先 link 和 attach，merge 只在证据足够强时发生。

## 8. LLM 裁决边界

LLM 的职责只有三个：

1. 基于 case view 做确认、纠错或要求更多上下文。
2. 在已有证据基础上生成可审计的 reasoning。
3. 触发有限的工具调用，如补证、标记、回写。

LLM 不负责：

- 全库搜索
- 原始证据解析
- 长期记忆维护
- 跨案件图谱遍历

LLM 的输入应是紧凑的 case bundle：

- case header
- 当前 event package
- 相关历史案件摘要
- correlation summary
- recent timeline
- 已召回的高信号证据

## 9. 可靠性要求

1. **幂等 ingest**：相同 `event_id` 不可造成重复状态。
2. **顺序独立**：a 先到、b 后到时，b 到来后必须能重新解释 a。
3. **失败隔离**：单个案件失败不影响其他案件。
4. **审计保留**：合并前后都要保留关系与来源痕迹。
5. **降级可用**：检索不可用时，系统回退到保守裁决并记录 degraded 状态。
6. **手动兜底**：自动关联无法收敛时，保留人工复核入口。

## 10. 性能要求

1. ingest 路径必须轻量，不能等待大规模全库扫描。
2. 检索必须有边界，返回 top-K 而不是全量历史。
3. correlation 应该异步化或批处理化，不阻塞 edge 上报。
4. 案件视图组装应优先使用已有索引与摘要。
5. LLM 调用只发生在必要的 case 级决策点。

## 11. 与现有系统的关系

这份设计不改变以下红线：

- raw pcap / payload 不上云
- edge 必须可独立闭环
- central 不重跑 edge 的检测主链
- 全网研判不默认自动触发

它是在现有 `event package`、`case_timeline`、`correlation summary` 基础上，把 central 从“案件归档 + 单次判读”推进到“结构化记忆 + 关联检索 + 案件裁决”。

## 12. 验收标准

## 13. 设计结论

本次设计选择的是“结构化记忆 + 关联检索 + case view + LLM 裁决”的路径。  
它的核心判断是：网络安全场景中的跨流、跨时、跨 edge 关联必须由可查询的结构化状态完成，LLM 仅作为裁决器使用。  
这保证 central 保持可审计、可降级、可扩展，也与现有端侧优先架构边界一致。

1. 新事件到达时，central 能识别并复用历史案件中的相关结构化事实。
2. 对于后到的相关流，central 能更新案件视图而不是把它当成孤立样本。
3. 关联结果可以在 case timeline / relation history 中回放。
4. LLM 只消费被召回的 case view，不承担全局记忆职责。
5. 设计能够在不引入 raw payload 上云的前提下工作。
