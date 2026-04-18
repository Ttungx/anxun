---
name: console-cpa-inspired-mid-redesign-design
description: 将 console 从同页混合信息架构重构为三页明确分工的 CPA 风格中度重构版本
type: project
status: active
updated_at: 2026-04-18
reason_active: console 当前存在三页同页、信息拥挤、导航与页面职责混乱的问题，需要在保留现有能力的前提下完成中度重构
---

# Console CPA-Inspired Mid Redesign Design

## Goal

在不改变现有后端接口能力和核心业务流程的前提下，将 `console` 从“单页混合控制台”重构为“3 个职责明确的主页面”，并将视觉与交互升级为：

- 保留 CPA 的秩序感、留白节奏与容器化布局气质
- 明显提升当前控制台的可读性、信息分层与页面切换感
- 保持“探微”自己的语义与业务结构，不照搬 CPA 页面内容

本轮目标是中度重构，不是推翻重做。

## Context

当前 `console/frontend/src/App.tsx` 存在几个结构性问题：

- `系统总览 / 检测工作台 / 威胁归档` 三个主导航虽然可切换，但 `controlPlaneSection` 被放在三页切换之外，导致三页在视觉和信息上高度重复
- 顶部头区既承担页面标题，又承担重复导航和操作动作，形成“标题区 + 导航区 + 操作区”堆叠
- “边缘节点列表”“最新情报”“全网综合研判”“案件复核”等大块连续堆叠在同一主滚动区内，缺少清晰的 section 间距与层级呼吸感
- 当前页面可读性较差：一屏内同等级信息过多、按钮密度高、长文本连续堆叠、列表与详情缺少主次分工
- 视觉上虽然尝试了暖色浅底和卡片化，但整体更像一张连续大白板，不像 CPA 那种“页面头区 + 多个独立区块容器”的阅读结构

用户明确给出了新的设计边界：

- 采用中度重构，不做保守修补
- 风格参考 CPA，但做探微语义定制，不做高相似度复刻
- 默认首页改为 `系统总览`
- 顶部页头不采用浮动吸顶布局
- 下方大块 section 之间需要采用类似 CPA 的留白节奏和分组方式

## Non-Goals

- 不修改 `console/backend` API 协议
- 不修改 `edge-agent`、`central-agent` 的业务接口语义
- 不重新定义探微产品定位
- 不引入复杂状态管理库
- 不在本轮实现新的业务能力，只重构已有能力的组织方式与展示方式

## Design Principles

### 1. Three Real Pages, Not One Page With Labels

`系统总览 / 检测工作台 / 威胁归档` 必须是三张真正职责不同的页面，而不是同一页大段内容常驻，仅靠标题变化伪装切页。

### 2. CPA Rhythm, Tanwei Semantics

参考 CPA 的：

- 左侧稳定导航
- 页面头区 + section 容器结构
- 宽松留白与柔和边界
- 卡片内层信息有明确主次

但不复制 CPA 的：

- 模块命名
- 配置面板形态
- 表单布局语义

探微的页面语言必须围绕 `edge / task / archive / case review` 展开。

### 3. Non-Sticky Page Header

页面顶部的标题区、状态区和动作区不做 sticky/fixed 浮动。它应像 CPA 一样，作为普通页面头区自然参与页面流布局。

### 4. Section-First Layout

主内容区必须采用 section 容器分组：

- 页面头区
- section A
- section B
- section C

每个 section 自成块状容器，块与块之间有稳定纵向间距，不再使用“一个总容器里连续铺内容”的结构。

### 5. Readability Over Density

相比“一屏塞尽量多信息”，本轮优先：

- 缩短阅读行宽
- 明确页面标题与 section 标题层级
- 通过筛选、列表、详情拆层降低同级噪音
- 通过留白和分组建立阅读路径

## Information Architecture

## Primary Navigation

左侧导航保留三项：

- `系统总览`
- `检测工作台`
- `威胁归档`

每一项只负责主切页，不承担页面内二级导航。

## Page 1: 系统总览

作为默认首页，承担“比赛/答辩场景下先讲清平台全貌”的职责。

### Content Scope

保留：

- 平台运行状态
- edge 在线视图
- 风险分布或关键 KPI
- 最近任务摘要
- 全网综合研判摘要

移除：

- 上传样本表单
- 演示样本库
- 大段威胁证据详情
- 案件复核主操作区

### Reading Order

1. 页面头区：平台定位 + 全局运行状态
2. KPI/态势区：在线 edge、威胁总数、最高风险、最近上报
3. Edge 态势区：边缘节点清单或态势卡
4. 全网研判区：综合分析摘要
5. 最近活动区：最近任务与最近归档入口

## Page 2: 检测工作台

承担“发起检测 + 跟踪任务”的职责。

### Content Scope

保留：

- 样本来源切换
- 本地上传 / 演示样本
- edge 选择
- 广播模式
- 阶段进度与任务状态
- 最近一次结果快照

移除：

- 全量 edge 态势视图
- 案件复核列表
- 历史归档长列表

### Reading Order

1. 页面头区：当前工作模式与最近任务状态
2. 任务创建区：上传、演示样本、edge 选择
3. 阶段链路区：流重组、SVM、LLM、归档
4. 结果快照区：风险等级、威胁数量、带宽压降

## Page 3: 威胁归档

承担“阅读结果 + 看证据 + 做复核”的职责。

### Content Scope

保留：

- 归档筛选
- 历史报告列表
- 归档摘要
- 威胁证据
- 五元组明细
- 案件复核

