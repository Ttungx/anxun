# Colab Quickstart

这份说明对应当前上传包：

- `F:/weitiao/colab_bundle/new_tun_bundle_upload.zip`

注意：

- 当前 zip **不包含** 基座模型 `qwen3.5-0.8b`
- 你需要在 Colab 中自行准备模型目录，例如：
  - 上传并解压到 `/content/qwen3.5-0.8b`
  - 或挂载 Google Drive，把模型目录放在 Drive 中

## 1. 上传 zip 到 Colab

在 Colab 新建 Notebook，先执行：

```python
from google.colab import files
uploaded = files.upload()
```

选择上传：

- `new_tun_bundle_upload.zip`

如果模型也要手动上传，可以额外上传模型压缩包，再在后续步骤里解压。

## 2. 解压 bundle

```bash
!rm -rf /content/new_tun_bundle_upload
!mkdir -p /content/new_tun_bundle_upload
!unzip -q /content/new_tun_bundle_upload.zip -d /content/new_tun_bundle_upload
%cd /content/new_tun_bundle_upload
!find . -maxdepth 2 -type f | sort | head -n 50
```

## 3. 安装依赖

```bash
!python -m pip install -r /content/new_tun_bundle_upload/new_tun/requirements-colab.txt
```

安装后先检查关键版本：

```bash
!python - <<'PY'
import transformers, torch, peft, datasets, huggingface_hub
print("transformers", transformers.__version__)
print("torch", torch.__version__)
print("peft", peft.__version__)
print("datasets", datasets.__version__)
print("huggingface_hub", huggingface_hub.__version__)
PY
```

如果 `transformers` 版本低于 `5.5.0`，请强制升级：

```bash
!python -m pip install -U "transformers>=5.5.0" "peft>=0.18.1" "datasets>=4.8.4" "huggingface_hub>=1.8.0"
```

## 4. 准备模型目录

如果你上传了模型压缩包，例如 `qwen3.5-0.8b.zip`：

```bash
!rm -rf /content/qwen3.5-0.8b
!mkdir -p /content/qwen3.5-0.8b
!unzip -q /content/qwen3.5-0.8b.zip -d /content/qwen3.5-0.8b
!ls /content/qwen3.5-0.8b
```

如果你使用 Google Drive 中的模型目录：

```python
from google.colab import drive
drive.mount("/content/drive")
```

然后把下面命令中的模型路径替换成你的实际目录，例如：

```text
/content/drive/MyDrive/qwen3.5-0.8b
```

## 5. 先跑一轮 smoke 验证

### 5.1 第一阶段 smoke

```bash
!python /content/new_tun_bundle_upload/new_tun/colab/colab_train.py \
  --mode stage1 \
  --model-path /content/qwen3.5-0.8b \
  --instruction-file /content/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/instructions/instruction.json \
  --stage1-output /content/outputs/qwen3.5-traffic-instruction-smoke \
  --max-steps 1 \
  --num-train-epochs 1
```

### 5.2 单任务第二阶段 smoke

```bash
!python /content/new_tun_bundle_upload/new_tun/colab/colab_train.py \
  --mode stage2-task \
  --model-path /content/qwen3.5-0.8b \
  --traffic-file /content/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json \
  --task-code MTD \
  --stage1-output /content/outputs/qwen3.5-traffic-instruction-smoke \
  --outputs-root /content/outputs \
  --max-steps 1 \
  --num-train-epochs 1
```

## 6. 生成注册表并做推理 smoke

```bash
!python /content/new_tun_bundle_upload/new_tun/train/build_registry.py \
  --model-path /content/qwen3.5-0.8b \
  --stage1-adapter /content/outputs/qwen3.5-traffic-instruction-smoke \
  --registry-path /content/new_tun_bundle_upload/new_tun/config/registry.real.json \
  --task-adapter MTD /content/outputs/qwen3.5-mtd
```

```bash
!python /content/new_tun_bundle_upload/new_tun/infer/run_agent.py \
  --registry-config /content/new_tun_bundle_upload/new_tun/config/registry.real.json \
  --input-text "frame.protocols: eth:ip:tcp:tls, encrypted tunnel, openvpn"
```

如果输出里出现：

- `task_code: EVD`
- 且返回了完整 JSON

说明代理入口和路由链路已经跑起来了。

## 7. 正式训练建议

先把 smoke 跑通，再把步数改大。

### 第一阶段正式版

```bash
!python /content/new_tun_bundle_upload/new_tun/colab/colab_train.py \
  --mode stage1 \
  --model-path /content/qwen3.5-0.8b \
  --instruction-file /content/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/instructions/instruction.json \
  --stage1-output /content/outputs/qwen3.5-traffic-instruction-real \
  --max-steps 500 \
  --num-train-epochs 1
```

### 单任务第二阶段正式版

```bash
!python /content/new_tun_bundle_upload/new_tun/colab/colab_train.py \
  --mode stage2-task \
  --model-path /content/qwen3.5-0.8b \
  --traffic-file /content/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json \
  --task-code MTD \
  --stage1-output /content/outputs/qwen3.5-traffic-instruction-real \
  --outputs-root /content/outputs \
  --max-steps 1000 \
  --num-train-epochs 1
```

## 8. 全任务第二阶段

当前 bundle 已自动生成：

- `/content/new_tun_bundle_upload/new_tun/config/tasks.bundle.json`

它把数据路径改成了 bundle 内部路径，可直接用于 `stage2-all`：

```bash
!python /content/new_tun_bundle_upload/new_tun/colab/colab_train.py \
  --mode stage2-all \
  --model-path /content/qwen3.5-0.8b \
  --stage1-output /content/outputs/qwen3.5-traffic-instruction-real \
  --outputs-root /content/outputs \
  --tasks-config /content/new_tun_bundle_upload/new_tun/config/tasks.bundle.json \
  --max-steps 1000 \
  --num-train-epochs 1
```

这个模式会按 `tasks.bundle.json` 中的 10 个任务真实数据路径依次执行。

## 9. 常见问题

### `ModuleNotFoundError`

优先检查是否在 zip 解压目录下执行，且依赖是否已安装：

```bash
!python -m pip install -r /content/new_tun_bundle_upload/new_tun/requirements-colab.txt
```

### 找不到模型目录

确认 `--model-path` 对应的目录中至少有：

- `config.json`
- `tokenizer.json`
- `model.safetensors...`

### 显存不够

先降低：

- `--max-steps`
- `--per-device-train-batch-size`
- `--gradient-accumulation-steps`

必要时先只做 smoke。
