# 上云全量训练完整操作手册

本文档固定按你当前云端机器来写：

- 仓库代码目录：`/mnt/workspace/tanwei`
- 操作系统：Ubuntu 22.04
- CUDA：12.8.1
- Python：3.11
- Torch：2.9.1
- 镜像标签：`1.35.0`

目标是只靠这一份文档完成整条闭环：

1. 检查训练机
2. 准备仓库代码和本地大资产
3. 创建训练 / 评估 / 服务环境
4. 检查 `qwen3_5` 兼容性
5. 生成 `modelscope_full` 数据
6. 启动全量训练
7. 生成离线评估报告
8. 启动 `central-edge-model-service` 加载 adapter
9. 发请求验证 JSON contract
10. 留存全部证据，做 Go / No-Go

## 0. 先把边界说清楚

当前仓库里真正受 git 管理的是：

- `training/train/docs/**`
- `training/train/edge_trafficllm_vllm/**` 的脚本和配置
- `training/train/new_tun/**` 的训练代码

下面这些**不是仓库自带内容**，因为 `.gitignore` 明确把它们当成大资产或本地产物处理：

- `training/train/TrafficLLM_Datasets`
- `training/train/qwen3.5-0.8b`
- `training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke`
- `training/train/edge_trafficllm_vllm/data/*`
- `training/train/edge_trafficllm_vllm/artifacts/*`
- `training/train/edge_trafficllm_vllm/reports/*`

所以本文档不再假定这些东西已经在仓库里。  
它们都必须由你在云端机器上**手工准备**。

## 1. 最终成功标准

只有下面条件同时满足，这轮全量训练才算完成：

- `modelscope_full` 数据准备成功
- 全量训练真实产出 adapter
- 离线评估报告落盘
- `central-edge-model-service` 成功加载 adapter
- 服务返回的内容是合法 JSON，并满足：
  - `label`
  - `confidence`
  - `rationale`
  - `evidence_signals`
- 证据目录完整，后续可以复盘环境、命令、日志和产物
- 如果只完成一个带 `--max-steps 600` 的 fast run，这**不算**“全量训练完成”

## 1.1 先分清两种训练目标

这份 runbook 里有两种训练动作，目的完全不同：

- `fast validation run`
  - 目标：先确认云端环境、GPU、数据缓存、checkpoint、adapter 落盘都正常
  - 典型参数：`--max-steps 600`
  - 结果：会产出一个可评估、可部署验证的 adapter
  - 但它**不是**全量训练完成
- `full training run`
  - 目标：按 `modelscope_full` 数据把当前设定的 `1` 个 epoch 真正跑完
  - 典型参数：`--num-train-epochs 1` 且**不再传** `--max-steps`
  - 结果：这才叫“按计划完成全量训练”

后面文档默认按下面顺序执行：

1. 先跑一次 fast validation run
2. fast run 成功后，从最新 checkpoint 继续 full training
3. full training 完成后，再做服务接入和离线评估

## 2. 当前这轮训练到底会用哪些数据

当前不会把 `training/train/TrafficLLM_Datasets` 下所有数据集都并进来。  
这轮实际使用的是 [modelscope_full.json](/root/anxun/training/train/edge_trafficllm_vllm/configs/modelscope_full.json) 中声明的 6 个数据集：

- `ustc-tfc-2016`
- `iscx-botnet-2014`
- `dohbrw-2020`
- `csic-2010`
- `dapt-2020`
- `app53-2023`

原因：

- 当前训练链服务于第一阶段 5 类 contract 目标：
  - `Malware`
  - `Exploit`
  - `C2`
  - `Suspicious`
  - `Normal`
- `local_small` 和 `modelscope_full` 的数据集集合相同
- 关键差异是抽样上限从 `128 / 32` 放大成 `-1 / -1`
- `TrafficLLM_Datasets` 目录里其他原始任务数据还没有接进当前这条 5 类 contract 训练链

## 3. 机器前提检查

先执行：

```bash
set -euo pipefail

whoami
hostname
pwd
python3 --version
nvidia-smi
```

预期：

- `python3 --version` 显示 `3.11.x`
- `nvidia-smi` 能看到 GPU

