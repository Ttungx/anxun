# MiniCPM5-1B adapter pipeline

当前目录是唯一受维护的 Edge adapter 训练链。当前只训练 `encrypted-malware-traffic/v1` USTC 任务；Botnet、DoH 后续逐个启动，不训练统一七分类或 TrafficLLM 全任务包。

## 关键契约

- 根目录 `tanwei_traffic/` 是 canonical observation 与 deterministic views 的唯一轻量真源；Edge 和 training 共同消费。
- `ustc_flow.py` 与 `scripts/prepare_ustc_e0.py` 将上游 train+test packet rows 重建为双向 flow，再做 8:1:1 proxy-group split。
- `task_contract.py` 只监督 `task_id/raw_label/abstain`；不训练 verdict、Signal、confidence 或 rationale。
- `configs/minicpm5_train_chat_template.jinja` 把 MiniCPM5 no-think 前缀放在 prompt mask，只有 JSON 与 stop token 进入 generation mask。
- `scripts/audit_ustc_e0.py` 执行 token、forbidden-field 与 task-message parity 审计。
- `trainer.py` 只训练 q/k/v/o/gate/up/down projection LoRA，保存独立 adapter 和可审计 run report。
- `scripts/validate_adapter_artifact.py` 从磁盘重载基座和独立 adapter，校验 hash、target modules 与有限 logits。
- `scripts/evaluate_transformers.py` 使用基座原生 `enable_thinking=False` 模板评估 task prediction，记录 contract、abstain 与标签指标。

## Profiles 与 gate

| profile | 用途 | 硬上限 |
| --- | --- | --- |
| `minicpm5_local_smoke.json` | RTX 4060 本地链路验证 | 每标签 1 行，20 train+20 validation、1024 token、batch 1、1 step/10 分钟 |
| `minicpm5_a10_pilot.json` | A10 USTC pilot | 每标签最多 256、100 step、2048 token、batch 8×accum 2、2 小时、300 万 token |
| `minicpm5_a10_candidate.json` | pilot 放行后的 USTC candidate | 已选数据档、1 epoch、2048 token、4 小时、2000 万 token |

`packing=false`。A10 pilot 从 batch 8×accum 2 起步，有效 batch 16；若 OOM，两次以内降到 4×4，不改变有效 batch。

## 本地 G0

```powershell
& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\prepare_ustc_e0.py `
  --task-config training\adapter_pipeline\configs\ustc_malware_task.json `
  --profile training\adapter_pipeline\configs\ustc_e0_local.json `
  --train-source training\trafficllm_raw_data\TrafficLLM_Datasets\ustc-tfc-2016\ustc-tfc-2016_detection_packet_train.json `
  --test-source training\trafficllm_raw_data\TrafficLLM_Datasets\ustc-tfc-2016\ustc-tfc-2016_detection_packet_test.json `
  --output-dir training\adapter_pipeline\data\ustc_e0_local

& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\audit_ustc_e0.py `
  --prepared-dir training\adapter_pipeline\data\ustc_e0_local `
  --task-config training\adapter_pipeline\configs\ustc_malware_task.json `
  --model-path training\MiniCPM5-1B `
  --report-file training\adapter_pipeline\reports\ustc_e1_e3_local.json

& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\preflight.py `
  --profile training\adapter_pipeline\configs\minicpm5_local_smoke.json `
  --prepared-dir training\adapter_pipeline\data\ustc_e0_local `
  --model-path training\MiniCPM5-1B `
  --report-file training\adapter_pipeline\reports\ustc_local_preflight_v2.json

& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\train_adapter.py `
  --profile training\adapter_pipeline\configs\minicpm5_local_smoke.json `
  --prepared-dir training\adapter_pipeline\data\ustc_e0_local `
  --model-path training\MiniCPM5-1B `
  --output-dir training\adapter_pipeline\artifacts\ustc_e4_local_v2 `
  --allow-local-optimizer
```

本地通过条件：模板 mask 非空且包含 stop token；基座 BF16+SDPA 前向成功；1 step loss 有限；adapter 可保存；无 OOM/NaN。禁止据此选择超参或宣称质量改善。

## ModelScope A10

从打开 Notebook、资产核验、环境安装、preflight、强制 resume、机械验收、证据下载到停止实例的唯一完整入口是 [ModelScope A10 训练手册](../../docs/operations/modelscope-a10-training.md)。

当前只授权 100-step pilot。现有 candidate profile 不能绕过 candidate-grade snapshot、正式 evaluator 和人工放行门；未得到 A10 吞吐、padding、峰值显存、step 时间、resume 与墙钟外推前，不运行 candidate。
