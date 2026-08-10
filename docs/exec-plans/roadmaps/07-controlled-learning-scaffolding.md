---
name: ms07-controlled-learning-scaffolding
description: 建立隔离回流、lineage、challenger 与模型晋升回滚脚手架
type: milestone
status: planned
updated_at: 2026-08-05
---

# MS-07：受控学习脚手架

## 可验证结果

系统能把 outcome、correction 和调查产物保存为有来源、有证据状态、可隔离、可重放的 Learning Candidate，并演练数据/模型 challenger、评估、promotion 和 rollback；生产运行时仍不自动训练或自我更新。

## 激活条件

本 Milestone 属于未来范围。只有 MS-00–MS-06 稳定、Edge 引用可回连原始受控流量表示、数据治理边界明确且存在足够高质量 outcome 时才激活。

MS-F0 只提供通用 immutable artifact/hash/lineage 验证原语，不满足本激活条件，也不实现 Learning Candidate 状态或 promotion。

## 范围

- Edge Model、Central Investigator、Institutional Knowledge、Deterministic Policy 四条独立学习链；
- Unverified、Corroborated、Outcome-Grounded、Benchmark-Approved 证据状态；
- Central outcome 到 Edge 原始引用和 canonical traffic representation 的受控回连；
- TrafficLLM-compatible materialization、dataset/model lineage 和不可变快照；
- challenger/champion、冻结评估、shadow/canary、promotion 和 rollback 契约；
- 污染、重复、撤销、过期和保留期治理。

## 非目标

- 不实现生产模型在线自更新；
- 不把单模型自我纠正、agent 共识或未验证人工意见直接作为真值；
- 不把 Central 数据库中的摘要直接当作 TrafficLLM 训练输入；
- 不把四条学习链合并成一个自动反馈循环。

## JIT Research 问题

- 哪些 outcome 可重新连接受控 Edge 流量，哪些只能用于 Central Eval？
- Learning Candidate 的撤销、去重、证据晋升和 retention 如何治理？
- materializer 如何保持 TrafficLLM 输入、tokenizer 和任务语义兼容？
- 数据污染、标签泄漏、恶意反馈和模型退化如何进入红队与回滚演练？
- promotion 门需要哪些冻结基准、shadow/canary 和责任授权？

## 退出门

- 任一 candidate 可追溯到来源、证据状态、版本、授权和使用记录；
- Edge 训练材料只能在受控流量域生成，Central 不持有原始流量；
- 冻结数据集和 ModelPackage 可重复构建、比较、拒绝和回滚；
- 恶意/错误 correction 不会直接污染生产训练集或 M3 institutional knowledge；
- 完成一次不触发生产自动训练的 promotion/rollback 演练；
- 未获得 Shadow-Validated 证据时不宣称持续学习带来生产提升。

## 风险与回滚

最大风险是反馈污染和不可逆模型漂移。所有链路默认隔离，promotion 显式授权，生产包不可变；任何 lineage 断裂都阻止晋升。若现场数据不足，本 Milestone 保持 planned，不用模拟数据伪造闭环价值。

## 晋升位置

通过后更新 learning、model governance、数据保留、安全和运维真源；训练参数和实验结果继续保留在版本化 Research/Validation 工件。