如果这里不对，不要继续。

## 4. 安装基础系统工具

```bash
sudo apt-get update
sudo apt-get install -y \
  git \
  curl \
  jq \
  tmux \
  unzip \
  rsync \
  build-essential \
  python3.11-venv
```

## 5. 固定目录约定

本文后面所有命令都固定用这些绝对路径，不再让你先导出变量。

### 5.1 仓库代码目录

- `/mnt/workspace/tanwei`

### 5.2 本地大资产目录

这些目录**不在 git 里**，但脚本默认按这些位置找：

- 数据集目录：`/mnt/workspace/tanwei/training/train/TrafficLLM_Datasets`
- 基座模型目录：`/mnt/workspace/tanwei/training/train/qwen3.5-0.8b`
- stage1 adapter 目录：`/mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke`

### 5.3 运行产物目录

- `modelscope_full` 数据目录：`/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full`
- 推荐训练 adapter 输出目录：`/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast`
- 评估报告目录：`/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/reports`

### 5.4 证据目录

证据目录不再放到仓库里，统一放到仓库外：

- `/mnt/workspace/train-evidence/modelscope_full_run_01`

先创建：

```bash
mkdir -p /mnt/workspace/train-evidence/modelscope_full_run_01
mkdir -p /mnt/workspace/tanwei/.venvs
mkdir -p /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full
mkdir -p /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast
mkdir -p /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/reports
```

## 6. 确认仓库代码目录

如果仓库已经在 `/mnt/workspace/tanwei`，执行：

```bash
cd /mnt/workspace/tanwei
git status --short
git rev-parse HEAD | tee /mnt/workspace/train-evidence/modelscope_full_run_01/git-commit.txt
```

如果 `/mnt/workspace/tanwei` 还不存在，先 clone：

```bash
git clone <你的仓库地址> /mnt/workspace/tanwei
cd /mnt/workspace/tanwei
git checkout main
git pull --ff-only || true
git rev-parse HEAD | tee /mnt/workspace/train-evidence/modelscope_full_run_01/git-commit.txt
```

## 7. 准备本地大资产

这一步是关键。  
你必须自己把下面 3 类大资产放到位，仓库不会帮你提供：

1. `TrafficLLM_Datasets`
2. `qwen3.5-0.8b`
3. `qwen3.5-traffic-instruction-smoke`

### 7.1 目标路径

你最终必须得到：

- `/mnt/workspace/tanwei/training/train/TrafficLLM_Datasets`
- `/mnt/workspace/tanwei/training/train/qwen3.5-0.8b`
- `/mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke`

### 7.2 从其他机器 `rsync`

```bash
rsync -avP <source-host>:/path/to/TrafficLLM_Datasets /mnt/workspace/tanwei/training/train/
rsync -avP <source-host>:/path/to/qwen3.5-0.8b /mnt/workspace/tanwei/training/train/
mkdir -p /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter
rsync -avP <source-host>:/path/to/qwen3.5-traffic-instruction-smoke /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/
```

### 7.3 先上传 zip 再解压

```bash
mkdir -p /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter

unzip -q TrafficLLM_Datasets.zip -d /mnt/workspace/tanwei/training/train/
unzip -q qwen3.5-0.8b.zip -d /mnt/workspace/tanwei/training/train/qwen3.5-0.8b
unzip -q qwen3.5-traffic-instruction-smoke.zip -d /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke
```

如果 zip 自带顶层目录，解压后要自己检查目录层级，不能多套一层壳。

### 7.4 资产存在性检查

```bash
test -d /mnt/workspace/tanwei/training/train/TrafficLLM_Datasets
test -d /mnt/workspace/tanwei/training/train/qwen3.5-0.8b
test -d /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke

test -f /mnt/workspace/tanwei/training/train/qwen3.5-0.8b/config.json
test -f /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke/adapter_config.json

find /mnt/workspace/tanwei/training/train/TrafficLLM_Datasets -maxdepth 2 -type d | sort | head -n 30
ls -lh /mnt/workspace/tanwei/training/train/qwen3.5-0.8b | head
ls -lh /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke
```

