---
name: active-plan
description: 当前执行计划（无活跃里程碑 - Phase 2 已完成）
type: project
status: completed
phase: phase-2
---

# 探微 (Tanwei) - 当前执行计划

## 状态：Phase 2 - Multi-Edge Collaboration & Ops（已完成）

`Phase 1`（Edge/Central 协作闭环第一阶段）已于 `2026-04-13` 完成归档，覆盖 `WP-1` 至 `WP-7`。

`Phase 2`（Multi-Edge Collaboration & Ops）已于 `2026-04-15` 完成归档，覆盖 `WP-8` 至 `WP-11`。

当前无活跃里程碑。下一阶段计划待定。

Phase 1 归档计划见 `docs/exec-plans/completed/2026-04-edge-central-collab-phase1.md`。

## 阶段目标

在不突破既有端云边界和部署红线的前提下，完成多 Edge 协同的部署收口、集成验证、中心侧跨 Edge 关联增强，以及控制台多 Edge 控制面增强。

## 阶段划分

- `Phase 1`：单 Edge 到 Edge/Central 协作闭环，已归档完成
- `Phase 2`：多 Edge 协同与运维化增强，已归档完成

## 工作包状态

- [x] **WP-8 多 Edge 拓扑与部署收口** `completed`
  - **目标**：支持 `2 ~ 3` 个 `edge-agent` 实例并行运行，具备独立 `edge_id` 和受控接入关系。
  - **范围**：多 Edge 编排方式、`edge_id` 区分、central 接入兼容、资源与配置约束。
  - **交付物**：多 Edge 部署方案、配置约定、启动与路由规则文档；`central-agent` 的 `EDGE_CONTEXT_URL_MAP` 透传与部署契约回归测试。
  - **完成情况**：已通过配置契约测试与 compose 验证收口，提交见 `a4a077b`。

- [x] **WP-9 多 Edge 集成验收与治理** `completed`
  - **目标**：补齐多 Edge 上报、建案、复核与全网分析的可重复验证链路。
  - **范围**：多 Edge 上报校验、案件创建与 review 校验、手动 network analyze 校验、结构化上云治理校验。
  - **交付物**：端到端多 Edge 验证路径、治理校验项、关闭 `TD-012` 的验收依据。
  - **验收标准**：存在可重复执行的多 Edge 验证流程；手动全网分析可基于多 Edge 数据执行；禁止原始 `pcap/payload` 上云的红线继续成立。
  - **完成情况**：已补齐多 Edge 上报、case/review、network analysis 与 governance 验证链路。

- [x] **WP-10 Central 跨 Edge 关联增强** `completed`
  - **目标**：强化 `central-agent` 作为跨 Edge 认知平面的案件关联能力。
  - **范围**：案件详情中的 correlation summary 增强、同实体/同 IOC/同时间窗的跨 Edge 关联信号、review 与 investigation 语义增强。
  - **交付物**：更清晰的跨 Edge 关联展示、更明确的中心侧 review 输出、面向操作员的关联说明。
  - **验收标准**：至少一种跨 Edge 关联结果可端到端查询与复核；案件详情能清楚说明关联来源与归因。
  - **完成情况**：已实现 `correlation_summary` 中的 `cross_edge_signals`、`cross_edge_signal_count`、`time_window` 字段；`case_reviewed` 输出包含 `review_scope`、`correlated_edge_ids`、`signal_count`、`top_signals`；提交见 `2d41f81`。

- [x] **WP-11 Console 多 Edge 控制面增强** `completed`
  - **目标**：让 `console` 从基础可视化升级为面向多 Edge 的实用控制面。
  - **范围**：按 `edge_id` 浏览与筛选、跨 Edge 案件导航、统一的手动 network analyze 入口、局部失败下的可用性保持。
  - **交付物**：多 Edge 浏览/筛选能力、Edge 级与网络级操作入口收口、详情失败时仍保持列表可用的交互约定。
  - **验收标准**：管理员可从单一入口浏览多个 Edge、查看案件并触发全网分析；详情加载或报错时列表可见性保持稳定。
  - **完成情况**：已实现 `analyze_network` 的 `edge_ids` 筛选参数；`CorrelationSummary` 类型与 `CaseReviewPanel` 展示跨 Edge 关联信号；前端测试覆盖多 Edge 场景；提交见 `1b6c1e8`。

## 当前不在范围内

- 训练 / 微调 / 重训流水线
- 模型版本发布、回滚和灰度自动化
- 自动触发全网综合研判
- 默认上传原始 `pcap` / `payload` 到 `central-agent`

## 风险与红线

- `console` 仍是唯一统一控制台
- 每个 Edge 必须保持独立检测、独立查询、独立上报能力
- 原始 `pcap`、原始 `payload`、完整十六进制包内容不得默认上云
- 全网综合研判仍为管理员手动触发
- 多 Edge 扩展不得破坏当前轻量部署约束与资源红线

## 退出条件

`Phase 2` 已于 `2026-04-15` 满足所有退出条件：

- [x] `WP-8` 至 `WP-11` 全部完成
- [x] 多 Edge 部署与验证路径完成文档化
- [x] central 跨 Edge 关联能力可演示、可复核
- [x] console 多 Edge 控制面达到可操作状态

Phase 2 归档文档见 `docs/superpowers/plans/2026-04-14-phase2-plan-index.md`。

## Notes

Key concepts: **case** collaboration, evidence **retrieval**, **console** control plane, model **training** (deferred).
