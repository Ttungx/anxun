---
name: msf0-runtime-reliability-development
description: FND-01 Edge pending 窗口修复、数量守恒和低成本路径可观测性实施规格
type: development-spec
status: approved
updated_at: 2026-08-10
---

# FND-01 Development Spec：Runtime Reliability Pack

## 授权与目标

本包属于 [MS-F0](../roadmaps/f0-cross-roadmap-foundations.md)，已获实施授权。目标是修复当前 Edge 静默遗漏并建立可靠计数，不实现完整 MS-02 多路径 runtime。

## 当前事实

- `DeepAnalysisScheduler.enqueue()` 将低置信窗口放入 `_pending_promotion`；`run_detection_pipeline` 主循环只检查 queued/inflight。
- only-pending 时循环不会进入；`total_windows` 却包含 pending，形成静默未消费和不完整进度。
- queue depth、窗口日志和部分 counters 不包含 pending；scheduler 没有 completed/deferred/expired/dropped 台账。
- `<3` 包 flow 不进入 SVM；SVM 阴性只增加 `normal_count`。
- SVM response 已有 `boundary_recall`，Edge pipeline 未消费；当前 provider failure 直接使 task failed。

## 范围

### R1 pending 修复

- 主循环存活条件包含 pending；
- `start_available()` 在 only-pending 与 mixed queue 下都能前进；
- per-flow effective limit 与 pending drain 一致；
- pending 进入分析前不绕过必要的合并/去重语义；
- 不改变默认 `max_inflight` 和模型调用接口。

### R2 数量守恒

定义本包机械不变量：

```text
submitted = queued + inflight + pending + analyzed + failed_current_semantics
```

本包不引入 MS-02 的 defer/expire/drop 产品语义；若对象无法进入现有终态，测试必须失败，而不是新造一个含糊状态。

### R3 低成本路径观测

- 显式记录 observed flow、prefilter-ready flow、short flow、SVM negative、SVM positive、boundary-recalled flow；
- queue depth/snapshot/log 统一包含 queued/inflight/pending；
- `normal_flows_dropped` 保持 legacy 统计语义，不改写为安全真值；
- 新字段只做 additive，Console 未消费时不得破坏旧 response。

### R4 boundary provenance

- 为内部 window/scheduled window 增加带默认值的 boundary-recall provenance；
- 从 SVM response 传至本地 threat/result metadata；
- 缺失时显式为 unknown/incomplete，不伪造 `false` 证据；
- 若写入跨服务 Event 字段，必须同步 Current contract 和跨服务测试；首选先保留在本地结构化结果。

### R5 失败观测

- 为当前 SVM/model failure 增加 provider、error code、affected stage、queue snapshot；
- 保持当前 task failure 行为，不在本包改成 degraded completion；
- Central reporting failure 不改变本地终态的现有保护继续通过。

## 非目标

- Risk Router、RoutePolicy、Signal/Fusion、audit sampler；
- bounded high-risk/audit/exploration queues；
- provider retry/defer/expire/degraded completion；
- 模型资源预算、ModelPackage 接入或 threshold 调优；
- SVM 重训和训练数据读取。

## 预计代码边界

- `services/edge-agent/app/main.py`；
- `services/edge-agent/app/deep_analysis_scheduler.py`；
- `services/edge-agent/app/deep_analysis_progress.py`；
- `services/edge-agent/app/windowing.py`；
- `services/edge-agent/app/svm_client.py`；
- 必要时 `services/svm-filter-service/app/main.py` 的 boundary contract 文档化，不改模型；
- 对应 edge/SVM tests；
- 若外部字段变化，同步 `docs/contracts/api.md` 和前端类型/测试。

实现前必须用 CodeGraph 复核这些符号；若实际 write set 超出，先更新本 Spec Decision Log。

## 实施任务

1. 写 only-pending 管线失败测试，证明当前遗漏。
2. 最小修复循环与 scheduler drain；保持 mixed/high-confidence 顺序。
3. 增加 scheduler/window conservation snapshot 和断言。
4. 增加 short/SVM-negative/boundary counters 与 provenance。
5. 增加当前 provider failure snapshot，不改变终态。
6. 检查 Console/backend 对 additive counters 的兼容。
7. 跑 targeted tests，记录 before/after。

## 测试

至少覆盖：

- scheduler only-pending、mixed queue、effective-limit、mark_done；
- pipeline 全低置信窗口不会静默完成；
- short flow observed-not-ready；
- SVM boundary margin 内提升、边界外不提升、batch/single 一致；
- boundary provenance present/missing；
- current SVM/model failure 仍为明确 task failed；
- Central unavailable 本地 completed 行为不回归。

建议命令：

```powershell
python -m pytest services/edge-agent/tests/test_deep_analysis_scheduler.py -q
python -m pytest services/edge-agent/tests/test_deep_analysis_progress.py -q
python -m pytest services/edge-agent/tests/test_pipeline_reporting.py -q
python -m pytest services/edge-agent/tests/test_flow_sketch_store.py -q
python -m pytest services/svm-filter-service/tests/test_svm_service.py -q
```

## 完成门

- only-pending/mixed queue 数量守恒；
- 所有提交窗口可解释地到达当前既有终态；
- short/SVM-negative/boundary/pending 可观察；
- legacy result/API 和 provider failure 语义保持；
- 未引入重依赖；
- targeted tests 和父 Spec 集成验证通过。

## 回滚

代码回滚恢复旧 counters/loop；新字段必须 additive 且有默认值。不得依赖数据库迁移。若 boundary 字段进入 wire，必须支持旧 consumer 忽略并可关闭输出。

