---
name: tech-debt
description: 仍会改变工程决策的未解决缺口
type: debt
status: active
updated_at: 2026-08-14
---

# 技术债务

| ID | 缺口 / 风险 | 关闭证据 |
|---|---|---|
| TD-016 | Windows-first 仍有 bash-only 辅助脚本 | 提供 PowerShell 等价入口且兼容测试通过 |
| TD-017 | Central assignment/correlation 缺系统化效果样本 | 多 edge、多时间窗样本覆盖 attach/merge/new 误差 |
| TD-018 | 历史展示材料含旧 KPI | 工程入口不再引用，核心真源无旧 KPI |
| TD-021 | SEQ_CLS 真实 GPU 加载与 production p99 未测 | immutable package 实载、bounded soak、资源与失败报告 |
| TD-022 | 后续包把 SVM confidence 顶成 1.0 | 缓存/复用初次 confidence，并覆盖 promotion 回归 |
| TD-023 | Console fallback 可伪造威胁数据 | 仅 DEMO_MODE 使用 mock，降级响应显式标记 |
| TD-024 | Central `_chat_history` 跨用户共享 | 按 conversation_id 隔离并有泄漏负向测试 |
| TD-025 | 同步 httpx/scapy 阻塞 async endpoint | async client / thread offload 与超时场景通过 |
| TD-026 | cross-edge 合案不感知评审/终态 | 合并状态保护与历史数据迁移测试通过 |
| TD-028 | `svm_filter_rate` 与 `normal_flows_dropped` 口径不同 | 单一口径及前后端契约测试通过 |
| TD-029 | pcap 读取异常被伪装为空流 | 空输入与读取失败分离，失败/partial 状态可见 |
| TD-030 | Central 时间戳格式混合 | 兼容迁移后统一格式与排序测试通过 |
| TD-031 | 生产仍是硬级联 | 同输入 Scenario、故障/过载降级、预算、canary 与 rollback 证据 |
| TD-032 | 完整 Domain Kernel 未建立 | Case/Incident 状态机、Session 恢复、A0–A5 与负向权限测试 |
| TD-033 | Graph / memory tier / runner JIT 未建立 | 可重建投影、查询契约、事实/假设隔离与 runner 对照 |
| TD-034 | Agent Kernel 未证明净收益 | 恢复/安全/成本 eval 后作出单一替换或拒绝决定 |
| TD-035 | 真实 delegation 未证明净收益 | 至少一个场景证明收益，Artifact/权限/预算/回退可审计 |

一次只选择一个 debt 建立授权和验证门；未被选择的条目不展开成计划文档。
