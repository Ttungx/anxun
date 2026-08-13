---
name: ms02-edge-model-runtime-integration-research
description: MS-02 模型运行时接入所需事实摘要
type: research
status: resolved
updated_at: 2026-08-13
---

# MS-02 Research：模型运行时接入

旧多路径方案的完整调用链和证据表见[归档研究](../archive/ms02/research-full.md)；其中路由、融合与 cutover 已顺延至 MS-03。

## 已核验事实

- MS-01 已接受 USTC `SEQ_CLS` offline ModelPackage：id=`minicpm5-1b-ustc-seqcls-v1`，`default_enabled=false`，`production_claim=false`。
- ModelPackage verifier 已能检查 manifest、内容哈希和 base/tokenizer identity；不匹配必须阻止启动。
- RTX 4060 BF16 实测 batch=8、p50/p95=`650/684ms`、吞吐约 `12.17 flows/s`、峰值显存约 `2.20GB`，足以做本地 bounded replay，不证明生产时延。
- 当前 `central-edge-model-service` 是 CausalLM/OpenAI-compatible 生成式代理，不能加载 PEFT `SEQ_CLS` adapter；复用其 `/v1/chat/completions` 会混淆任务契约。
- Edge 已有 `ClassificationModelClient` seam；重依赖不得进入 edge-agent runtime，判别式推理应位于独立 provider 进程。
- EventPackageIn v1 与现有 SVM/生成式检测路径无需因旁路接入而改变。

## 已接受方向

- 新增独立、task-scoped `SEQ_CLS` provider；默认不启动，当前生成式 provider 保持原样。
- provider 接收版本化 canonical flow observation，在服务端使用训练同源 materializer，返回 ModelPrediction，不返回 verdict。
- Edge 以版本化纯函数把 ModelPrediction 映射为 `shadow_only` Signal；原始最大 softmax 只标注为 `uncalibrated_softmax`，`calibration_status=unestablished`。
- 未建立校准和风险映射前，Signal 不进入安全裁决、Event admission 或告警阈值；失败只产生旁路状态，不得伪造 `Normal`。
- MS-02 只验证接入、隔离和资源事实；Router/Fusion/Behavior/OOD、生产 shadow/canary/cutover 由 MS-03 决策。

## 证据限制

- USTC 结论仍只是 same-source proxy-group-isolated 的 `Method-Reproduced`，没有 capture-isolated 或真实网络生产证据。
- `SEQ_CLS` 没有可接受的概率校准或安全 abstention；本阶段不设置阈值式生产门。
- p99、并发 queue、审计采样和 cutover 预算必须由 MS-02 bounded replay 与 MS-03 场景研究产生，不能从 A10 训练利用率反推。
