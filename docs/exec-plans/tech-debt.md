---
name: tech-debt
description: 技术债务与代码熵管理（console + edge-agent + central-agent）
type: project
---

# 探微 (Tanwei) - 技术债务追踪

---

## 待处理债务

| ID | 模块 | 问题描述 | 发现日期 | 备注 |
|----|------|----------|----------|------|
| TD-021 | docs | `docs/superpowers/` 中 4-20 设计/计划文档功能已实现但归档标记仍为 `active` | 2026-04-21 | 已归档至 completed/ |
| TD-022 | docs | `active-plan.md` 引用已删除的 4-19 文档路径 | 2026-04-21 | 已更新引用，4-19 功能被 4-20 取代 |
| TD-023 | docs | Workstream A/B/C 表格引用 `docs/superpowers/completed/` 路径，实际文档在 `docs/exec-plans/completed/superpowers-specs/` | 2026-04-21 | 已更新路径 |
| TD-015 | docs | Workstream D (central/console presentation) 需最终验证 central/console 对同一 edge 的主风险结论一致性 | 2026-04-18 | incidents 渲染已实现，比赛文档已创建，待最终验收 |

## 已解决债务

| ID | 模块 | 问题描述 | 解决日期 | 解决方案 |
|----|------|----------|----------|----------|
| TD-021 | docs | `docs/superpowers/` 中 4-20 设计/计划文档功能已实现但归档标记仍为 `active` | 2026-04-21 | 已归档至 `docs/exec-plans/completed/superpowers-specs/` 和 `superpowers-plans/` |
| TD-022 | docs | `active-plan.md` 引用已删除的 4-19 文档路径 | 2026-04-21 | 已更新 `active-plan.md`，移除过期引用，添加 4-20 归档记录 |
| TD-023 | docs | Workstream 表格路径过期 | 2026-04-21 | 已更正为 `docs/exec-plans/completed/` 下正确路径 |
| TD-020 | console | Single-Edge Workflow Reliability 修复推进中：代码已实现，前端测试已通过，后端测试需在容器内验证 | 2026-04-21 | 代码已在 commit 9ac48aa 中完成，功能被 4-20 streaming workflow 取代并超出 |
| TD-019 | runtime | Runtime Stability Hardening 计划已创建但实施步骤尚未全部完成 | 2026-04-18 | Task 1-4 全部完成，38 个测试通过 |
| TD-017 | docs | `docs/比赛文档` 需与当前架构同步更新，确保共享 `central-edge-model-service` 与默认单 edge 定向检测等语义描述准确 | 2026-04-18 | 比赛文档已切换到 `central-edge-model-service + vLLM + HuggingFace weights` 现状 |
| TD-018 | agents | `llm-service-engineer` agent 已退役但文件保留在 `.claude/agents/` | 2026-04-18 | 已标记 DEPRECATED 并包含迁移指南，保留作为历史参考 |
| TD-016 | docs | `central-edge-model-service` 设计/计划已存在但目录未创建，vLLM 迁移尚未启动 | 2026-04-18 | 已创建服务目录、默认 compose 链路和 `/v1/chat/completions` 代理入口 |
| TD-012 | edge-agent | 多 Edge 实际联动与批量校验路径仍缺少集成 | 2026-04-14 | `WP-9` 已完成并通过多 Edge 验证链路，测试覆盖多 Edge event package、case/review、network analyze 与 governance |
| TD-013 | console | `central_client.py` 仅捕获 `httpx.RequestError`，`HTTPStatusError`（4xx/5xx）逃逸降级路径 | 2026-04-15 | 全部 11 处 fallback catch 扩大为 `httpx.HTTPError`，polling/result 响应增加 `raise_for_status()` |
| TD-014 | retired-edge-runtime | 已退役旧 edge 运行时曾依赖手动放置 `vendor/llama-server`，clean checkout 无法构建 | 2026-04-15 | 当时已改为 pinned artifact (`llama-server.tar.gz`) + SHA-256 校验；当前该运行时已清理出主仓默认路径 |
| TD-010 | contract-governance | 端云契约尚无自动化 schema 漂移检查 | 2026-04-11 | 已新增 `central-agent/tests/test_contract_governance.py`，用真实 `edge-agent` report mapper 输出校验 `EdgeReportIn` 契约与 forbidden 字段红线 |
| TD-007 | console | 中央分析代理接口只有 latest 视图，历史报告检索能力不足 | 2026-04-10 | console 已实现 `/api/edges/{edge_id}/reports` 代理与归档历史切换 UI |
| TD-006 | edge-agent | 尚未直接上报 `EdgeIntelligenceReport` 到 `central-agent` | 2026-04-09 | edge-agent 已自动上报 `EdgeReportIn`，状态写入 `task.result.meta.central_reporting` |
| TD-008 | deployment | 主 compose 默认未纳入 central-agent 服务 | 2026-04-08 | docker-compose.yml 已纳入 central-agent 服务定义，支持外部 LLM 配置 |
| TD-009 | central-agent | 归档目前为内存存储，重启后丢失历史报告 | 2026-04-08 | 已引入 SQLite 持久化存储（`central-agent/app/storage.py`） |
| TD-005 | console | 前端组件未拆分，单文件过大 | 2026-04-06 | 已重构为模块化组件结构（SidebarNav、OverviewBand、WorkflowChain 等） |
| TD-011 | docs | 文档仍以旧架构命名描述系统 | 2026-04-07 | 已切换到 `console + edge-agent + central-agent` 体系并重写核心文档 |

---

## AI Slop 警示记录

### 过度工程化

```python
# 禁止：过度抽象
class FeatureExtractorFactory: ...

# 推荐：直接实现
def extract_features(packets: List[Packet]) -> Dict: ...
```

### 巨型依赖

```python
# 禁止
import pandas as pd

# 推荐
features_dict = {"packet_count": 10, ...}
```

---

## 审查周期

每两周扫描：

- TODO/FIXME 注释
- 端云契约漂移
- 旧命名残留（`edge-test-console`、`agent-loop`）
- 依赖大小与性能基准
- 退役 agent 定义文件清理
