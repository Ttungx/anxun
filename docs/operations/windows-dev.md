# Windows 开发

Windows 是默认开发主机。

## 基线

- 代码、Git、IDE、Python venv、npm 在 Windows 侧运行。
- Docker Desktop 可使用 WSL2 后端，但 WSL 不是开发真源。
- Python 使用 3.12，虚拟环境放在仓库根目录 `.venv\`（由uv创建）。
- Node.js 20+。

## 初始化

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pip install -r services\central-agent\requirements.txt
.\.venv\Scripts\python -m pip install -r services\edge-agent\requirements.txt
.\.venv\Scripts\python -m pip install -r services\console\backend\requirements.txt
.\.venv\Scripts\python -m pip install -r services\central-edge-model-service\requirements.txt
.\.venv\Scripts\python -m pip install -r services\svm-filter-service\requirements.txt
npm --prefix services\console\frontend install
```
