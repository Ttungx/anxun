# 验证

## 全量验证

Windows 主入口：

```powershell
.\scripts\test.ps1
```

兼容入口：

```bash
bash ./scripts/test.sh
```

覆盖范围：

- 根目录契约测试
- `central-agent`
- `edge-agent`
- `svm-filter-service`
- `console/backend`
- `central-edge-model-service`
- `central-edge-seqcls-service`
- console frontend vitest
- console frontend build

## 局部验证

```powershell
Push-Location services\central-agent
..\..\.venv\Scripts\python -m pytest tests
Pop-Location

Push-Location services\svm-filter-service
..\..\.venv\Scripts\python -m pytest tests
Pop-Location

npm --prefix services\console\frontend test -- --run
```

旧的 WP9/rtk unittest 路径不是当前主路径。

## MS-00 SS0

无外部依赖的 SS0-A/SS0-B 入口：

```powershell
python -m pytest tests/system_scenarios/test_ms00_baseline.py -q
python tests/system_scenarios/test_ms00_baseline.py --output docs/exec-plans/validation/ms00-ss0-report.json
```

报告为 `Mechanics-Only`，不证明检测质量、跨数据集泛化或真实环境效果。
