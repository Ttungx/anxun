---
name: console-single-edge-workflow-reliability-repair-design
description: 修复 console 在单 edge 部署下的错误路由、mock 成功回退和标签漂移问题，恢复真实可验证的检测工作流
type: project
status: active
updated_at: 2026-04-19
reason_active: 当前 console 在单 edge 部署下仍暴露 edge2/edge3 并将不可达任务伪装为成功，导致检测工作流不可信，需要先恢复单 edge 模式下的真实可靠性
---

# Console Single-Edge Workflow Reliability Repair Design

## Goal

在不修改现有核心业务协议的前提下，修复 `console -> edge-agent -> central-agent` 检测工作流在单 edge 部署下的真实性与可靠性问题，使系统满足以下目标：

- 单 edge 部署下只能将任务发往真实可达的 edge
- edge 不可达时任务必须明确失败，不能再伪装成成功
- 前端不能继续误导用户选择当前不可投递的 edge
- 标签输出必须稳定归一，避免 `mailware`、`Botnet`、`C&C` 等漂移破坏结果口径
- 使用 `Tinba.pcap` 等恶意样本时，能够区分“真实完成工作流”和“只拿到了伪造结果”

本轮目标是可靠性修复，不是新增业务能力，也不是多 edge 扩容。

## Context

最近一次用户测试使用 `Tinba.pcap` 时，前端出现“流程中断 / 本次任务未能完成，需要重新提交样本”的提示，但同时又显示了恶意标签结果。排查后确认当前系统存在三个结构性问题：

- `console/backend` 在未显式配置 `EDGE_URL_MAP` 的情况下，仍默认补出 `edge2` 和 `edge3` 的内部地址
- 当前实际部署并未启用 `multi-edge` profile，因此 `edge-agent-edge2` / `edge-agent-edge3` 并不存在
- 检测任务路由到不可达 edge 后，`console/backend` 没有让任务失败，而是静默生成 mock result 并把任务标记为 `completed`

这导致系统出现严重的“假完成”问题：

- 用户看到了标签和结果卡片
- 但结果并非真实 edge 推理链路产物
- 也不代表本次任务真实写入了 `central-agent`
- `威胁归档 / 案件复核` 无法保证读到的是本次任务的真实结果

同时，标签体系还存在隐患：

- `edge-agent/app/traffic_tokenizer.py` 仍在提示模型输出 `Botnet`、`C&C`、`Other`
- `edge-agent/app/classification_contract.py` 只接受 `Malware`、`Exploit`、`C2`、`Scan`、`DDoS`、`Suspicious`、`Normal`
- 这会导致真实恶意样本出现标签漂移，甚至因为 typo 或别名被降级成 `Suspicious`

## Problem Statement

当前系统把“拿到一个可展示对象”误当成“工作流完成”，这在单 edge 部署下会直接破坏检测可信度。

本轮要解决的不是单个 UI bug，而是以下链路定义错误：

1. 当前可分析 edge 的来源不可信
2. 不可达 edge 的失败没有被显式暴露
3. mock fallback 污染了检测成功态
4. 标签集合和模型提示词不一致

## Non-Goals

- 不扩展当前部署为真实多 edge 运行
- 不修改 `central-agent` 的核心事件/案件协议
- 不重做 `console` 页面结构
- 不调整训练数据、模型权重或推理服务架构
- 不引入新的状态管理库
- 不修改与本次修复无关的文档

## Design Principles

### 1. Real Reachability Over Historical Visibility

控制台工作台中的“可投递 edge”必须来自当前可路由配置，而不是来自 central 中历史上出现过的 edge 记录。

### 2. Fail Closed, Not Fake Success

edge 不可达、DNS 失败、HTTP 错误、轮询超时等情况都必须让任务进入显式失败态。开发态 mock 不得再污染真实检测结果。

### 3. One Deployment Mode, One Truth

单 edge 模式下，前后端都只能暴露单 edge 真实能力。若将来需要多 edge，只能通过显式环境配置打开。

### 4. Label Contract Must Be Canonical

无论模型返回 `mailware`、`Botnet`、`C&C` 或大小写变体，最终进入工作流的标签都必须归一到统一集合。

### 5. Archive Success Requires Real Workflow Completion

“检测完成”不等于“工作流真实完成”。至少要保证本次结果来自真实 edge 检测链，而不是 fallback mock。

## Scope

## In Scope

- `console/backend` 的 edge 路由、失败处理、可用 edge 暴露逻辑
- `console/frontend` 的 edge 选择、失败显示、工作台约束
- `edge-agent` 标签归一化与提示词契约统一
- 与上述修复直接相关的测试补充与更新

## Out of Scope

- `central-agent` 的存储模型变更
- 多 edge compose profile 行为重设计
- 新增“degraded mode”产品能力
- 新的归档筛选维度

## Functional Requirements

### FR1. Single-Edge Availability Contract

在未显式配置 `EDGE_URL_MAP` 时，`console/backend` 只能认为 `edge1` 可路由。

### FR2. Strict Edge Target Validation

