---
name: agent-harness
description: Tanwei agent 路由、ownership、交付闭环、协作模型与 harness engineering 原则
type: reference
---

# Agent Harness Guide

## 1. Purpose

本文件定义仓库内 Claude Code agents 的执行协作规则，重点保障三层架构下的职责清晰与交付闭环。

默认闭环：

`lead-agent -> specialist -> evaluator-agent -> doc-gardener`

## 2. Core Principles

来源：OpenAI "Harness engineering: leveraging Codex in an agent-first world" (2026-02-11)

1. **Humans steer. Agents execute.**
2. **Repository knowledge must be the system of record.**
3. **Large monolithic instruction files decay quickly.**
4. **Architecture and taste should be enforced mechanically where possible.**
5. **Repeated failures should become new tools, docs, checks, or cleanup loops.**
6. **Evaluation must be independent from implementation.**
7. **行为改变必须同步文档，尤其 architecture/api/deployment。**

## 3. Agent Layers

### Control Plane
- `lead-agent`: 跨服务拆解、路由、验收口径、harness 治理
- `brainstorm-architect`: 方案探索、优化扫描、问题重构（不直接落地实现）

### Execution Plane
- `edge-agent-engineer`: `edge-agent/` 编排、上报契约、central-to-edge action 接收
- `central-agent-engineer`: `central-agent/` 归档、案件 review loop、纠错事实库、central-to-edge action dispatch
- `console-developer`: `console/` 管理员流与展示面
- `svm-filter-engineer`: `svm-filter-service/` 在线推理与加载路径
- `central-edge-model-service-engineer`: `central-edge-model-service/` vLLM 共享分类服务
- `detection-ml-engineer`: SVM 离线训练、特征工程、artifact 演进
- `traffic-security-analyst`: 流量语义判定、威胁标签解释
- `data-scientist`: 实验设计、统计比较、数据分析
- `docker-expert`: Dockerfile/compose/部署 wiring

### Evaluation Plane
- `evaluator-agent`: 独立验收，不 owning 实现

### Documentation Plane
- `doc-gardener`: 文档、计划、harness 一致性治理
- `competition-doc-generator`: 竞赛文档生成（白皮书、申报书、答辩讲稿）

> `llm-service-engineer` 已退役（vLLM 迁移后由 `central-edge-model-service-engineer` 取代）。

## 4. Service Ownership

| 路径/服务 | Owner | 边界说明 |
|------|------|------|
| `console/` | `console-developer` | 统一控制台，不 owning 检测/研判内部 |
| `edge-agent/` | `edge-agent-engineer` | 边缘检测闭环与上报契约，不 owning central 内部 |
| `central-agent/` | `central-agent-engineer` | 情报归档、单 Edge 分析、全网分析，不 owning 边缘检测 |
| `svm-filter-service/` runtime | `svm-filter-engineer` | 在线过滤服务 |
| `svm-filter-service/models/` training | `detection-ml-engineer` | 训练数据、特征工程与模型演进 |
| `central-edge-model-service/` | `central-edge-model-service-engineer` | 共享 edge 分类模型服务 |
| 多容器运行边界 | `docker-expert` | compose、依赖、资源与失败策略 |

## 5. Default Workflow

1. 用户任务默认先进入 `lead-agent`
2. `lead-agent` 明确 `task / scope / constraints / acceptance`
3. 方案不稳或需求发散时，先调用 `brainstorm-architect`
4. 派发到对应执行 agent
5. 实现完成后交给 `evaluator-agent`
6. 通过后由 `doc-gardener` 更新知识库与计划状态
7. `lead-agent` 汇总并决定是否继续下一轮

## 6. Required Repo Assets

| 文件 | 职责 |
|------|------|
| `CLAUDE.md` | 导航图与红线入口 |
| `docs/design-docs/architecture.md` | 架构与端云边界真源 |
| `docs/references/api_specs.md` | 接口与契约真源 |
| `docs/references/deployment.md` | 运行依赖与失败策略真源 |
| `docs/references/agent-harness.md` | 路由、ownership、handoff 真源（本文件） |
| `docs/exec-plans/*.md` | 当前计划与技术债真源 |

## 7. Required Task Packet

每个执行 agent 接单时都应具备最小输入：

- `task`: 要完成什么
- `scope`: 允许修改哪些目录或服务
- `constraints`: 架构、性能、依赖、安全红线
- `acceptance`: 什么证据算完成
- `contract_impact`: 是否影响 `EdgeIntelligenceReport` 或 central API

## 8. Mandatory Handoffs

1. 所有实现变更必须进入 `evaluator-agent`
2. 影响接口、架构、计划或知识库的变更必须进入 `doc-gardener`
3. `brainstorm-architect` 的方案输出必须回到 `lead-agent` 做取舍与落地决策

## 9. Escalation Rules

- 跨多个服务或跨多个角色的任务，由 `lead-agent` 拆解
- 实现 agent 不得自我验收
- 行为改变但文档未更新，视为未完成
- 同类错误反复出现时，必须补充 harness，而不是继续裸重试
- 端云契约变更必须同步更新：`architecture.md`、`api_specs.md`、`deployment.md`

## 10. Documentation Rules

- `CLAUDE.md` 只保留地图和红线，不膨胀成巨型手册
- 设计边界放 `docs/design-docs/`
- 计划与技术债放 `docs/exec-plans/`
- 可执行手册放 `docs/references/`
- agent 角色与触发规则放 `.claude/agents/`

## 11. Red-Line Reminders

- 禁止把原始 pcap/payload/完整十六进制包上传到 `central-agent`
- 每个 Edge 必须能独立查询与独立分析
- 全网综合研判必须手动触发，不能由上报自动拉起
- `console` 是统一控制台入口，不允许旁路调用破坏治理边界
- `edge-agent` 失败不传播为全网不可用
- `edge-agent -> central-agent` 上报失败不阻断边缘本地完成
