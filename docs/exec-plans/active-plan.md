---
name: active-plan
description: 探微 MS-01 USTC-first 训练前置实施入口
type: pointer
status: active
updated_at: 2026-08-12
---

# 当前执行计划

## 当前阶段

[MS-00](roadmaps/00-contract-evidence-baseline.md)与[MS-F0](roadmaps/f0-cross-roadmap-foundations.md)已通过各自 Validation。[MS-01](roadmaps/01-edge-model-baseline.md)仍是唯一 active Milestone；两份复审均已 `resolved`。初版 [Development Spec](development/01-edge-model-baseline.md)已 `superseded`，新版 [Development Spec v2](development/01-edge-model-baseline-v2.md)已 `approved`，授权 USTC-first WP0～WP8。[Validation](validation/01-edge-model-baseline.md)仍为 `partial`。

Current Truth 仍位于 `docs/product`、`docs/architecture`、`docs/contracts` 和 `docs/operations`。MS-01 训练实现与实验结果在 Validation 通过前不晋升为生产真源，不启用默认 adapter。

## 当前工作

1. ~~旧 WP0 数据映射、分组去重与 snapshot identity~~ — G0 mechanics 已通过；新研究证明它仍是 packet 单元且 group key 非双向 canonical。
2. ~~旧 WP1 五字段 serializer、MiniCPM template 与 assistant-only mask~~ — 只证明机械一致性；五字段方案不再视为可直接进入训练的已决设计。
3. ~~旧 WP2 本地 bounded trainer smoke 与独立 adapter 重载~~ — G0 已通过，仅 1 optimizer step，不产生质量证据。
4. ~~Alignment Review R1~~ — **accepted**；先实施 flow-level Representation v2 与 group resplit。
5. ~~R2～R5 / D-79～D-82 与 V2 Spec 重写~~ — **accepted/approved**。
6. ~~WP0～WP4 / E0～E4~~ — **passed**；共享包、Edge shadow materialization、USTC snapshot、token/leakage/parity、1-step save/reload 已完成。
7. 当前：收紧 A10 launcher/evaluator、冻结 snapshot/profile/hash，并执行仓库定向验证。
8. G1 ModelScope A10 pilot — **待迁移**；云端 quota/environment preflight 通过后可启动 100-step pilot。
9. candidate、ModelPackage、本机部署与回滚 — 尚未开始。

## 当前门

- 上游 packet train/test 存在显著 flow-group overlap，必须合并后按双向 canonical flow 重切分；
- runtime 必须保留 packet direction、顺序和 delta time，训练必须从 packet 行聚成与 runtime 同形的 bounded flow；
- CSIC HTTP 语义模态不得混入 generic encrypted-flow adapter；
- G1 前修正 trainer eval、warmup、base-before 对照与自动 resume 验证；
- DAPT-2020 继续隔离；`Scan`、`DDoS`、`Suspicious` 没有训练支持；
- adapter 默认禁用，任何本地 smoke adapter 都不得进入生产。
- 历史 `processed_data` 存在 DoH 误映射和无黄金依据的 confidence/rationale，不得作为 V2 输入；上游 test 也不得冒充独立 holdout。
- 现有数据没有联合多 Signal 与可信 verdict 黄金监督；O1 的 `verdict + signal set` 推荐已经重新打开，不能直接进入训练 target。

## 下一步

把仓库、MiniCPM5 基座和冻结 USTC snapshot 迁移到 ModelScope；先运行带 quota 的 A10 preflight，再执行 100-step pilot。pilot 未回填吞吐、显存、resume、base/adapter evaluator 前不运行 candidate。
