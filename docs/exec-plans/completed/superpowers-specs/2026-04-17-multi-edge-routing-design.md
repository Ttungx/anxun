---
name: multi-edge-routing-design
description: 多 edge 测试入口语义设计
type: subproject
status: completed
completed_at: 2026-04-17
---

# Multi-Edge Routing Design (已完成)

## 核心成果

- **默认单 edge 定向上传**: `EDGE_URL_MAP` 默认仅含 `edge1`
- **显式广播模式**: 支持多 edge 并行检测

## 关键决策

1. 默认单 edge，多 edge 需显式配置 `EDGE_URL_MAP`
2. `/api/edges` 仅返回可路由 edge

## 代码落地

- `console/backend/app/main.py`: `EDGE_URL_MAP` 解析与 edge 过滤