如果这里失败，不要继续。

## 8. 创建训练环境

训练环境单独建一个 `venv`，并继承镜像里的 Torch/CUDA 栈：

```bash
python3 -m venv --system-site-packages /mnt/workspace/tanwei/.venvs/edge-train
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate

python -m pip install --upgrade pip setuptools wheel
python -m pip install -r /mnt/workspace/tanwei/training/train/new_tun/requirements.txt

deactivate
```

说明：

- 当前可信依赖文件是 `/mnt/workspace/tanwei/training/train/new_tun/requirements.txt`
- 旧文档里出现的 `requirements-colab.txt` 不要作为这条链路的安装入口
- 训练环境直接复用镜像自带的 `torch 2.9.1+cu128` 和 HF 依赖栈
- 这个 `requirements.txt` 只覆盖一个包：`peft>=0.18,<0.19`
- 原因是镜像自带 `transformers 5.3.0`，而镜像里的旧 `peft` 在导入时会报 `HybridCache` 错误
- 不要在这个 `--system-site-packages` venv 里升级 `torch / transformers / trl / huggingface_hub / pydantic`
- 这台镜像共享站点包里同时暴露了 `gradio` 和 `vllm`，它们对 `pydantic` 的要求互相冲突；不要尝试顺手升级这条依赖链

### 8.1 记录训练环境版本

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate

python --version | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-python-version.txt
python -m pip show torch | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-pip-show-torch.txt
python -m pip show transformers | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-pip-show-transformers.txt
python -m pip show peft | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-pip-show-peft.txt
python -m pip show datasets | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-pip-show-datasets.txt
python -m pip show trl | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-pip-show-trl.txt
nvidia-smi | tee /mnt/workspace/train-evidence/modelscope_full_run_01/nvidia-smi.txt

deactivate
```

## 9. 训练前自检

### 9.1 跑 prereq 脚本

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/check_local_smoke_prereqs.py \
  --dataset-root /mnt/workspace/tanwei/training/train/TrafficLLM_Datasets \
  --base-model-path /mnt/workspace/tanwei/training/train/qwen3.5-0.8b \
  --stage1-adapter-path /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  | tee /mnt/workspace/train-evidence/modelscope_full_run_01/preflight.txt

deactivate
```

如果输出里出现下面这种形式，说明路径是对的：

- `dataset mirror /mnt/workspace/tanwei/training/train/TrafficLLM_Datasets`
- `base model /mnt/workspace/tanwei/training/train/qwen3.5-0.8b`
- `stage1 adapter /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke`

如果你看到的是 `.`，说明路径没传对。

### 9.2 跑真实模型加载验证

真实训练入口 [train_qwen_lora.py](/root/anxun/training/train/new_tun/train/train_qwen_lora.py) 会先尝试：

- `AutoModelForImageTextToText.from_pretrained(...)`

失败后才 fallback 到：

- `AutoModelForCausalLM.from_pretrained(...)`

所以这里必须按真实训练路径再测一次：

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python - <<'PY' | tee /mnt/workspace/train-evidence/modelscope_full_run_01/model-load-probe.txt
from transformers import AutoConfig, AutoModelForCausalLM, AutoModelForImageTextToText, AutoTokenizer

model_path = "/mnt/workspace/tanwei/training/train/qwen3.5-0.8b"

config = AutoConfig.from_pretrained(model_path, trust_remote_code=True)
print("config ok", type(config).__name__, getattr(config, "model_type", "unknown"))

tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
print("tokenizer ok", type(tokenizer).__name__)

try:
    model = AutoModelForImageTextToText.from_pretrained(
        model_path,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )
    print("image_text_model ok", type(model).__name__)
except Exception as exc:
    print("image_text_model fallback", exc.__class__.__name__, str(exc))
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )
    print("causal_lm ok", type(model).__name__)
PY

