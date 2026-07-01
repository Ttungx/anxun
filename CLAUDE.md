# 探微 (Tanwei) — 开发路书

> 本文件是项目导航入口。详细知识在 `docs/`，代码契约在测试里。

## 架构总览

```
console → edge-agent → svm-filter-service / central-edge-model-service
console → central-agent
edge-agent ⇄ central-agent（仅结构化情报，禁止原始 pcap/payload 上云）
```

## 必读文档（按场景）

| 场景 | 文档 |
|------|------|
| 架构、边界、红线、分词 | `docs/design-docs/architecture.md` |
| API 契约 | `docs/references/api_specs.md` |
| 部署与运行 | `docs/references/deployment.md` |
| Windows 开发环境搭建与运维 | `docs/references/windows-dev-setup.md` |
| 当前计划 | `docs/exec-plans/active-plan.md` |
| 技术债 | `docs/exec-plans/tech-debt.md` |
| SVM 训练与特征 | `services/svm-filter-service/feature_extractor.py`（代码即文档） |

## 开发环境

项目开发环境永久采用 **Windows 编辑 + WSL2 提供 Docker** 拓扑：

- **项目代码位于 Windows 磁盘**（如 `E:\...\anxun`，WSL 视角为 `/mnt/e/.../anxun`）。
- **编辑、Git、IDE 全在 Windows 侧**。
- **Python 虚拟环境用 [uv](https://docs.astral.sh/uv/) 创建在项目根目录 `.venv/`**（Windows 下为 `.venv\Scripts\`，脚本已做跨平台探测）。
- **Docker Desktop 后端为 WSL2**，复用现有 Ubuntu distro 仅作容器引擎。
- **GPU**：vLLM 经 NVIDIA Windows 驱动的 WSL2 GPU 支持直通，无需在 WSL 内另装 Linux 驱动。
- **`scripts/*.sh` 是 bash 脚本，必须在 WSL 终端或 Git Bash 执行**（Windows cmd/PowerShell 无 bash）；Python / npm 命令可在 Windows 侧用本地 venv 跑，也可走容器。

## 核心约束

1. `console` 是唯一控制台，不绕过 `edge-agent` 直接调用模型服务。
2. `central-agent` 仅用外部 LLM API，不本地常驻巨型模型。
3. `central-agent` 不可用时不阻断 `edge-agent` 本地闭环。
4. 端云只传结构化情报，带宽压降 > 70%。
5. 禁止 torch/transformers/pandas 进运行时。

## 开发约束

1. git 提交信息采用中文，必要的技术词语可采用英文。
2. 复杂改动先列影响范围、服务边界、API 变化、验证命令。

## 开发流程

- **小 bug**：复现 → 定位根因 → 最小修改 → 验证。
- **新功能**：先 superpowers/brainstorming 确认需求，再写代码。
- **复杂改动**：先列影响范围、服务边界、API 变化、验证命令。
- 完成前必须跑 `./scripts/test.sh`，不允许只凭代码阅读宣称完成。

## 验证

```bash
./scripts/test.sh   # 全量回归（pytest + npm test + build），在 WSL 终端或 Git Bash 执行
```

## MCP 工具约定

工作流中已集成 4 组 MCP 工具（Zread×3、Codegraph×4、Playwright×23、GitHub×26），按场景约定如下：

| 工具域 | 使用场景 | 约定 |
|--------|----------|------|
| **Zread** | 查 GitHub 上游文档/源码 | 优先于 WebFetch：直接走 GitHub API 读 repo，不回退 HTTP |
| **Codegraph** | 本地代码符号搜索、调用链、依赖追踪 | 优先于 Grep：符号定位用 `codegraph_search`，调用链用 `codegraph_callers`，文件全貌用 `codegraph_node`（传 `symbolsOnly:true`），跨域探索用 `codegraph_explore` |
| **Playwright** | UI 验证、截图、网络调试 | 定位用 `browser_snapshot`，交互用 `browser_click`/`browser_type`/`browser_fill_form`，网络抓包用 `browser_network_requests`，运行 JS 用 `browser_evaluate`，截图用 `browser_take_screenshot` |
| **GitHub** | PR/Issue/远程文件/搜索 | 文件批操用 `push_files`，搜索用 `search_code`，创建 PR 前必须全量测试绿；合并用 squash，大结果分页 |


<!-- headroom:rtk-instructions -->
# RTK (Rust Token Killer) - Token-Optimized Commands

When running shell commands, **always prefix with `rtk`**. This reduces context
usage by 60-90% with zero behavior change. If rtk has no filter for a command,
it passes through unchanged — so it is always safe to use.

## Key Commands
```bash
# Git (59-80% savings)
rtk git status          rtk git diff            rtk git log

# Files & Search (60-75% savings)
rtk ls <path>           rtk read <file>         rtk grep <pattern>
rtk find <pattern>      rtk diff <file>

# Test (90-99% savings) — shows failures only
rtk pytest tests/       rtk cargo test          rtk test <cmd>

# Build & Lint (80-90% savings) — shows errors only
rtk tsc                 rtk lint                rtk cargo build
rtk prettier --check    rtk mypy                rtk ruff check

# Analysis (70-90% savings)
rtk err <cmd>           rtk log <file>          rtk json <file>
rtk summary <cmd>       rtk deps                rtk env

# GitHub (26-87% savings)
rtk gh pr view <n>      rtk gh run list         rtk gh issue list

# Infrastructure (85% savings)
rtk docker ps           rtk kubectl get         rtk docker logs <c>

# Package managers (70-90% savings)
rtk pip list            rtk pnpm install        rtk npm run <script>
```

## Rules
- In command chains, prefix each segment: `rtk git add . && rtk git commit -m "msg"`
- For debugging, use raw command without rtk prefix
- `rtk proxy <cmd>` runs command without filtering but tracks usage
<!-- /headroom:rtk-instructions -->
