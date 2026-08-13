# ModelScope A10：MiniCPM5-1B adapter 训练手册

本文是 MS-01 `encrypted-malware-traffic/v1` 的云端操作真源，覆盖从打开 ModelScope Notebook 到下载证据、停止实例的完整流程。

当前授权只到 **G1 100-step pilot**。下列命令来自当前仓库接口，但尚未在 ModelScope A10 上产生 Validation；本手册不是“云端已验证”证明。正式训练决策与门见 [MS-01 Development Spec v2](../exec-plans/development/01-edge-model-baseline-v2.md)，实际结果写入 [MS-01 Validation](../exec-plans/validation/01-edge-model-baseline.md)。

## 0. 开机前必须已有的资产

把以下内容放到 Notebook 的持久盘；不要放在实例销毁后会消失的临时目录：

- 当前完整仓库源码。冻结的 `ustc_e0_local` snapshot（train/validation/test + manifest，约 27 MB）已提交进仓库，随 `git clone` 一起获得，不需要单独传输；
- 精确的 `training/MiniCPM5-1B/` 基座必要文件（约 2.1 GB，不入 Git）。云上优先从 ModelScope hub 下载同一版本，见第 0.1 节；
- 本地生成的传输文件 SHA256 清单（用于基座核验）。

基座与可选 raw 数据需要单独传输，可以使用 Notebook 文件浏览器、持久存储挂载或已批准的对象存储。训练不需要 Cloudflare tunnel，也不应把 Notebook、Jupyter token 或训练服务暴露为公网接口。

## 0.1 云端获取 MiniCPM5-1B 基座

当前基座快照来自 `OpenBMB/MiniCPM5-1B`。在云端用 ModelScope 下载器直接拉取，比上传 2.1 GB 更快更可靠：

```bash
cd "$TANWEI_ROOT"
mkdir -p training/MiniCPM5-1B
pip install -U modelscope
modelscope download --model OpenBMB/MiniCPM5-1B --local_dir training/MiniCPM5-1B
```

下载完成后不要改动目录内容；本地残留的 `._____temp/` 属于下载缓存，不需要上传。第 2 节只核验固定身份文件，preflight 会计算基座整体 identity hash。若 hub 版本与本地冻结版本不一致导致 identity mismatch，改用本地传输并在 Validation 中记录，不修改 expected hash。

## 1. 打开实例后先确认持久盘和 GPU

打开已准备的 A10 24GB Notebook，进入 Terminal。以下命令均在 Bash 中运行：

```bash
set -euo pipefail

export TANWEI_ROOT=/mnt/workspace/anxun
export TANWEI_RUNS=/mnt/workspace/tanwei-runs

test -d /mnt/workspace
test -d "$TANWEI_ROOT"
cd "$TANWEI_ROOT"

pwd
nvidia-smi
python3 --version
df -h /mnt/workspace
```

继续前必须满足：

- `nvidia-smi` 显示单卡 NVIDIA A10，显存约 24 GB；
- Python 是 3.12；
- `/mnt/workspace` 确认是该 Notebook 的持久目录；
- 空间足以容纳约 2.1 GB 基座、环境、两个 checkpoint、adapter、日志和压缩包，建议至少保留 15 GB；
- GPU 没有其他训练进程占用。

若实际持久盘不是 `/mnt/workspace`，先把上面两个变量改为真实路径；不要继续沿用错误路径。

## 2. 核验源码、基座和冻结 snapshot

