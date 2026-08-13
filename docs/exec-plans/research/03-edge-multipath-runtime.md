---
name: ms03-edge-multipath-runtime-research
description: MS-03 多路径闭环所需事实
type: research
status: resolved
updated_at: 2026-08-13
---

# MS-03 Research：多路径检测闭环

完整历史调用链见[归档研究](../archive/ms02/research-full.md)。本页只保留当前决策事实。

## 已核验事实

- 生产路径仍是 `SVM prediction=1 -> window -> generative model -> non-Normal threat` 硬级联。不足 3 包的 flow 不进 SVM；SVM 阴性只增加 `normal_flows_dropped`。
- Behavior 规则在 `incident_aggregator` 中于模型之后运行，看不到被 SVM 丢掉的观察。
- Guardrail 是 LLM 输出上的确定性覆盖，不是独立 Observation producer。
- MS-02 SEQ_CLS Signal 已是 `shadow_only` / `uncalibrated_softmax`，不得进入本阶段阈值裁决。
- EventPackageIn v1、`event_id` 与 409 幂等必须保持。`DeepAnalysisScheduler` 已有 queued/inflight/pending 守恒。
- 没有现场 capture 资产时，最高证据仍是 Scenario/Mechanics，不能宣称 Shadow-Validated。

## 已接受方向

- 先做 Observation 记账与 typed Signal，不改 Event wire。
- SVM 阴性、短流、provider 失败都留下可计数 disposition，禁止伪 `Normal`。
- Behavior 前移与 Fusion/cutover 分工作包；默认 shadow，生产输出不变直到 Validation。
- 五类 score 不互相平均。

## 证据限制

预算数值、审计采样率和 cutover 门必须预注册后由同输入 replay 产生，不能从 MS-01 离线 F1 反推。