deactivate
```

通过标准：

- `config ok`
- `tokenizer ok`
- 最后至少出现一个：
  - `image_text_model ok`
  - `causal_lm ok`

如果这里失败，先处理 `transformers` 兼容问题，不要继续训练。

## 10. 生成 `modelscope_full` 数据

```bash
mkdir -p /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full
mkdir -p /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast
mkdir -p /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/reports
```

### 10.1 生成数据

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py \
  --plan training/train/edge_trafficllm_vllm/configs/dataset_plan.json \
  --profile training/train/edge_trafficllm_vllm/configs/modelscope_full.json \
  --output-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full

deactivate
```

### 10.2 检查生成结果

```bash
test -f /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/train.jsonl
test -f /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/eval.jsonl
test -f /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/manifest.json

jq . /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/manifest.json | tee /mnt/workspace/train-evidence/modelscope_full_run_01/manifest.pretty.json
wc -l /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/train.jsonl /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/eval.jsonl | tee /mnt/workspace/train-evidence/modelscope_full_run_01/dataset-line-counts.txt
grep -n "source_dataset=app53-2023" /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/train.jsonl | head | tee /mnt/workspace/train-evidence/modelscope_full_run_01/app53-train-sample.txt
grep -n "source_dataset=app53-2023" /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/eval.jsonl | head | tee /mnt/workspace/train-evidence/modelscope_full_run_01/app53-eval-sample.txt
head -n 3 /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/train.jsonl | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-jsonl-head.txt
head -n 3 /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/eval.jsonl | tee /mnt/workspace/train-evidence/modelscope_full_run_01/eval-jsonl-head.txt
```

## 11. 训练前 dry-run

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/modelscope_train.py \
  --prepared-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full \
  --model-path /mnt/workspace/tanwei/training/train/qwen3.5-0.8b \
  --stage1-adapter /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast \
  --dry-run | tee /mnt/workspace/train-evidence/modelscope_full_run_01/modelscope-train-dry-run.txt

deactivate
```

## 12. 启动训练：先验证，再全量

建议在 `tmux` 里跑：

```bash
tmux new -s edge-train
```

### 12.1 先跑 fast validation run

这一步的目的不是“按计划全量训练完成”，而是先确认当前这台云端机器能稳定跑通：

- 数据缓存构建
- GPU 训练
- checkpoint 保存
- 最终 adapter 落盘

在 `tmux` 里执行：

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/modelscope_train.py \
  --prepared-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full \
  --model-path /mnt/workspace/tanwei/training/train/qwen3.5-0.8b \
  --stage1-adapter /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast \
  --max-length 1024 \
  --max-steps 600 \
  --num-train-epochs 1 \
  --per-device-train-batch-size 2 \
  --per-device-eval-batch-size 2 \
  --gradient-accumulation-steps 1 \
  --logging-steps 20 \
  --save-steps 200 \
  --eval-steps 200 \
  --no-gradient-checkpointing \
  2>&1 | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-fast.log
```

这条命令是当前这台 `NVIDIA A10` 机器上的验证跑配置，目标是在单次 9 小时窗口内先拿到一个确定可用的 checkpoint 和 adapter。

这一轮结束后，如果日志里出现下面两类信息，说明验证跑成功：

- `trainer.train() completed`
- `model saved to /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast`

同时，输出目录里通常会看到：

- 顶层 `adapter_config.json`
- 顶层 `adapter_model.safetensors`
- `checkpoint-400`
- `checkpoint-600`

注意：

- `checkpoint-600` 表示这次验证跑完成
- 它**不表示**全量训练完成
- 因为这条命令显式限制了 `--max-steps 600`

如果这条命令仍然因为显存不足失败，按下面顺序继续降：

```text
1. 先改成：
--per-device-train-batch-size 1
--per-device-eval-batch-size 1

2. 如果还不够，再把：
--no-gradient-checkpointing

改回：
--gradient-checkpointing
```

### 12.2 再跑按计划的 full training

只有这一步跑完，才算“按计划完成全量训练”。

推荐做法是直接基于 fast run 的最新 checkpoint 继续，不要从头再来。  
假设你已经有：

```text
/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-600
```

