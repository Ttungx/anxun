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
- `console/backend`
- `central-edge-model-service`
- console frontend vitest
- console frontend build

## 局部验证

```powershell
Push-Location services\central-agent
..\..\.venv\Scripts\python -m pytest tests
Pop-Location

npm --prefix services\console\frontend test -- --run
```

旧的 WP9/rtk unittest 路径不是当前主路径。