```bash
cd "$TANWEI_ROOT"

test -f AGENTS.md
test -f training/requirements.txt
test -f training/adapter_pipeline/scripts/modelscope_train.py
test -f training/adapter_pipeline/configs/minicpm5_a10_pilot.json
test -f training/adapter_pipeline/configs/ustc_malware_task.json
test -f training/adapter_pipeline/data/ustc_e0_local/manifest.json
test -f training/adapter_pipeline/data/ustc_e0_local/train.jsonl
test -f training/adapter_pipeline/data/ustc_e0_local/validation.jsonl
test -f training/MiniCPM5-1B/config.json
test -f training/MiniCPM5-1B/model.safetensors.index.json

git rev-parse HEAD || true
git status --short || true

sha256sum \
  training/adapter_pipeline/data/ustc_e0_local/manifest.json \
  training/adapter_pipeline/configs/minicpm5_a10_pilot.json \
  training/adapter_pipeline/configs/ustc_malware_task.json \
  training/MiniCPM5-1B/config.json
```

当前预注册值必须分别为：

| 文件 | SHA256 |
| --- | --- |
| `ustc_e0_local/manifest.json` | `03b762a8fee0dfb0b8b04fb250ec7376137d653475a081248814fe19b9f6a1d7` |
| `minicpm5_a10_pilot.json` | `45c502c9e44c4e89164fc6b9801be6106c5bce36968d2ed2a687f0ddd7733c8c` |
| `ustc_malware_task.json` | `e4efd9129fecb2112bbb6668ba8c6f9efc2833f8c59eb6a3449bace6ec648ae9` |
| `MiniCPM5-1B/config.json` | `6a6509b646cb3169616c5ffc3196e7ccaf9d4d6bc17b266581d241a31c217714` |

任一值不符都先停止。不要通过修改脚本中的 expected hash 或重写 manifest 来“通过”检查。

## 3. 建立独立训练环境

不要污染 Notebook 的系统 Python。复用镜像已有 CUDA runtime，但把 Python 包放入持久盘虚拟环境：

```bash
cd "$TANWEI_ROOT"

python3.12 -m venv --system-site-packages /mnt/workspace/.venvs/tanwei-train
source /mnt/workspace/.venvs/tanwei-train/bin/activate

python -m pip install --upgrade pip uv
uv pip install -r training/requirements.txt \
  --default-index https://mirrors.aliyun.com/pypi/simple/ \
  --extra-index-url https://download.pytorch.org/whl/cu128
uv pip install "pytest>=8,<9"
```

训练代码强制以下精确包锁：

```bash
python - <<'PY'
from training.adapter_pipeline.trainer import validate_package_versions
print(validate_package_versions())
PY

python - <<'PY'
import torch
print("torch:", torch.__version__)
print("cuda runtime:", torch.version.cuda)
print("cuda available:", torch.cuda.is_available())
print("gpu:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
PY
```

预期为 Torch `2.10.0+cu128`、Transformers `5.6.2`、PEFT `0.18.1`、TRL `1.9.2`、Datasets `5.0.1`、Accelerate `1.14.0`，且 CUDA 可用。包锁不符时修复环境，不放宽代码约束。

## 4. 在付费 GPU 上只跑最小仓库检查

```bash
cd "$TANWEI_ROOT"
python -m pytest \
  tests/training_adapter_pipeline/test_preflight.py \
  tests/training_adapter_pipeline/test_trainer.py \
  tests/test_training_workspace_docs.py -q
```

这里不跑全仓库 Docker、前端或服务测试。它们已属于本地回归职责；云端 GPU 时间只用于确认训练入口没有在迁移中损坏。

## 5. 创建不可复用的 pilot 目录并登记 quota

从 ModelScope 控制台读取**当前真实剩余 GPU 小时**，手工填入变量。脚本目前只强制提供并记录 quota，不会替操作者判断额度是否足够。

