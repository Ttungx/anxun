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
| 当前计划 | `docs/exec-plans/active-plan.md` |
| 技术债 | `docs/exec-plans/tech-debt.md` |
| SVM 训练与特征 | `services/svm-filter-service/feature_extractor.py`（代码即文档） |

## 核心约束

1. `console` 是唯一控制台，不绕过 `edge-agent` 直接调用模型服务。
2. `central-agent` 仅用外部 LLM API，不本地常驻巨型模型。
3. `central-agent` 不可用时不阻断 `edge-agent` 本地闭环。
4. 端云只传结构化情报，带宽压降 > 70%。
5. 禁止 torch/transformers/pandas 进运行时。

## 开发约束

1. git信息采用中文，必要的词语可采用英文

## 开发流程

- **小 bug**：复现 → 定位根因 → 最小修改 → 验证。
- **新功能**：先 superpowers/brainstorming 确认需求，再写代码。
- **复杂改动**：先列影响范围、服务边界、API 变化、验证命令。
- 完成前必须跑 `./scripts/test.sh`，不允许只凭代码阅读宣称完成。

## 验证

```bash
./scripts/test.sh   # 全量回归（pytest + npm test + build）
```

## MCP 工具约定

工作流中已集成 4 组 MCP 工具（Zread×3、Codegraph×4、Playwright×23、GitHub×26），按场景约定如下：

| 工具域 | 使用场景 | 约定 |
|--------|----------|------|
| **Zread** | 查 GitHub 上游文档/源码 | 优先于 WebFetch：直接走 GitHub API 读 repo，不回退 HTTP |
| **Codegraph** | 本地代码符号搜索、调用链、依赖追踪 | 优先于 Grep：符号定位用 `codegraph_search`，调用链用 `codegraph_callers`，文件全貌用 `codegraph_node`（传 `symbolsOnly:true`），跨域探索用 `codegraph_explore` |
| **Playwright** | UI 验证、截图、网络调试 | 定位用 `browser_snapshot`，交互用 `browser_click`/`browser_type`/`browser_fill_form`，网络抓包用 `browser_network_requests`，运行 JS 用 `browser_evaluate`，截图用 `browser_take_screenshot` |
| **GitHub** | PR/Issue/远程文件/搜索 | 文件批操用 `push_files`，搜索用 `search_code`，创建 PR 前必须全量测试绿；合并用 squash，大结果分页 |