那就执行：

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/modelscope_train.py \
  --prepared-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full \
  --model-path /mnt/workspace/tanwei/training/train/qwen3.5-0.8b \
  --stage1-adapter /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast \
  --resume-from-checkpoint /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-600 \
  --max-length 1024 \
  --num-train-epochs 1 \
  --per-device-train-batch-size 2 \
  --gradient-accumulation-steps 1 \
  --logging-steps 20 \
  --save-steps 1000 \
  --disable-eval \
  --no-gradient-checkpointing \
  2>&1 | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-full.log
```

这里有 4 个关键点：

- 不再传 `--max-steps 600`
  - 因为那只会再次截断成验证跑
- 保留 `--num-train-epochs 1`
  - 这才是当前计划里的“完整跑完 1 个 epoch”
- `--resume-from-checkpoint .../checkpoint-600`
  - 直接沿着已完成的进度继续
- `--disable-eval`
  - full training 阶段直接关闭中途验证集评估，只保留训练和 checkpoint
  - 全量训练完成后，再单独跑离线评估脚本

现实约束：

- 当前这台 `NVIDIA A10` 机器有单次运行时长限制，full training 很可能跨多个会话
- 所以 full training 的默认心智模型应该是：
  - 跑一段
  - 保存 checkpoint
  - 中断后从最新 checkpoint 继续
- 不要指望这条命令一定能在一次 9 小时窗口里完整跑完

如果你没有现成的 `checkpoint-600`，也可以直接去掉 `--resume-from-checkpoint` 从头跑 full training；但前提是你已经确认 fast run 在这台机器上稳定成功过。

### 12.3 full training 完成的判定标准

只有下面条件同时满足，才算 full training 真正结束：

- 训练进程自然退出，没有报错
- 日志里出现：
  - `trainer.train() completed`
- 最终 adapter 再次保存成功：
  - `model saved to /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast`
- 日志里的 `epoch` 到达你设定的目标
  - 当前这份 runbook 目标是 `1` 个 epoch

不要把下面这些误判成“全量训练完成”：

- 只看到 `checkpoint-600`
- 只看到顶层 adapter 落盘
- 只完成了一次 `--max-steps 600` 的验证跑

### 12.4 checkpoint 策略和 tokenized dataset cache

当前训练脚本的默认行为是：

- 不自动续训
- 验证跑会按 `save_steps=200` 保存 checkpoint
- full training 建议按 `save_steps=1000` 保存 checkpoint
- tokenized dataset 会缓存在：
  - `/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/.tokenized_cache/`

这两个机制分开看：

- checkpoint：
  - 只有训练真正进入 step 之后，且至少跑到一次保存点，才会出现 `checkpoint-*`
  - 如果中断发生在第一个 `checkpoint-*` 之前，就没有 checkpoint 可续
- tokenized dataset cache：
  - `train.jsonl` 或 `eval.jsonl` 这个 split 只有在**完整构建结束并 `save_to_disk()` 成功**后，缓存才会落盘
  - 如果中断发生在 `train.jsonl` 构建过程中，下次仍然要重建 train cache
  - 如果中断发生在 `train.jsonl` 已缓存完成、但 `eval.jsonl` 还没缓存完成，下次会直接复用 train cache，只重建 eval

### 12.5 手动断点续训

这条链路**不是默认自动续训**。  
如果训练中断，按下面步骤手动恢复。

以后统一按这个心智模型处理：

- 先找最新 checkpoint
- 再确认这个 checkpoint 目录是完整的
- 最后只替换恢复命令里的 `checkpoint-XXXX`

先检查输出目录里有没有 checkpoint：

```bash
ls -lah /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast
ls -d /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-* 2>/dev/null | sort -V
```

如果第二条命令没有输出，说明还没有可续的 checkpoint，这时只能重新执行完整训练命令。

如果第二条命令有输出，直接取最后一个，也就是最新 checkpoint。  
例如输出是：

```bash
/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-400
/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-600
```

那就直接用最后一个：

```text
/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-600
```

注意两点：

- 这里只会看到最近保留的少量 checkpoint，不会和样本数一样多
- 当前默认 `save_total_limit=2`，所以旧的 `checkpoint-200` 很可能已经被自动清掉，这属于正常行为

### 12.5.1 标准续训模板

以后中断后，统一用这条模板，只替换 `checkpoint-XXXX`：

```bash
source /mnt/workspace/tanwei/.venvs/edge-train/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/modelscope_train.py \
  --prepared-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full \
  --model-path /mnt/workspace/tanwei/training/train/qwen3.5-0.8b \
  --stage1-adapter /mnt/workspace/tanwei/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast \
  --max-length 1024 \
  --num-train-epochs 1 \
  --per-device-train-batch-size 2 \
  --gradient-accumulation-steps 1 \
  --logging-steps 20 \
  --save-steps 1000 \
  --disable-eval \
  --no-gradient-checkpointing \
  --resume-from-checkpoint /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-XXXX \
  2>&1 | tee -a /mnt/workspace/train-evidence/modelscope_full_run_01/train-full.log
