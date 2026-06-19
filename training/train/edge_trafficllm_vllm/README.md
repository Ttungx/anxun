# edge_trafficllm_vllm

## Purpose

This workspace holds the repo-tracked wrappers for the first local dual-optimization loop and validates the adapter contract before larger-scale runs.

## Workspace reality

- The checked-in files here are the scripts, configs, and reports layout.
- Raw `TrafficLLM_Datasets`, the base model, and the stage-1 instruction adapter are local assets outside this git workspace.
- The example commands below assume the current local asset mirror at `/root/anxun/training/train/` and a local model service listening on `http://127.0.0.1:8090`.
- `configs/dataset_plan.json` resolves dataset files relative to itself, so make sure the expected dataset mirror exists before running step 1.
- Cloud full-training operations now live in `training/train/docs/cloud-full-training-runbook.md`. Use that runbook for ModelScope full runs, checkpoint resume, and the `--disable-eval` training path.

## Local gate

- First local pass stays focused on 5 labels: `Malware`, `Exploit`, `C2`, `Suspicious`, and `Normal`.
- `Scan` and `DDoS` are not yet part of the first local pass line, so do not treat them as local go/no-go blockers here.
- Local success means all three are true: an adapter artifact is produced, an offline report is produced, and the rendered service-side contract JSON is verified before moving on.

## Local workflow

1. Build train/eval JSONL:
   `rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py --plan training/train/edge_trafficllm_vllm/configs/dataset_plan.json --profile training/train/edge_trafficllm_vllm/configs/local_smoke.json --output-dir training/train/edge_trafficllm_vllm/data/local_smoke`
2. Train adapter:
   `rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py --model-path /root/anxun/training/train/qwen3.5-0.8b --train-file training/train/edge_trafficllm_vllm/data/local_smoke/train.jsonl --validation-file training/train/edge_trafficllm_vllm/data/local_smoke/eval.jsonl --stage1-adapter /root/anxun/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke --output-dir training/train/edge_trafficllm_vllm/artifacts/edge-traffic-v1`
3. Evaluate offline. The evaluator now reuses runtime parsing and guardrail semantics through `TrafficTokenizer.parse_llm_response`, `GuardrailPolicy.from_env()`, and the runtime-aligned `max_tokens=96` limit:
   `rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py --eval-file training/train/edge_trafficllm_vllm/data/local_smoke/eval.jsonl --base-url http://127.0.0.1:8090 --model edge-traffic-v1 --report-file training/train/edge_trafficllm_vllm/reports/local_smoke_edge-traffic-v1.json`
4. Render service env:
   `rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/render_service_env.py --adapter-name edge-traffic-v1 --adapter-path /models/adapter/edge-traffic-v1`

## Comparison matrix

- `baseline-0`: base model only
- `baseline-1`: adapter + minimal runtime wiring
- `opt-1`: adapter + prompt alignment
- `opt-2`: adapter + prompt alignment + guardrail calibration
