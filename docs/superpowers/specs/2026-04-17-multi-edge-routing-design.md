---
name: multi-edge-routing-design
description: 多 edge 测试入口语义设计，负责默认单 edge 定向上传和显式广播模式
type: subproject
status: implemented
updated_at: 2026-04-17
implementation: console/backend/app/edge_routing.py
---

# Multi-Edge Routing Design

## Goal

把项目测试入口从“模糊的默认目标”修正为“默认单 edge 定向检测”，并只在显式启用时允许广播到多个 edge，以符合校园多区域边缘节点的真实语义。

## Scope

本子设计负责：

- 目标 edge 的选择与解析
- broadcast 模式的显式开关和目标列表
- console backend / frontend 的请求与展示语义

本子设计不负责：

- edge 分类和 guardrail 内部逻辑
- central/console 的 incident-first 展示

## Design

### Default Behavior

普通检测请求必须带一个明确的 `edge_id`，且默认只向这个 edge 创建任务。

### Broadcast Behavior

广播模式必须满足：

- 只有显式 `broadcast_enabled=true` 才能生效
- 广播目标必须来自明确的 `broadcast_edge_ids`
- UI 与接口都要清楚说明这是“对比/压测”而非普通检测

### API Shape

检测请求建议稳定为：

```json
{
  "sample_id": "永恒之蓝.pcapng",
  "edge_id": "edge2",
  "broadcast_enabled": false,
  "broadcast_edge_ids": []
}
```

## Files

- `console/backend/app/edge_routing.py`
- `console/backend/app/main.py`
- `console/backend/tests/test_demo_samples.py`
- `console/frontend/src/api/client.ts`
- `console/frontend/src/types/api.ts`
- `console/frontend/src/App.tsx`
- `console/frontend/src/lib/view-models.test.ts`

## Acceptance Criteria

1. 未启用广播时，普通检测只会命中被选中的一个 edge
2. 启用广播时，系统必须显式返回投递的 edge 列表
3. UI 中能区分“普通单 edge 检测”和“广播对比模式”

## Dependency

这一条线可以独立于 edge 内部分类逻辑先行推进，但其结果要被 Workstream D 的展示逻辑准确消费。
