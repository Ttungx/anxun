# new_tun

`new_tun` 是一个面向 Google Colab 和魔搭社区 Notebook 的本地工作区，用于把 `Qwen3.5-0.8B` 按照 TrafficLLM 风格做双阶段适配，并提供统一的代理推理入口。

## 目录说明

- `new_tun/config/`
  任务元数据、输出 Schema 与注册表模板。
- `new_tun/train/`
  第一阶段、第二阶段和注册表构建脚本。
- `new_tun/colab/`
  Colab 启动器与打包脚本。
- `new_tun/modelscope/`
  魔搭社区 Notebook 启动器。
- `new_tun/infer/`
  路由、输出标准化与单入口代理运行时。

## 快速开始

1. 安装依赖：
   `pip install -r new_tun/requirements-colab.txt`
2. 在 Colab 运行第一阶段：
   `python new_tun/colab/colab_train.py --mode stage1 --model-path /content/qwen3.5-0.8b --instruction-file /content/datasets/instruction.json --stage1-output /content/outputs/qwen3.5-traffic-instruction`
3. 在魔搭社区运行第一阶段：
   `python new_tun/modelscope/modelscope_train.py --mode stage1 --model-path /mnt/workspace/qwen3.5-0.8b --instruction-file /mnt/workspace/datasets/instruction.json --stage1-output /mnt/workspace/outputs/qwen3.5-traffic-instruction`
4. 运行单任务第二阶段：
   `python new_tun/colab/colab_train.py --mode stage2-task --model-path /content/qwen3.5-0.8b --traffic-file /content/datasets/ustc-tfc-2016_detection_packet_train.json --task-code MTD --stage1-output /content/outputs/qwen3.5-traffic-instruction`
5. 构建注册表：
   `python new_tun/train/build_registry.py --model-path /content/qwen3.5-0.8b --stage1-adapter outputs/qwen3.5-traffic-instruction --registry-path new_tun/config/registry.real.json --task-adapter MTD outputs/qwen3.5-mtd`
6. 运行推理：
   `python new_tun/infer/run_agent.py --registry-config new_tun/config/registry.real.json --input-text "frame.protocols: eth:ip:tcp:tls, encrypted tunnel, openvpn"`

更完整的环境说明见：

- `new_tun/COLAB_QUICKSTART.md`
- `new_tun/MODELSCOPE_QUICKSTART.md`

## 打包上传到 Colab

示例：

```bash
python new_tun/colab/create_bundle.py \
  --mode stage2-task \
  --task-code MTD \
  --instruction-file TrafficLLM_Datasets/instructions/instruction.json \
  --traffic-file TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json \
  --zip
```

这会在本地生成一个可上传到 Colab 的目录或 zip 包，其中包含 `new_tun` 代码和所选数据文件。
