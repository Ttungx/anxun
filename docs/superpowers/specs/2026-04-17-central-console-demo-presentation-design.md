---
name: central-console-demo-presentation-design
description: central 与 console 的 incident-first 消费设计，并包含比赛用人读文档交付边界
type: subproject
status: in_progress
updated_at: 2026-04-18
depends_on:
  - edge-guardrail-aggregation-design (incidents 结构) - COMPLETED
  - multi-edge-routing-design (上传入口语义) - COMPLETED
implementation_status: |
  - central-agent incidents 支持: IMPLEMENTED (central-agent/app/models.py)
  - console incident-first 渲染: IMPLEMENTED (console/frontend/src/lib/view-models.ts, ResultArchive.tsx)
  - 比赛文档: CREATED (docs/比赛文档/)
  - 验收: PENDING (需验证 central/console 对同一 edge 的主风险结论一致性)
---

# Central, Console, and Competition Presentation Design

## Goal

让 `central-agent`、`console` 和 `docs/比赛文档` 一起讲述同一个可信的风险故事，而不是各自消费不同层次的数据、产生不同口径。

## Scope

本子设计负责：

- central 侧对 enriched report payload 的兼容
- console 默认从 raw threats 切换到 incidents-first 呈现
- `docs/比赛文档` 下的人读材料交付

本子设计不负责：

- 重新定义 edge 分类契约
- 重新定义上传 routing 语义

## Design

### Central Compatibility

central 侧模型和 console backend client 需要接受更丰富的结果结构，包括：

- `incidents`
- `summary`
- `context`
- 每条 threat 的最终标签与 guardrail 来源

### Console Presentation

console 首屏应优先展示：

- 事件 headline
- 风险等级
- 关键证据
- 影响流数

threat 明细仍然保留，但放在次级视图中。

### Competition Docs Boundary

比赛说明文档单独落在 `docs/比赛文档`，只给人阅读，不参与 `docs/superpowers` 这套 agent 工作流。它们需要和运行时真实语义保持一致，尤其是：

- 1 个 `llm-service` 可以服务多个 edge
- 3 个 edge 代表 3 个区域，不是 3 份副本
- 默认检测是单 edge 定向，广播只是显式对比模式

## Files

- `central-agent/app/models.py`
- `console/backend/app/central_client.py`
- `console/backend/tests/test_control_plane.py`
- `console/frontend/src/components/ResultArchive.tsx`
- `console/frontend/src/components/ResultArchive.test.tsx`
- `console/frontend/src/lib/view-models.ts`
- `console/frontend/src/App.test.tsx`
- `docs/比赛文档/README.md`
- `docs/比赛文档/项目概览.md`
- `docs/比赛文档/系统架构与部署说明.md`
- `docs/比赛文档/演示与测试数据说明.md`

## Acceptance Criteria

1. central 与 console 对同一 edge 的主风险结论一致
2. console 首屏默认展示 incident，而不是 threat 噪声列表
3. 比赛文档描述的架构语义与系统真实行为一致

## Dependency

本子设计依赖：

- Workstream B 提供 incident-aware 结果结构
- Workstream C 提供稳定的 edge-targeted 上传语义