```bash
export MODELSCOPE_GPU_HOURS_REMAINING=<填入控制台显示的数字>
export RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
export RUN_ROOT="$TANWEI_RUNS/ustc-malware-a10-pilot-$RUN_ID"

mkdir -p "$RUN_ROOT"
mkdir -p "$RUN_ROOT/input-identities"
printf '%s\n' "$MODELSCOPE_GPU_HOURS_REMAINING" > "$RUN_ROOT/quota-hours-at-start.txt"
git rev-parse HEAD > "$RUN_ROOT/source-revision.txt" || true
git status --short > "$RUN_ROOT/source-worktree.txt" || true
cp training/adapter_pipeline/configs/minicpm5_a10_pilot.json "$RUN_ROOT/input-identities/"
cp training/adapter_pipeline/configs/ustc_malware_task.json "$RUN_ROOT/input-identities/"
cp training/adapter_pipeline/data/ustc_e0_local/manifest.json "$RUN_ROOT/input-identities/"
sha256sum "$RUN_ROOT"/input-identities/* > "$RUN_ROOT/input-identities.sha256"
{
  date -u
  python --version
  nvidia-smi
  df -h /mnt/workspace
} > "$RUN_ROOT/environment-at-start.txt"
```

pilot 的训练硬上限是 2 小时，但 base/evaluation 和环境准备不计入这个 trainer wall-clock。建议剩余额度低于 2.5 小时时不开跑。`RUN_ROOT` 必须是新目录；只有明确 resume 时才复用旧目录。

## 6. 独立执行 A10 preflight

先单独运行 preflight，让错误在 optimizer 前暴露：

```bash
cd "$TANWEI_ROOT"
python training/adapter_pipeline/scripts/preflight.py \
  --profile training/adapter_pipeline/configs/minicpm5_a10_pilot.json \
  --prepared-dir training/adapter_pipeline/data/ustc_e0_local \
  --model-path training/MiniCPM5-1B \
  --report-file "$RUN_ROOT/preflight-manual.json" \
  --load-model \
  --quota-hours-remaining "$MODELSCOPE_GPU_HOURS_REMAINING" \
  2>&1 | tee "$RUN_ROOT/preflight-manual.log"
```

读取关键结果：

```bash
python - "$RUN_ROOT/preflight-manual.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
for key in (
    "profile", "group_overlap", "base_identity_sha256", "rows",
    "token_lengths", "estimated_grouped_padding_ratio",
    "assistant_stop_token_trained", "runtime_prompt_parity_rows",
    "gpu", "gpu_total_memory_bytes", "nvidia_smi",
    "quota_hours_remaining", "packages", "model_load_forward",
):
    print(f"{key}: {r.get(key)}")
PY
```

以下条件必须同时成立：

- `group_overlap` 三项全为 `0`；
- `base_identity_sha256` 为 `9c300c9db248e53729701824ec8ba7cf805f999bb3f5451fdcec5622b8d69289`；
- `rows=5109`，`runtime_prompt_parity_rows=5109`；
- `token_lengths.max <= 2048`，`assistant_stop_token_trained=true`；
- GPU 名称含 `A10`，总显存约 24 GB；
- `model_load_forward.executed=true`，logits shape 有效；
- package lock 与第 3 节一致；
- quota 值与控制台一致。

任一失败都不进入训练。snapshot 的证据级别只是 `proxy-group-isolated`，不是 capture-isolated。

## 7. 用 tmux 启动 pilot，并强制验证 resume

G1 不只要求“100 step 跑完”，还要求 checkpoint 可续训。推荐在 `tmux` 中运行，Notebook 页面断开时便于重新接入；实例本身仍必须保持运行。

```bash
if ! command -v tmux >/dev/null; then
  echo "tmux 不存在：先在镜像允许的范围内安装 tmux，或保持当前 Terminal 连接；不要改用无日志的后台命令。"
  exit 1
fi
tmux new -s tanwei-ustc-pilot
```

进入 tmux 后重新设置变量并激活环境：

```bash
set -euo pipefail
source /mnt/workspace/.venvs/tanwei-train/bin/activate
export TANWEI_ROOT=/mnt/workspace/anxun
export MODELSCOPE_GPU_HOURS_REMAINING=<与第5节相同的数字>
export RUN_ROOT=<第5节打印出的完整目录>
cd "$TANWEI_ROOT"
```