当用户请求 `edge2` 或 `edge3`，但这些 edge 不在当前路由表中时，后端必须拒绝任务，而不是隐式降级。

### FR3. No Mock Completion On Edge Failure

当 `httpx.HTTPError`、DNS 失败、连接失败、轮询超时发生时，任务必须变为 `failed`，不能返回 mock result。

### FR4. Frontend Must Respect Available Edges

工作台页只能基于 `/api/edges` 返回的当前可用 edge 创建任务。不可用 edge 不应继续作为检测目标出现。

### FR5. Failed Tasks Must Preserve Useful Errors

失败态 UI 必须保留明确原因，例如：

- `edge3 not available in current deployment`
- `edge-agent request failed`
- `detection polling timeout`

而不是只显示笼统的“流程中断”。

### FR6. Canonical Label Normalization

进入工作流的最终标签必须归一为以下集合：

- `Malware`
- `Exploit`
- `C2`
- `Scan`
- `DDoS`
- `Suspicious`
- `Normal`

并至少支持这些别名或 typo 归一：

- `mailware` -> `Malware`
- `malware` -> `Malware`
- `Botnet` -> `Malware` 或 `C2`，按当前项目约定落地
- `C&C` -> `C2`
- `Other` -> `Suspicious`

## Technical Design

## Backend

### Edge URL Map

`console/backend/app/main.py` 中的 `EDGE_URL_MAP` 构建逻辑应改为：

- 默认只注册 `edge1`
- 只有显式 `EDGE_URL_MAP` 环境变量存在时，才追加其他 edge
- 不再硬编码补出 `edge-agent-edge2` / `edge-agent-edge3`

### Edge Filtering

`/api/edges` 返回结果应以 `central-agent` 的 edge inventory 为基础，再按当前 console 可路由 edge 集合进行交集过滤。

### Detection Failure Handling

`_process_single_edge_detection()` 中：

- `httpx.HTTPError` 不再触发 `generate_mock_result()`
- 直接返回结构化 `failed`
- 上层任务状态落为 `failed`

### Multi-Edge Behavior

保留现有 multi-edge 分支结构，但仅在显式配置多个 edge 时生效。单 edge 环境下不再出现“伪多 edge”。

## Frontend

### Edge Selection

`App.tsx` 中：

- `selectedEdgeId` 必须始终属于当前 `edges`
- 当 edge 列表刷新后选中值失效，应自动回退到第一个有效 edge

### Workspace Constraints

`WorkspacePage.tsx` 中：

- 广播目标只能显示当前可用 edge
- 若只有一个 edge，可继续显示广播控件，但不能制造多节点假象

### Failure Experience

失败态保持通用框架，但必须展示具体错误消息，不再让“流程中断”吞掉根因。

## Edge-Agent

### Classification Contract

`classification_contract.py` 新增标签归一化层，在 whitelist 校验前先完成 alias/typo normalization。

### Prompt Alignment

`traffic_tokenizer.py` 的提示词必须与 contract 的 canonical label 集合一致，不能继续鼓励输出 contract 不接受的标签。

## Testing Strategy

### Backend Tests

新增或更新以下测试：

- 默认 `EDGE_URL_MAP` 只包含 `edge1`
- 未知 edge 请求必须失败
- `httpx.HTTPError` 时任务必须 `failed`
- `/api/edges` 仅返回当前可路由 edge

### Frontend Tests

新增或更新以下测试：

- 单 edge 模式下工作台只使用 `edge1`
- 无效 `selectedEdgeId` 自动回退
- 失败任务不进入 completed archive
- UI 保留明确失败原因

### Edge-Agent Tests

新增或更新以下测试：

- `mailware`、`Botnet`、`C&C` 等别名正确归一
- prompt 与 contract 标签集合一致

## Acceptance Criteria

- 单 edge 部署下，`/api/edges` 只返回 `edge1`
- 工作台不能再把 demo 检测发往 `edge3`
- edge 不可达时任务明确失败，不再出现 mock completed
- `Tinba.pcap` 测试时，要么真实跑通 `edge1`，要么明确失败，不能出现“有标签但工作流是假完成”
- 前端失败态能看到具体错误原因
- 标签输出稳定落到 canonical label 集合
- 相关前后端测试通过

## Validation Scenario

使用 `Tinba.pcap` 作为最小恶意样本验证：

1. 启动当前单 edge compose 栈
2. 确认 `/api/edges` 仅返回 `edge1`
3. 在工作台提交 `Tinba.pcap`
4. 验证任务要么真实通过 `edge1` 跑完，要么明确失败
5. 若成功，检查 central 是否收到了真实 report/event
6. 若失败，前端必须显示明确失败原因

## Risks

- 取消 mock fallback 后，过去“看起来还能演示”的路径会转成显式失败
- 对 `/api/edges` 过滤后，概览页可能不再显示历史 `edge2` / `edge3`
- 标签归一化映射若选择不当，会影响既有标签统计口径

## Mitigations

- 将“工作台可投递 edge”与“归档历史 edge 记录”概念分离
- 保留 multi-edge 能力，但通过显式环境变量开启
- 用测试锁定 canonical label 映射，避免后续再漂移
