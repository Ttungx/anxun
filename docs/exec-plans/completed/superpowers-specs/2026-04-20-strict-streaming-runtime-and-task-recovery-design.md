---
name: strict-streaming-runtime-and-task-recovery-design
description: Console 生命周期感知与任务恢复语义设计
type: project
status: completed
completed_at: 2026-04-20
archived_at: 2026-04-21
---

# Strict Streaming Runtime + Task Recovery Design (已完成)

## 核心成果

- **`stalled` 状态**: 替代超时即失败的固定超时机制
- **真实进度透传**: 运行时驱动的进度展示
- **任务恢复与重连**: 刷新后自动恢复最近未完成任务

## 关键决策

1. 任务状态机扩展：`pending -> active -> stalled -> completed/failed`
2. 进度来源从固定映射值改为运行时快照
3. 前端维护 `last_active_task_id` 用于刷新恢复

## 代码落地

- `console/backend/app/main.py`: `/api/tasks/active` 端点
- `console/frontend/src/App.tsx`: 任务恢复逻辑
- `console/frontend/src/pages/WorkspacePage.tsx`: 进度展示

## 测试覆盖

- `console/backend/tests/test_task_recovery.py`
- `console/frontend/src/App.test.tsx`: 恢复场景测试

## 相关文档

- 同期设计: `2026-04-20-streaming-windowed-workflow-design.md`