第一次运行：

```bash
set +e
python training/adapter_pipeline/scripts/modelscope_train.py \
  --profile training/adapter_pipeline/configs/minicpm5_a10_pilot.json \
  --prepared-dir training/adapter_pipeline/data/ustc_e0_local \
  --task-config training/adapter_pipeline/configs/ustc_malware_task.json \
  --model-path training/MiniCPM5-1B \
  --run-root "$RUN_ROOT" \
  --quota-hours-remaining "$MODELSCOPE_GPU_HOURS_REMAINING" \
  2>&1 | tee "$RUN_ROOT/pilot-attempt-1.log"
ATTEMPT_STATUS="${PIPESTATUS[0]}"
printf '%s\n' "$ATTEMPT_STATUS" > "$RUN_ROOT/pilot-attempt-1.exit"
set -e
test "$ATTEMPT_STATUS" != "0"
```

launcher 会依次执行：自带 preflight、16 行 base evaluation、LoRA 训练、16 行 adapter evaluation、独立 adapter 重载验证。

在另一 Terminal 中监控：

```bash
watch -n 2 nvidia-smi
```

以及：

```bash
export RUN_ROOT=<同一完整目录>
watch -n 2 "find '$RUN_ROOT/run' -maxdepth 1 -type d -name 'checkpoint-*' -printf '%f\n' 2>/dev/null | sort -V"
```

当 `checkpoint-50` 完整出现后，在训练 Terminal 按一次 `Ctrl-C`。这次非零退出是预期的故障注入，不是训练成功。确认 checkpoint 完整：

```bash
test -f "$RUN_ROOT/run/checkpoint-50/trainer_state.json"
test -f "$RUN_ROOT/run/checkpoint-50/optimizer.pt"
test -f "$RUN_ROOT/run/checkpoint-50/scheduler.pt"
```

然后从同一 checkpoint 续训：

```bash
set +e
python training/adapter_pipeline/scripts/modelscope_train.py \
  --profile training/adapter_pipeline/configs/minicpm5_a10_pilot.json \
  --prepared-dir training/adapter_pipeline/data/ustc_e0_local \
  --task-config training/adapter_pipeline/configs/ustc_malware_task.json \
  --model-path training/MiniCPM5-1B \
  --run-root "$RUN_ROOT" \
  --resume-from-checkpoint "$RUN_ROOT/run/checkpoint-50" \
  --quota-hours-remaining "$MODELSCOPE_GPU_HOURS_REMAINING" \
  2>&1 | tee "$RUN_ROOT/pilot-resume.log"
RESUME_STATUS="${PIPESTATUS[0]}"
printf '%s\n' "$RESUME_STATUS" > "$RUN_ROOT/pilot-resume.exit"
set -e
test "$RESUME_STATUS" = "0"
```

resume 时 launcher 会重新跑 preflight 和 base evaluation，这是当前脚本行为。若第一次运行快到来不及在 step 50 中断，不能把“直接完成 100 step”登记为 resume 通过；G1 的 resume 证据仍未完成。

tmux 分离键是 `Ctrl-B` 后按 `D`；重新进入：

```bash
tmux attach -t tanwei-ustc-pilot
```

## 8. pilot 完成后的机械验收

成功后必须存在：

```bash
test -f "$RUN_ROOT/preflight.json"
test -f "$RUN_ROOT/base_evaluation.json"
test -f "$RUN_ROOT/run/run_report.json"
test -f "$RUN_ROOT/run/adapter_final/adapter_config.json"
test -f "$RUN_ROOT/run/adapter_final/adapter_model.safetensors"
test -f "$RUN_ROOT/evaluation.json"
test -f "$RUN_ROOT/adapter_validation.json"
test "$(cat "$RUN_ROOT/pilot-resume.exit")" = "0"
```

汇总结果：

