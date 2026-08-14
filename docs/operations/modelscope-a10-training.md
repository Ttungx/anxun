# ModelScope A10 训练恢复手册

MS-01 云端训练已结束。本手册只用于复现实验或恢复中断 run；没有新的批准，不继续调同源训练步数。结果、哈希和失败实验见 [MS-01 Validation](../exec-plans/validation/01-edge-model-baseline.md)。

## 固定边界

- 环境：A10 24GB、Ubuntu 22.04、CUDA 12.8.1、Python 3.12、PyTorch 2.10.0。
- 单次实例最长 8h；至少预留 30 分钟评估、打包和上传。
- 代码/数据/产物使用 ModelScope CLI 同步；SSH 只执行命令和查看状态。
- token 只通过当前 shell 环境变量注入，不写仓库、文档、日志或 shell history。
- 所有 run/checkpoint 写 `/mnt/workspace` 持久盘；不得覆盖已有证据。
- MiniCPM5 基座、snapshot、task/profile 和源码 identity 任一不匹配即停止。

## 1. 打开实例

```bash
set -euo pipefail
export TANWEI_ROOT=<repo-root>
export TANWEI_VENV=<venv-path>
export TANWEI_MODEL_PATH=<MiniCPM5-1B-path>
export TANWEI_RUNS=/mnt/workspace/tanwei-runs

cd "$TANWEI_ROOT"
nvidia-smi
python3 --version
df -h /mnt/workspace
```

确认 GPU 为 A10、持久盘空间充足且剩余额度覆盖 run hard cap。

## 2. 同步与核验

传输包由本地确定性导出：

```powershell
& .venvs\train\Scripts\python.exe `
  training\adapter_pipeline\scripts\export_modelscope_code_bundle.py `
  --repo-root . --mode code-only `
  --output-dir training\adapter_pipeline\artifacts\modelscope-bundles
```

上传/下载使用 `ms upload`、`ms download`，同时传 `.sha256`。解压前运行：

```bash
python training/adapter_pipeline/scripts/verify_modelscope_bundle.py \
  --bundle <bundle.tar.gz> --manifest <bundle.manifest.json>
sha256sum -c <bundle.tar.gz.sha256>
```

禁止 `--sync` 删除远端文件；禁止通过 scp/rsync 绕过既定传输合同。

## 3. 环境与 preflight

使用已冻结环境；缺失时按 `training/requirements.txt` 新建独立 venv，不修改系统 Python。运行 optimizer 前先执行：

```bash
"$TANWEI_VENV/bin/python" training/adapter_pipeline/scripts/preflight.py \
  --profile <approved-profile.json> \
  --prepared-dir <prepared-snapshot> \
  --model-path "$TANWEI_MODEL_PATH" \
  --report-file <run-root>/preflight.json \
  --load-model
```

preflight 必须确认：A10、包版本、exact base identity、dataset/task/profile/source identity、split overlap、BF16+SDPA load。失败时修复资产，不修改 expected hash。

## 4. 启动或恢复

每次使用新 run root，通过 `tmux` 启动。生成式历史入口为 `scripts/modelscope_train.py`；判别式入口为 `scripts/train_discriminative_adapter.py`。只允许运行已批准 profile。

恢复时必须显式传完整阶段 checkpoint：

```bash
--resume-from-checkpoint <run-root>/checkpoint-<step>
```

阶段 checkpoint 至少包含 adapter/head、optimizer、scheduler 和 trainer state。不得从生成式 checkpoint 恢复判别式训练，不得在损坏目录内从头覆盖。

## 5. 验收与打包

run 完成后至少核验：

- 训练/恢复 step、token 和 wall-clock 连续；
- loss/logits finite，无 OOM/NaN/Inf；
- adapter 可独立重载；
- task/ontology/base/dataset/profile/source hash 一致；
- evaluation、adapter validation、run report、run receipt 均存在且通过。

证据包只包含配置、manifest、日志、报告、receipt、必要 checkpoint hash 和 adapter；不包含基座、原始数据或 token。上传后在另一端再次核验 SHA-256。

## 6. 停止实例

```bash
sync
ps -ef | grep -E 'modelscope_train|train_adapter|train_discriminative' | grep -v grep || true
nvidia-smi
```

确认无训练进程、证据已落持久盘并下载核验后，从 ModelScope 控制台停止实例。关闭网页不等于停止计费。

## 故障速查

| 症状 | 处理 |
|---|---|
| package/base/manifest identity mismatch | 停止；重新同步精确资产，不改 expected value |
| GPU 不是 A10、quota 不足 | 不启动或立即停止实例 |
| 首次 OOM | 只按批准 profile 的预注册降级创建新 run root |
| 第二次 OOM、NaN/Inf | 保留证据并停止 |
| Notebook 断连 | 重新 attach tmux；不启动第二份训练 |
| checkpoint 损坏 | 新建 run root；不覆盖失败目录 |
| 磁盘不足 | 先下载并核验旧 run；不盲删当前 checkpoint |