```

例如，如果最新 checkpoint 是 `checkpoint-5000`，那就把模板里的最后一段替换成：

```text
/mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-5000
```

### 12.5.2 自动找最新 checkpoint

如果你不确定最新 checkpoint 编号，直接先执行：

```bash
ls -d /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-* 2>/dev/null | sort -V | tail -n 1
```

把输出结果复制到上面的标准续训模板里即可。

### 12.5.3 恢复前先检查 checkpoint 是否完整

恢复训练前，建议先看一下目标 checkpoint 目录里有没有关键文件。  
以 `checkpoint-5000` 为例：

```bash
ls -lah /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/checkpoint-5000
```

至少应该能看到这些文件：

- `trainer_state.json`
- `optimizer.pt`
- `scheduler.pt`
- `rng_state.pth`
- `adapter_model.safetensors`
- `adapter_config.json`

如果这些关键文件缺失，不要用这个 checkpoint 做 `resume_from_checkpoint`，改用上一个完整 checkpoint。

恢复成功时，日志里至少要看到：

- tokenized dataset cache 命中，或者重新构建了缺失的 split
- `resume_from_checkpoint=` 不再是 `<none>`
- `entering trainer.train()`

建议额外留一份 checkpoint 目录快照：

```bash
ls -lah /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast | tee /mnt/workspace/train-evidence/modelscope_full_run_01/checkpoint-files.txt
```

full training 完成后检查：

```bash
test -d /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast
test -f /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/adapter_config.json
test -f /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast/adapter_model.safetensors

ls -lh /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast | tee /mnt/workspace/train-evidence/modelscope_full_run_01/adapter-files.txt
tail -n 50 /mnt/workspace/train-evidence/modelscope_full_run_01/train-full.log | tee /mnt/workspace/train-evidence/modelscope_full_run_01/train-log-tail.txt
```

## 13. 创建离线评估环境

```bash
python3 -m venv /mnt/workspace/tanwei/.venvs/edge-eval
source /mnt/workspace/tanwei/.venvs/edge-eval/bin/activate

python -m pip install --upgrade pip setuptools wheel
python -m pip install httpx loguru

python -m pip show httpx | tee /mnt/workspace/train-evidence/modelscope_full_run_01/eval-pip-show-httpx.txt
python -m pip show loguru | tee /mnt/workspace/train-evidence/modelscope_full_run_01/eval-pip-show-loguru.txt

deactivate
```

## 14. 创建服务环境

```bash
python3 -m venv --system-site-packages /mnt/workspace/tanwei/.venvs/central-edge-model-service
source /mnt/workspace/tanwei/.venvs/central-edge-model-service/bin/activate

python -m pip install --upgrade pip setuptools wheel
python -m pip install -r /mnt/workspace/tanwei/central-edge-model-service/requirements.txt

python -m pip show vllm | tee /mnt/workspace/train-evidence/modelscope_full_run_01/service-pip-show-vllm.txt
python -m pip show fastapi | tee /mnt/workspace/train-evidence/modelscope_full_run_01/service-pip-show-fastapi.txt
python -m pip show httpx | tee /mnt/workspace/train-evidence/modelscope_full_run_01/service-pip-show-httpx.txt

deactivate
```

## 15. 生成 service env

```bash
source /mnt/workspace/tanwei/.venvs/central-edge-model-service/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/render_service_env.py \
  --adapter-name edge-traffic-modelscope-fast \
  --adapter-path /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-fast \
  > /mnt/workspace/train-evidence/modelscope_full_run_01/service.env

