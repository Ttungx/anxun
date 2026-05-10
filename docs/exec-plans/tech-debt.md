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
| TD-026 | docs | `completed/` 目录移至 .gitignore 后，多个文档仍引用 `2026-04-21-archive-summary.md` | 2026-04-22 | 已修复：CLAUDE.md、docs/README.md、active-plan.md、agents.md |
| TD-025 | docs | `agent-operating-model.md` 已精简为索引文件，指向 `agent-harness.md` | 2026-04-21 | 合并重叠内容 |

## 已解决债务

| ID | 模块 | 问题描述 | 解决日期 | 解决方案 |
|----|------|----------|----------|----------|
| TD-015 | console | Workstream D (central/console presentation) 需最终验证 central/console 对同一 edge 的主风险结论一致性 | 2026-05-10 | 已新增契约测试锁定 console edge inventory 以 central latest report 的 `risk_level` / `threat_count` 为准，避免 archive summary 与 latest report 漂移 |
| TD-024 | docs | 文档错误宣称 `docs/superpowers/` 已移除并归档到 `completed/`，与当前仓库现状不符 | 2026-04-23 | 已修复：README、active-plan、tech-debt 同步回当前结构 |
| TD-021 | docs | `docs/superpowers/` 中旧设计/计划文档状态说明与后续目录治理曾发生漂移 | 2026-04-21 | 已收敛为“执行资料保留在 docs/superpowers，后续按需要再沉淀/归档” |
| TD-022 | docs | `active-plan.md` 引用已删除的 4-19 文档路径 | 2026-04-21 | 已更新 `active-plan.md`，移除过期引用 |
| TD-023 | docs | Workstream 表格路径过期 | 2026-04-21 | 已更正为当前有效入口，避免继续引用失效归档路径 |
| TD-020 | console | Single-Edge Workflow Reliability 修复 | 2026-04-21 | 代码已在 commit 9ac48aa 中完成，功能被 4-20 streaming workflow 取代 |
| TD-019 | runtime | Runtime Stability Hardening 计划实施 | 2026-04-18 | Task 1-4 全部完成，38 个测试通过 |
| TD-017 | docs | `docs/比赛文档` 需与当前架构同步更新 | 2026-04-18 | 已切换到 vLLM 现状 |
| TD-018 | agents | `llm-service-engineer` agent 已退役但文件保留 | 2026-04-18 | 已标记 DEPRECATED |
| TD-016 | docs | `central-edge-model-service` 设计/计划已存在但目录未创建 | 2026-04-18 | 已创建服务目录 |
| TD-012 | edge-agent | 多 Edge 实际联动与批量校验路径缺少集成 | 2026-04-14 | WP-9 已完成 |
| TD-013 | console | `central_client.py` 仅捕获 `httpx.RequestError` | 2026-04-15 | 已扩大为 `httpx.HTTPError` |
| TD-014 | retired-edge-runtime | 已退役旧 edge 运行时依赖手动放置 vendor | 2026-04-15 | 已改用 pinned artifact |
| TD-010 | contract-governance | 端云契约尚无自动化 schema 漂移检查 | 2026-04-11 | 已新增 `test_contract_governance.py` |
| TD-007 | console | 中央分析代理接口只有 latest 视图 | 2026-04-10 | 已实现历史报告检索 |
| TD-006 | edge-agent | 尚未直接上报到 `central-agent` | 2026-04-09 | 已实现自动上报 |
| TD-008 | deployment | 主 compose 默认未纳入 central-agent | 2026-04-08 | 已纳入 |
| TD-009 | central-agent | 归档为内存存储 | 2026-04-08 | 已引入 SQLite 持久化 |
| TD-005 | console | 前端组件未拆分 | 2026-04-06 | 已重构为模块化 |
| TD-011 | docs | 文档仍以旧架构命名描述系统 | 2026-04-07 | 已切换到新体系 |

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
- 文档膨胀与冗余（如本此瘦身行动）