```bash
python - "$RUN_ROOT" <<'PY'
import json, math, pathlib, sys
root = pathlib.Path(sys.argv[1])
for name in ("base_evaluation.json", "evaluation.json", "adapter_validation.json"):
    r = json.loads((root / name).read_text(encoding="utf-8"))
    print("\n", name)
    for key in (
        "total", "accuracy", "macro_f1", "contract_ok_rate",
        "abstain_rate", "elapsed_seconds", "peak_vram_bytes",
        "logits_finite", "adapter_weights_sha256",
    ):
        if key in r:
            print(f"  {key}: {r[key]}")
run = json.loads((root / "run/run_report.json").read_text(encoding="utf-8"))
print("\nrun_report.json")
for key in (
    "gpu", "global_step", "planned_total_steps", "warmup_steps",
    "train_rows", "validation_rows", "train_loss", "elapsed_seconds",
    "peak_vram_bytes", "stop_reason", "profile_sha256",
    "dataset_manifest_sha256", "packages",
):
    print(f"  {key}: {run.get(key)}")
assert run["global_step"] == 100
assert run["planned_total_steps"] == 100
assert run["warmup_steps"] == 3
assert math.isfinite(run["train_loss"])
assert run["stop_reason"] is None
PY
```

保留 trainer 原始 telemetry，不凭屏幕进度条手抄吞吐。检查每个日志点、checkpoint 用时和输入 token 计数：

```bash
python - "$RUN_ROOT/run/run_report.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
for index, item in enumerate(r["telemetry"]):
    print(index, json.dumps(item, ensure_ascii=False, sort_keys=True))
PY
```

Validation 至少回填 GPU/driver/CUDA、实际训练行数、global step、训练与总墙钟、峰值显存、padding ratio、loss/grad norm、input tokens、tokens/s 或可复算它的 token/时间点、checkpoint-50 时间及 resume 连续性。若当前 telemetry 缺少可复算吞吐的字段，应把它登记为 launcher 证据缺口，而不是估算一个数。

G1 机械 no-go 条件：

- 两次 OOM；
- loss/grad/logits 出现 NaN 或 Inf；
- 训练超过 300 万 input tokens 或 trainer wall-clock 超过 2 小时；
- checkpoint-50 无法恢复到 step 100；
- profile、dataset、task 或 base hash 漂移；
- adapter 不能独立重载；
- 输出合同相对 base 明显回归，或 no-think/JSON 路径失效。

`base_evaluation.json` 和 `evaluation.json` 在 pilot profile 下只取 validation 文件前 16 行。它们用于合同和生成路径 sanity，不覆盖全部 20 类，不能证明分类质量，也不能单独接受 ModelPackage。

## 9. OOM 的唯一允许降级

初始 profile 是 batch `8 × accumulation 2`。第一次 OOM 后，只允许复制 profile 到 run 证据目录并改为 `4 × 4`，保持有效 batch 16；不要修改仓库中的预注册文件：

```bash
export FALLBACK_PROFILE="$RUN_ROOT/minicpm5_a10_pilot_batch4x4.json"
cp training/adapter_pipeline/configs/minicpm5_a10_pilot.json "$FALLBACK_PROFILE"
python - "$FALLBACK_PROFILE" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
r = json.loads(p.read_text(encoding="utf-8"))
r["profile"] = "minicpm5_a10_pilot_batch4x4"
r["training"]["per_device_train_batch_size"] = 4
r["training"]["gradient_accumulation_steps"] = 4
p.write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
sha256sum "$FALLBACK_PROFILE"
```

为 fallback 建立新的 `RUN_ROOT`，按第 5～8 节重跑，并在 Validation 中记录原 OOM 日志和新 profile hash。`4×4` 仍 OOM 时停止；不继续减 batch、不关 gradient checkpointing、不缩短序列来偷偷改变实验。

## 10. 打包和下载证据