deactivate
```

然后补齐剩余服务变量：

```bash
cat >> /mnt/workspace/train-evidence/modelscope_full_run_01/service.env <<EOF
MODEL_PATH=/mnt/workspace/tanwei/training/train/qwen3.5-0.8b
MODEL_NAME=qwen3.5-0.8b
HOST=0.0.0.0
PORT=8090
VLLM_HOST=127.0.0.1
VLLM_PORT=8000
VLLM_BASE_URL=http://127.0.0.1:8000
VLLM_GPU_MEMORY_UTILIZATION=0.8
UPSTREAM_TIMEOUT_SECONDS=120
UPSTREAM_TRUST_ENV=false
EOF

cat /mnt/workspace/train-evidence/modelscope_full_run_01/service.env | tee /mnt/workspace/train-evidence/modelscope_full_run_01/service-env.txt
```

## 16. 启动 `central-edge-model-service`

```bash
source /mnt/workspace/tanwei/.venvs/central-edge-model-service/bin/activate

(
  cd /mnt/workspace/tanwei/central-edge-model-service
  set -a
  . /mnt/workspace/train-evidence/modelscope_full_run_01/service.env
  set +a
  nohup sh start.sh > /mnt/workspace/train-evidence/modelscope_full_run_01/central-edge-model-service.log 2>&1 &
  echo $! > /mnt/workspace/train-evidence/modelscope_full_run_01/central-edge-model-service.pid
)

deactivate
```

等健康检查：

```bash
for _ in $(seq 1 120); do
  if curl -fsS http://127.0.0.1:8090/health >/mnt/workspace/train-evidence/modelscope_full_run_01/health.json 2>/dev/null; then
    cat /mnt/workspace/train-evidence/modelscope_full_run_01/health.json
    break
  fi
  sleep 5
done
```

看日志：

```bash
tail -n 100 /mnt/workspace/train-evidence/modelscope_full_run_01/central-edge-model-service.log | tee /mnt/workspace/train-evidence/modelscope_full_run_01/service-log-tail.txt
```

## 17. 发一条最小请求

```bash
cat > /mnt/workspace/train-evidence/modelscope_full_run_01/sample-request.json <<'JSON'
{
  "messages": [
    {
      "role": "system",
      "content": "You are a network traffic classifier. Return JSON only."
    },
    {
      "role": "user",
      "content": "Analyze the following network traffic packet data. Classify as: Normal, Malware, Exploit, C2, DDoS, Scan, or Suspicious.\n\nContext:\n<packet>: <pck>4500003cb1e6400040060000c0a8010ac0a80101005001bb00000001000000005002000000000000"
    }
  ],
  "temperature": 0.1,
  "max_tokens": 96
}
JSON
```

```bash
curl -sS http://127.0.0.1:8090/v1/chat/completions \
  -H 'Content-Type: application/json' \
  --data @/mnt/workspace/train-evidence/modelscope_full_run_01/sample-request.json \
  | tee /mnt/workspace/train-evidence/modelscope_full_run_01/sample-response.json
```

```bash
jq . /mnt/workspace/train-evidence/modelscope_full_run_01/sample-response.json | tee /mnt/workspace/train-evidence/modelscope_full_run_01/sample-response.pretty.json
```

## 18. 跑离线评估

```bash
source /mnt/workspace/tanwei/.venvs/edge-eval/bin/activate
cd /mnt/workspace/tanwei

python training/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py \
  --eval-file /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/data/modelscope_full/eval.jsonl \
  --base-url http://127.0.0.1:8090 \
  --model edge-traffic-modelscope-fast \
  --report-file /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/reports/modelscope_full_edge-traffic-modelscope-fast.json