移除：

- 上传样本入口
- 任务创建控件
- 大型全局态势卡

### Reading Order

1. 页面头区：筛选条件与归档统计
2. 左栏：归档列表 / 案件列表
3. 右栏：归档摘要、证据、五元组、复核结果

## Interaction Design

## Navigation

- 点击左侧导航必须显著改变主内容结构
- 顶部不再提供“前往检测工作台”“查看威胁归档”这种重复导航按钮
- 仅保留真正的页面级动作，例如：
  - 工作台页：重置当前任务态
  - 归档页：刷新归档数据

## Cross-Page Context

保留轻量级全局上下文：

- 当前选中 edge
- 最近任务状态
- 控制面在线状态

但这些上下文只作为辅助状态，不再强行让所有页面共享同一大段内容。

## Archive Readability

`威胁归档` 页面采用“双栏列表-详情”结构：

- 左栏负责选择
- 右栏负责阅读

避免当前长滚动页面中“列表、详情、案件复核”连续堆叠的问题。

## Visual Design

## Overall Direction

方向为“CPA 气质 + 探微业务语义”的浅暖色控制台。

保留：

- 暖白基底
- 柔和边框
- 大圆角 section 容器
- 左侧稳定导航

增强：

- 更清晰的版心和 section 间距
- 更明确的标题层级
- 更轻的阴影和更稳定的边界线
- 更少的同级并列内容

## Page Header

页面头区采用非 sticky 结构：

- 左侧：页面标题与短说明
- 右侧：轻量状态摘要与当前页动作

头区是“普通页面头区”，不是悬浮操作条。

## Section Rhythm

大块 section 容器必须具备：

- 独立的外轮廓
- 内部 header 区
- 固定 vertical gap
- 明确的卡片内层次

参考 CPA 的阅读节奏：

- 页面头区之后留出明显 section 间距
- section 与 section 之间不贴边
- section 内部使用二级卡片，不把所有信息平铺到 section 根层

## Typography

明确 4 级文本：

1. 页面标题
2. section 标题
3. 卡片标题 / 指标主值
4. 正文 / 辅助说明 / eyebrow

中英混排文案应减少连写与长句，避免出现：

- 长中文描述后紧跟英文状态
- 无标点字段串接
- 一行里堆叠过多业务字段

## Component Architecture

## Shell Layer

- `ConsoleShell`
  - 负责左侧导航与主内容容器
- `PageHeader`
  - 负责非 sticky 页头

## Page Layer

- `OverviewPage`
- `WorkspacePage`
- `ArchivePage`

每页只负责本页区块编排。

## Section Layer

建议新增并拆分：

- `PlatformOverviewSection`
- `EdgeInventorySection`
- `NetworkInsightSection`
- `RecentActivitySection`
- `TaskComposerSection`
- `PipelineStatusSection`
- `DetectionSnapshotSection`
- `ArchiveFilterBar`
- `ArchiveListPanel`
- `ArchiveDetailPanel`

## State Strategy

保持 React 内部状态，不引入新库，但状态按职责重新组织：

- shell/navigation state
- control plane state
- workspace task state
- archive reading state

## Files Expected to Change

### Frontend

- `console/frontend/src/App.tsx`
- `console/frontend/src/App.test.tsx`
- `console/frontend/src/App.module.css`
- `console/frontend/src/components/SidebarNav.tsx`
- `console/frontend/src/components/Topbar.tsx`
- 以及新增页面与区块组件文件

### No Backend API Redesign

`console/backend` 仅在发现前端无法表达现有数据时再做最小补充；默认本轮不改协议。

## Testing Strategy

## Frontend Interaction Tests

需要覆盖：

- 默认打开进入 `系统总览`
- 三个主导航切换后，主内容结构显著不同
- 总览页不出现工作台表单与归档重内容
- 工作台页不出现案件复核主列表
- 归档页展示列表-详情结构

## Visual Contract Tests

通过组件结构与 class 断言守住：

- 页头不是 sticky class
- 页面存在 section 容器分组
- 主导航与页头动作不重复

## Acceptance Criteria

1. 点击 `系统总览 / 检测工作台 / 威胁归档` 时，用户能明显感知为三张不同页面
2. `系统总览` 成为默认首页
3. 顶部页头不再采用浮动吸顶
4. “边缘节点列表”“最新情报”等大块之间具备类似 CPA 的 section 间距与分组感
5. 工作台、归档、总览三页职责清晰，不再共享同一块常驻控制面
6. 可读性优于当前版本：信息不再过度拥挤，文本层级更清晰
7. 现有控制台核心能力仍可用：上传、演示样本、任务跟踪、归档阅读、案件复核

## Risks

### Risk 1: 结构重构导致测试大量失效

控制方式：

- 先重写导航与页面职责测试
- 再逐步迁移组件

### Risk 2: 视觉重构过度偏向 CPA，失去探微语义

控制方式：

- 只借鉴布局与阅读节奏
- 保持探微业务命名、操作流与模块边界

### Risk 3: App.tsx 继续过大

控制方式：

- 本轮明确把 shell/page/section 拆开
- 避免继续把新布局逻辑堆回 `App.tsx`

## Done Definition

满足以下条件才算完成：

- 设计 spec 落地为三页明确页面结构
- 前端测试覆盖新导航与页面职责
- 页面头区不浮动
- 总览默认首页
- 视觉节奏与 section 间距完成统一
- 业务能力未丢失
