---
name: tech-debt
description: 探微技术债务与漂移记录
type: debt
status: active
updated_at: 2026-08-13
---

# 技术债务追踪

## 待处理债务

| ID | 标题 | 风险 | 处理方向 |
|----|------|------|----------|
| TD-016 | Windows-first 入口仍有 bash-only 辅助脚本 | 开发体验割裂，后续 agent 可能误用 WSL 假设 | 逐步补齐 PowerShell 等价脚本；保留 bash 兼容入口 |
| TD-017 | Central memory/correlation 缺少系统化效果样本集 | attach/merge/new assignment 的误合并或漏合并难量化 | 建立多流、多 edge、多时间窗口样本集并纳入 central-agent 测试 |
| TD-018 | 文档中历史比赛材料可能包含旧 KPI | 后续写作或 agent 接手时误把展示指标当工程红线 | 比赛材料保留为历史/对外材料，工程约束只从核心文档读取 |
| TD-031 | MS-03 未做同输入 Scenario、canary、cutover | 生产仍硬级联；shadow 不能当覆盖收益 | 预注册预算后做对照 replay；未晋升不得改默认 RoutePolicy |
| TD-021 | MiniCPM5 `SEQ_CLS` 真实 GPU 加载与生产 p99 未测 | MS-02 已提供独立 provider、契约、mapper 与 stub replay；权重加载默认关闭 | MS-03 用真实包做 Scenario/Shadow；不把 stub 时延写成 SLO |
| TD-022 | edge-agent 流式路径后续包把 SVM 置信度顶成 1.0 | 低置信度窗口绕过 promotion 门槛直接入队；guardrail 和 classification 回退值虚高 | 在 flow_cache 缓存初次评估的 svm_confidence，后续 ingest 复用；或改 window_manager.ingest 的 max 语义 |
| TD-023 | console mock fallback 在 central 不可用时伪造威胁数据 | 操作员看到假 edge 状态和 C2 威胁分析（0.92 置信度） | mock 数据只在 DEMO_MODE 时启用；降级时返回 `{degraded: true}` 标记 |
| TD-024 | central-agent 全局 `_chat_history` 跨用户共享 | 多用户部署下对话历史互相泄漏 | 接入 ConversationStore（按 conversation_id 隔离）；当前文件已存在但未接线 |
| TD-025 | 同步 httpx/scapy 在 async 端点中阻塞事件循环 | central 不可达时 console 冻结 30-120s；edge 大 pcap 期间 /health 冻结 | console 改用 httpx.AsyncClient；edge scapy 读取用 asyncio.to_thread |
| TD-026 | cross-edge 合案不感知评审/裁决状态 | 未裁决案件被"看起来已评审"；已终态案件状态被覆盖为 merged | 合并前检查 has_been_reviewed/status；迁移时剥离 case_reviewed 条目 |
| TD-032 | MS-04 完整 Case/Incident 状态机、Session 恢复与 A0–A5 未晋升 | Policy enforce 门已落地，但 Domain 仍不是完整领域真源 | 后续独立切片；未完成前不得宣称 Kernel 已替换 runner |
| TD-033 | MS-05 Graph、memory tier 与 runner JIT 对照未晋升 | JIT 隔离与 shadow pull 已落地，生产仍预装 CaseViewBundle | 先验证查询语义再选存储；JIT 进 runner 需对照证据 |
| TD-034 | MS-06 pi-agent-core 与 runner 替换未晋升 | shadow-eval 脚手架已落地，无净收益对照 | 未证明净收益前不得替换 current runner；不引入 pi-agent-core |
| TD-035 | MS-07 真实 sub-agent 委派未晋升 | Delegation Gate 默认拒绝已落地，无场景净收益证据 | 未证明净收益前保持单 Investigator；不设全局多 Agent 开关 |
| TD-028 | svm_filter_rate 和 normal_flows_dropped 两端口径不一致 | 同一检测结果在 edge/console 显示不同过滤率 | 统一口径或透传 edge 原始字段，重算仅作缺失兜底 |
| TD-029 | extract_flows 异常静默转空列表 | 坏 pcap 被伪装成"无有效流" completed 结果并正常上报 central | 区分空文件和读取失败，异常时 fail 任务或返回 partial + error 标志 |
| TD-030 | central-agent utc_now_iso 与其他服务格式不一致（带微秒 + `+00:00` vs 无微秒 + `Z`） | timeline 排序依赖微秒精度，不能简单去掉微秒统一；内存对象时间戳与 DB 格式不统一 | 统一 _normalize_timestamp 输出格式为无微秒 + `Z`，但需迁移已有数据或兼容混合格式排序 |

## 已解决债务

| ID | 标题 | 解决方式 |
|----|------|----------|
| TD-015 | SVM 训练/推理特征不一致导致异常召回率低 | 统一特征提取器 + RBF 重训，异常检测率从 63% 提升至 93%（见 latest report `services/svm-filter-service/models/saved/metadata.json`） |
| TD-019 | 核心文档保留 WSL 和固定带宽压降旧约束 | 2026-07-01 重写 AGENTS、architecture、deployment、api specs、active plan；Windows-first 与当前 2.0.0 架构成为新真源 |
| TD-020 | Compose adapter 默认值与容器契约测试冲突 | 2026-08-09 决定 adapter 默认禁用、经验证 ModelPackage 显式启用；同步 Compose 与部署文档，全量入口通过 |
| TD-027 | domain command resolve 路径忽略 DomainResult.ok | MS-04 WP0：enforce deny 返回 `ok=false`；HTTP/agent 检查后不写 store |

## 审查周期

每两周扫描：

- TODO/FIXME 注释
- API 文档与 Pydantic/TypeScript 类型漂移
- forbidden-field 校验和文档 allowlist 漂移
- Windows-first 验证入口是否仍覆盖全量回归
- central memory/correlation 误判样本是否进入测试
- 重依赖是否进入 edge/console/svm 运行时
- 历史文档是否被误引用为当前工程约束

## AI Slop 警示

避免用抽象替代事实：

```python
# 避免：看似灵活但没有约束
class UniversalAgentMemory:
    ...

# 推荐：围绕当前数据流设计
def assign_case_from_signals(event, candidate_cases):
    ...
```

避免用长 prompt 替代记忆：

```text
错误方向：每次把所有历史事件塞进 prompt。
正确方向：结构化 facts 入库，检索出与当前 case 有关的 bundle，再交给 runner。
```