不要只下载 `adapter_model.safetensors`。review bundle 至少包含 profile/snapshot/base identity、base/adapter 对照、run report、日志和独立重载报告：

```bash
export REVIEW_BUNDLE="$(dirname "$RUN_ROOT")/$(basename "$RUN_ROOT")-review.tar.gz"

tar -czf "$REVIEW_BUNDLE" -C "$RUN_ROOT" \
  quota-hours-at-start.txt \
  environment-at-start.txt \
  input-identities \
  input-identities.sha256 \
  source-revision.txt \
  source-worktree.txt \
  preflight-manual.json \
  preflight-manual.log \
  preflight.json \
  base_evaluation.json \
  pilot-attempt-1.log \
  pilot-attempt-1.exit \
  pilot-resume.log \
  pilot-resume.exit \
  evaluation.json \
  adapter_validation.json \
  run/run_report.json \
  run/adapter_final

sha256sum "$REVIEW_BUNDLE" | tee "$REVIEW_BUNDLE.sha256"
```

若还要保留灾难恢复能力，再单独打包整个 `RUN_ROOT`，其中包括 checkpoints。通过 ModelScope 文件浏览器或持久存储把 bundle 与 `.sha256` 一起取回本地；本地重新执行 `sha256sum -c` 后，才能更新 MS-01 Validation。

pilot adapter 仍是 challenger 证据，不得复制到生产 adapter 路径，不得设置 `ENABLE_ADAPTERS=true`。

## 11. candidate 当前禁止启动

不要在 pilot 后直接运行 `minicpm5_a10_candidate.json`。当前有两个实质阻断：

1. 冻结 `ustc_e0_local` snapshot 的 train 集最多约 256 flows/label；candidate profile 中的 `train_rows_per_label=2500` 不会产生更多数据，无法完成预注册的 256→1000→2500 learning curve。
2. 当前 evaluator 只给 accuracy、macro-F1、contract rate 和逐条输出；尚未冻结 comparator、简单基线、bootstrap CI、正式阈值与完整分层质量门。pilot 的前 16 行评估不能替代它们。

下一步应先把 A10 吞吐、显存、padding、resume 和成本事实回填 Validation，再冻结 candidate-grade snapshot 与 evaluator。没有新的明确放行，不运行 candidate，不建立 ModelPackage。

## 12. 停止实例

确认文件已经落到持久盘并完成下载：

```bash
sync
ps -ef | grep -E 'modelscope_train|train_adapter|evaluate_transformers' | grep -v grep || true
nvidia-smi
ls -lh "$REVIEW_BUNDLE" "$REVIEW_BUNDLE.sha256"
```

没有训练进程后，通过 ModelScope 控制台执行“停止实例”。仅关闭 Notebook 页面、Terminal 或浏览器标签不视为停止实例，也不能作为 quota 已停止消耗的证据。

## 故障速查

| 症状 | 处理 |
| --- | --- |
| package lock mismatch | 重建第 3 节环境；不改 expected versions |
| base identity mismatch | 重新传输精确基座快照；不改 expected hash |
| manifest/group overlap 失败 | 停止；回本地重建并重新冻结 snapshot |
| runtime prompt parity/assistant mask/stop token 失败 | 停止；视为模板或 snapshot 漂移 |
| CUDA 不可用或 GPU 不是 A10 | 停止当前实例，换正确规格 |
| 首次 OOM | 仅按第 9 节使用 `4×4` 新 profile、新 run root |
| 第二次 OOM、NaN/Inf | G1 no-go，保留日志并停止 |
| Notebook 断连 | 实例仍运行时重新 attach tmux；不要启动第二份训练 |
| checkpoint 损坏 | 不在同目录从头覆盖；新建 run root，保留失败证据 |
| 磁盘不足 | 先下载并核验旧 run；不得盲删当前 checkpoint |
| quota 不足 | 不启动或立即停止；脚本不会自动替你做额度判断 |
