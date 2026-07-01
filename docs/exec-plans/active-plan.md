---
name: active-plan
description: 探微 2.0.0 当前基线与后续开发方向
type: project
status: active
updated_at: 2026-07-01
---

# 当前执行计划

## 状态：2.0.0 基线已合并

当前主线已经进入“Windows-first 多 Agent 协作基线”阶段。edge 行为融合、central 结构化记忆/关联检索、case review runner、cross-edge correlation、observability、console case/correlation 展示已经合入主分支。

## 当前架构基线

| 层 | 当前职责 |
|----|----------|
| `console` | 操作入口、任务发起、case/correlation/observability/chat 展示 |
| `edge-agent` | 本地检测闭环、窗口化、行为融合、证据缓存、结构化上报、动作执行 |
| `svm-filter-service` | 轻量 SVM 初筛 |
| `central-edge-model-service` | 共享 edge 分类模型代理 |
| `central-agent` | event ingest、case assignment、memory/correlation、LLM tool runner、review/correction/action |

## 已完成

| Workstream | 结果 |
|-----------|------|
| SVM 特征统一与质量修复 | 统一特征真源，修复 confidence 语义 |
| edge-agent 拆分 | `task_manager.py`、`api_routes.py` 等边界已建立 |
| edge 行为融合 | incident 聚合、行为特征、refined label、local_context 上报 |
| central agent runner | advise/investigate/adjudicate intents 与工具白名单 |
| central 结构化记忆 | cases、case_events、timeline、corrections、assignment audit |
| central 关联检索 | attach/merge/new assignment，case view bundle，cross-edge signals |
| central-edge action loop | context retrieval、action dispatch、ack 状态机 |
| console 协同视图 | case detail、correlation summary、action ledger、observability |
| Windows-first 验证入口 | `scripts/test.ps1` 与 bash 兼容入口并存 |

## 下一步优先级

1. **Windows 原生开发体验收口**
   - 确保 README/文档、脚本、测试输出都以 PowerShell 为主路径。
   - 保留 bash 入口作为兼容路径，但不让 WSL 假设重新进入核心文档。

2. **Central memory 效果评估**
   - 为 attach/merge/new assignment 增加更系统的样本集。
   - 评估 host、IOC、五元组、时间窗口、edge 分布等信号的误合并/漏合并。
   - 将关键误判样本写入 central-agent 回归测试。

3. **LLM harness 稳定性**
   - 继续让 Runner 通过结构化 case bundle 和 tools 构造上下文。
   - 避免把长上下文当作跨调用记忆；跨调用真源仍是数据库。
   - 增加超时、降级、空结果和工具异常的端到端测试。

4. **Console 操作闭环**
   - 强化人工复核队列、action 状态、correction 浏览和 observability 的工作流效率。
   - UI 文案以安全运营工作台为基准，不做营销式页面。

## 暂不做

- 不引入自动训练/自动微调闭环。
- training deferred：correction record 可以导出为训练候选，但运行时不自动训练。
- 不把 raw pcap/payload 作为 central 默认输入。
- 不把旧的固定带宽压降展示指标作为全局验收指标。
- 不把 WSL 作为主开发环境。

## 完成标准

涉及代码或契约变更时，最终验证优先使用：

```powershell
.\scripts\test.ps1
```

兼容验证：

```bash
bash ./scripts/test.sh
```

涉及单服务的开发可以先运行局部测试，但合并前必须说明全量验证结果或明确无法运行的原因。
