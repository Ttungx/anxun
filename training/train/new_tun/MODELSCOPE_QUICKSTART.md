# ModelScope Quickstart

这份说明对应当前上传包：

- `F:/weitiao/colab_bundle/new_tun_bundle_upload.zip`

当前训练逻辑与 Colab 版本一致，但入口改成了更适合魔搭社区的：

- `new_tun/modelscope/modelscope_train.py`

这个入口支持两种模型来源：

- `--model-path`：你已经把基座模型放在实例本地目录
- `--model-id`：直接从魔搭社区按模型 ID 拉取

## 1. 准备工作目录

魔搭社区 Notebook 一般会把持久化工作目录挂到 `/mnt/workspace`。下面命令都按这个目录写，如果你的实例目录不同，替换成实际路径即可。

```bash
cd /mnt/workspace
unzip -q new_tun_bundle_upload.zip -d /mnt/workspace/new_tun_bundle_upload
cd /mnt/workspace/new_tun_bundle_upload
```

## 2. 安装依赖

```bash
python -m pip install -r /mnt/workspace/new_tun_bundle_upload/new_tun/requirements-colab.txt
```

如果你准备用 `--model-id` 直接下载模型，再补装：

```bash
python -m pip install modelscope
```

## 3. 检查 GPU

```bash
python - <<'PY'
import torch
print("cuda:", torch.cuda.is_available())
print("device:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no gpu")
PY
```

## 4. 第一阶段 smoke

如果你已经有本地模型目录：

```bash
python /mnt/workspace/new_tun_bundle_upload/new_tun/modelscope/modelscope_train.py \
  --mode stage1 \
  --model-path /mnt/workspace/qwen3.5-0.8b \
  --instruction-file /mnt/workspace/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/instructions/instruction.json \
  --stage1-output /mnt/workspace/outputs/qwen3.5-traffic-instruction-smoke \
  --max-steps 1 \
  --num-train-epochs 1
```

如果你想直接从魔搭社区下载模型，把上面的 `--model-path` 换成：

```bash
--model-id <your-modelscope-model-id>
```

可选参数：

- `--model-revision <revision>`
- `--model-cache-dir /mnt/workspace/model_cache`

## 5. 单任务第二阶段 smoke

```bash
python /mnt/workspace/new_tun_bundle_upload/new_tun/modelscope/modelscope_train.py \
  --mode stage2-task \
  --model-path /mnt/workspace/qwen3.5-0.8b \
  --traffic-file /mnt/workspace/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json \
  --task-code MTD \
  --stage1-output /mnt/workspace/outputs/qwen3.5-traffic-instruction-smoke \
  --outputs-root /mnt/workspace/outputs \
  --max-steps 1 \
  --num-train-epochs 1
```

如果你使用 `--model-id`，同样只替换模型参数即可。

## 6. 正式训练

第一阶段：

```bash
python /mnt/workspace/new_tun_bundle_upload/new_tun/modelscope/modelscope_train.py \
  --mode stage1 \
  --model-path /mnt/workspace/qwen3.5-0.8b \
  --instruction-file /mnt/workspace/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/instructions/instruction.json \
  --stage1-output /mnt/workspace/outputs/qwen3.5-traffic-instruction-real \
  --max-steps 500 \
  --num-train-epochs 1
```

单任务第二阶段：

```bash
python /mnt/workspace/new_tun_bundle_upload/new_tun/modelscope/modelscope_train.py \
  --mode stage2-task \
  --model-path /mnt/workspace/qwen3.5-0.8b \
  --traffic-file /mnt/workspace/new_tun_bundle_upload/datasets/TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json \
  --task-code MTD \
  --stage1-output /mnt/workspace/outputs/qwen3.5-traffic-instruction-real \
  --outputs-root /mnt/workspace/outputs \
  --max-steps 1000 \
  --num-train-epochs 1
```

全任务第二阶段：

```bash
python /mnt/workspace/new_tun_bundle_upload/new_tun/modelscope/modelscope_train.py \
  --mode stage2-all \
  --model-path /mnt/workspace/qwen3.5-0.8b \
  --stage1-output /mnt/workspace/outputs/qwen3.5-traffic-instruction-real \
  --outputs-root /mnt/workspace/outputs \
  --tasks-config /mnt/workspace/new_tun_bundle_upload/new_tun/config/tasks.bundle.json \
  --max-steps 1000 \
  --num-train-epochs 1
```

## 7. 后续推理验证

注册表构建与推理脚本不变，只需要把路径换成魔搭实例里的实际路径。