deactivate
```

检查报告：

```bash
test -f /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/reports/modelscope_full_edge-traffic-modelscope-fast.json
jq . /mnt/workspace/tanwei/training/train/edge_trafficllm_vllm/reports/modelscope_full_edge-traffic-modelscope-fast.json | tee /mnt/workspace/train-evidence/modelscope_full_run_01/eval-report.pretty.json
```

## 19. 证据目录最终至少应包含

跑完后，`/mnt/workspace/train-evidence/modelscope_full_run_01` 里至少要有：

- `git-commit.txt`
- `train-python-version.txt`
- `train-pip-show-*.txt`
- `service-pip-show-*.txt`
- `nvidia-smi.txt`
- `preflight.txt`
- `model-load-probe.txt`
- `manifest.pretty.json`
- `dataset-line-counts.txt`
- `modelscope-train-dry-run.txt`
- `train-fast.log`
- `train-full.log`
- `adapter-files.txt`
- `service-env.txt`
- `health.json`
- `central-edge-model-service.log`
- `sample-request.json`
- `sample-response.json`
- `eval-report.pretty.json`

## 20. 停服务

```bash
if [ -f /mnt/workspace/train-evidence/modelscope_full_run_01/central-edge-model-service.pid ]; then
  kill "$(cat /mnt/workspace/train-evidence/modelscope_full_run_01/central-edge-model-service.pid)" || true
fi
```

## 21. 常见故障定位

### 21.1 `qwen3_5` 识别失败

优先检查：

- `transformers` 版本
- 第 9.2 节的真实模型加载验证是否通过

### 21.2 prereq 输出里出现 `.` 而不是绝对路径

含义：

- 你传进去的不是正确目录

正确做法：

- 直接照本文的绝对路径命令执行
- 不要再用没设对的 shell 变量

### 21.3 数据准备产物为空

优先检查：

- `/mnt/workspace/tanwei/training/train/TrafficLLM_Datasets` 是否真有数据
- `dataset_plan.json` 映射的源文件是否存在
- profile 是否真的是 `modelscope_full`

### 21.4 训练启动就退出

优先检查：

- stage1 adapter 路径
- base model 路径
- `transformers` / `peft` / `trl`

### 21.5 CUDA OOM

优先检查：

- 当前 GPU 显存
- 是否还有别的进程占 GPU

### 21.6 服务起不来

优先检查：

- `/mnt/workspace/train-evidence/modelscope_full_run_01/central-edge-model-service.log`
- `MODEL_PATH`
- `DEFAULT_ADAPTER_PATH`
- 8000 / 8090 端口占用

### 21.7 服务能起，但响应不是合法 contract

优先检查：

- 是否真的走到了默认 adapter
- 训练产物是否损坏
- `parse_status_counts` 是否以 `parse_failed` 为主

## 22. 最终 Go / No-Go

### Go

只有下面同时成立才建议继续：

- full training 已真正完成，不只是 `600-step` fast run
- full training 真实产出 adapter
- 离线报告已落盘
- 最小请求返回正常
- 批量评估 `contract_ok_rate` 可接受
- 服务确实加载了默认 adapter
- 证据目录完整

### No-Go

出现任意一种情况先停下修：

- 仍然需要临时 `PYTHONPATH` overlay 才能加载模型
- 训练产物不完整
- 只完成了 `--max-steps 600` 的验证跑，却把它当成全量训练完成
- 服务没有接住 adapter
- 响应不满足 contract
- 报告大面积 `parse_failed`
- 证据不完整，无法复盘

## 23. 顺序执行清单

1. 跑第 3 节和第 4 节
2. 跑第 6 节确认代码目录
3. 跑第 7 节把 3 类本地大资产手工放到位
4. 跑第 8 节创建训练环境
5. 跑第 9 节做 prereq 和模型加载自检
6. 跑第 10 节生成 `modelscope_full` 数据
7. 跑第 11 节先 dry-run
8. 跑第 12.1 节先完成 fast validation run
9. 跑第 12.2 节和第 12.5 节把 full training 跑完
10. 跑第 13 节创建评估环境
11. 跑第 14-16 节创建服务环境并启动 `central-edge-model-service`
12. 跑第 17 节发最小请求
13. 跑第 18 节生成离线评估报告
14. 对照第 19 节确认全部证据齐了
15. 对照第 22 节做 Go / No-Go

这份文档现在只保留一个假设：仓库代码在 `/mnt/workspace/tanwei`。  
其余大资产都明确写成“你必须自己准备”，证据目录也放到了仓库外。
