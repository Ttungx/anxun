---
name: edge-central-collab-phase1
description: 已归档：Edge/Central 协作闭环第一阶段执行计划（2026-04 全部完成）
type: project
status: completed
completed_at: 2026-04-13
---

# 探微 (Tanwei) - 已归档：Edge/Central 协作闭环第一阶段

> **归档日期**: 2026-04-13 | **状态**: 全部完成 | 见 `git log` 提交 `b552dbc` 至 `d2d9388`

## 里程碑：Edge / Central 协作闭环第一阶段

**目标**：把系统从“edge 单点上报 + central 单次分析”推进到“event package 上报 + case review loop + controlled retrieval/action + correction fact store”，同时保持边缘独立可用与带宽压降率 > 70% 的核心 KPI。

## 阶段目标

1. 命名与认知统一：`console / edge-agent / central-agent`。
2. 端云契约升级：`EventPackageIn` 成为当前案件协作主契约，`EdgeReportIn` 作为 archive 兼容保留。
3. 协作边界明确：edge 负责 `sense -> assess -> cache -> act`，central 负责 `ingest -> review -> resolution`。
4. 控制台收口：console 能同时查看 Edge 报告、cases、corrections，并触发案件 review。
5. 训练执行 deferred：先完成纠错事实沉淀与导出预留，不启动训练流水线。

## 工作包状态

- [x] **WP-1 命名迁移与三层边界收口**
  - `edge-test-console -> console`
  - `agent-loop -> edge-agent`
  - `console / edge-agent / central-agent` 职责边界已统一

- [x] **WP-2 central-agent archive + case storage**
  - reports archive 已保留
  - `cases / case_events / case_timeline / corrections` 已落到 SQLite
  - correction record 已可查询，作为后续持续学习事实库输入

- [x] **WP-3 edge-agent 事件上报主契约**
  - 检测完成后自动构建并上报 `EventPackageIn`
  - 上报状态写入 `task.result.meta.central_reporting`
  - `retrieval_handle` 已包含 `evidence_id`、TTL、可回拉级别
  - central 不可用时仅告警，不阻断 edge 本地闭环

- [x] **WP-4 central review loop**
  - `POST /api/v1/events` 已建立案件
  - `GET /api/v1/cases` / `GET /api/v1/cases/{case_id}` 已可查询
  - `POST /api/v1/cases/{case_id}/review` 已可执行一次案件 review
  - `GET /api/v1/corrections` 已可返回纠错记录
  - correlation summary 已纳入案件详情

- [x] **WP-5 edge evidence cache + central-to-edge 补证**
  - edge 已落地 evidence cache
  - `GET /api/v1/events/{event_id}/context` 已支持分级 retrieval
  - `POST /api/v1/actions` 已支持 `increase_observation` / `track_entity`
  - central 已通过 `EDGE_CONTEXT_URL_MAP` 具备回拉前提

- [x] **WP-6 console case visibility**
  - console backend 已代理 cases / corrections / review API
  - console frontend 已提供案件与纠错可视化面板
  - 案件列表在详情加载/错误时保持可见

- [x] **WP-7 文档与治理同步**
  - `architecture / api_specs / deployment / active-plan` 已同步为当前事实来源
  - contract governance 已覆盖事件契约、补证链路、training deferred 规则
  - 文档已明确 training deferred，但 correction/export readiness 在范围内

## 模块状态

| 模块 | 状态 | 说明 |
|------|------|------|
| `console/` | ✅ | 统一控制台（FastAPI + React），含案件与纠错面板 |
| `edge-agent/` | ✅ | 边缘检测五阶段工作流 + event package 上报 + evidence cache |
| `central-agent/` | ✅ | reports archive + case review loop + correction fact store |
| `svm-filter-service/` | ✅ | 32 维特征在线过滤 |
| `llm-service/` | ✅ | edge 本地 llama.cpp 推理 |

## 后续保留项（不在当前执行范围）

- 训练 / 微调 / 重训流水线
- 模型版本发布、回滚和灰度
- correction/export 的自动训练触发器
- 更细粒度的 central case 状态机

## 当前红线提醒

- 禁止原始 pcap/payload 上云。
- 每个 Edge 必须可独立检测、独立查询、独立上报。
- central-to-edge retrieval 必须走受控句柄，不得默认上传原始窗口。
- 全网综合研判必须手动触发。
- `console` 必须保持统一入口角色。
- training 仍 deferred，但 `case`、`retrieval`、`corrections`、导出预留必须继续保留。
