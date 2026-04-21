---
name: streaming-windowed-workflow-design
description: Post-SVM 混合窗口重组与有界深度分析调度器设计
type: project
status: completed
completed_at: 2026-04-20
archived_at: 2026-04-21
---

# Streaming Windowed Workflow Design (已完成)

## 核心成果

- **六阶段执行模型**: `packet_intake -> flow_sketch -> svm_prefilter -> windowed_reassembly -> deep_analysis -> archive_report`
- **Post-SVM 混合窗口重组**: `windowing.py` 实现流量感知窗口重组
- **有界深度分析调度器**: `deep_analysis_scheduler.py` 实现优先级队列 + 并发限制

## 关键决策

1. SVM 预筛后按 `svm_confidence` 分流：高置信度直接归档，低置信度进入深度分析
2. 窗口重组采用 `flow_key + time_window` 双重索引
3. 深度分析采用 `promotion_confidence=0.85` 的晋升机制

## 代码落地

- `edge-agent/app/windowing.py`: 窗口重组逻辑
- `edge-agent/app/deep_analysis_scheduler.py`: 调度器
- `edge-agent/app/main.py`: 六阶段流水线集成

## 测试覆盖

- `edge-agent/tests/test_windowing.py`: 窗口重组测试
- `edge-agent/tests/test_deep_analysis_scheduler.py`: 调度器测试

## 相关文档

- 同期设计: `2026-04-20-strict-streaming-runtime-and-task-recovery-design.md`
- 实施计划: `../superpowers-plans/2026-04-20-streaming-windowed-workflow-plan.md`
