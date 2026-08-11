---
name: msf0-cross-roadmap-foundations-development
description: 四个跨 Roadmap 前置基础开发包的统一实施授权、顺序、边界和验收
type: development-spec
status: approved
updated_at: 2026-08-10
---

# MS-F0 Development Spec：跨 Roadmap 前置基础工程

## 状态与授权

本 Spec 由已 resolved 的 [Research Artifact](../research/f0-cross-roadmap-foundations.md)约束。用户于 2026-08-10 要求整理四个开发包，并明确将在新会话启动开发，因此本 Spec 为 `approved`。

授权对象是 [MS-F0](../roadmaps/f0-cross-roadmap-foundations.md)，不是完整 MS-02～MS-07。实施 agent 可以修改四个子包列明的代码、测试和必要契约/运维文档；不得训练模型、启用 adapter、进行生产 cutover 或自行扩张目标。

## 实施总则

1. CodeGraph-first；每包实施前再次确认当前符号和已有改动。
2. 先写失败测试或 characterization test，再做最小实现。
3. 新路径采用 additive、compatibility-first、dry-run、read-only、shadow 或 feature-off。
4. 不共同编辑同一文件；跨包共享文件由 Lead 串行整合。
5. 任何 API/状态/持久化变化同步 schema/types/tests/Current Truth 候选，但只在 Validation 后晋升为当前行为。
6. 不回滚现有 dirty worktree；不覆盖用户训练资产、checkpoint、manifest 或报告。
7. 一个包完成后立即运行 targeted tests、更新本 Spec Progress，再进入下一包。

## 子包索引

| ID | 文档 | 主要服务 | 默认模式 | 依赖 |
|---|---|---|---|---|
| FND-01 | [Runtime Reliability](f0-runtime-reliability.md) | edge-agent、svm-filter-service | current-compatible | 无 |
| FND-02 | [Central Domain Foundation](f1-central-domain-foundation.md) | central-agent | adapter + dry-run | FND-01 不构成硬依赖 |
| FND-03 | [Context and Evaluation](f2-context-evaluation-foundation.md) | central-agent、system scenarios | read-only shadow | FND-02 最小 refs/audit |
| FND-04 | [Artifact and Lineage](f3-artifact-lineage-primitives.md) | root scripts/tests | offline only | 无，可并行 |

## 全局兼容边界

- EventPackageIn v1、`event_id`、409 幂等、Edge Incident/Console shape 不破坏；
- raw pcap/payload/raw bytes/packet hex 不进入 Central/External LLM/artifact manifest；
- Edge 在 Central 不可用时保持本地闭环；
- current provider failure 语义本阶段不改写；
- current Case API/status 对外结果保持；新 DomainCommand 先作内部 adapter；
- current runner 保持生产默认；Context compiler 仅 shadow；
- artifact verifier 不自动接受、部署、训练或晋升任何对象；
- Edge/Console/SVM app 不引入 torch/transformers/tensorflow/pandas。

## 共享测试与证据

每包至少记录：

```text
revision / dirty-worktree snapshot
changed paths
targeted commands and exits
current-compatible behavior
feature gate/default
failures and omitted tests
rollback check
```

集成验证至少包括：

```powershell
python -m pytest tests/test_harness_contracts.py -q
python -m pytest services/edge-agent/tests -q
python -m pytest services/svm-filter-service/tests -q
python -m pytest services/central-agent/tests -q
python -m pytest tests/system_scenarios -q
git diff --check
.\scripts\test.ps1
```

全量入口失败时必须区分本次回归与既有工作树问题；不得删除测试或放宽门制造绿色。

## 并行与写冲突

- FND-01 可与 FND-04 并行，写集不重叠。
- FND-02 必须先统一 `main.py`、batch adjudicator 和写工具的 command seam，再添加 Session/Policy。
- FND-03 读取 FND-02 的引用/audit contract，但不得修改 FND-02 command 状态机。
- `docs/contracts/`、`docs/architecture/`、`scripts/test.ps1` 和本 Spec 由 Lead 单写整合。
- 若 subagent 需要修改超过其子包列明文件，先回报理由，不直接扩张。

## 明确停止条件

出现任一情况停止对应包：

- 需要 accepted ModelPackage、GPU、真实 LLM 或训练数据才能继续；
- 需要改变 Event wire 粒度、Case 对外状态、动作权限或 raw 边界；
- 新数据库写路径不能通过关闭开关/忽略 additive schema 回滚；
- shadow 结果影响生产 Case/Event；
- generic artifact 需要解释 Learning Candidate 或 ModelPackage 专属 promotion 语义；
- targeted test 暴露范围外 Current Truth 冲突。

## Progress

| 包 | 状态 | 证据 |
|---|---|---|
| FND-01 | completed | edge-agent scheduler/progress/pipeline/flow_sketch tests green；only-pending 不再静默遗漏 |
| FND-02 | completed | central domain package + HTTP/batch/tool command seam；session/policy/audit/egress；targeted central tests green；SS0-B egress re-export 补齐 |
| FND-03 | completed | context_compiler/context_schema/case_eval + 5 fixtures；shadow deterministic/read-only/feature-off；payload 结构化容器与 egress 策略对齐 |
| FND-04 | completed | artifact_manifest canonical hash/path/parent/evidence verifier；atomic write；tamper/traversal/overwrite 拒绝 |
| integrated Validation | completed | [Validation](../validation/f0-cross-roadmap-foundations.md)；四包 targeted + `scripts\test.ps1` 全量入口通过 |

## 完成条件

- 四个子包完成门全部通过；
- feature defaults、migration 和 rollback 经测试；
- targeted 与 full validation 结果写入 Validation；
- 实际新增行为同步 Current Truth，目标性内容仍留在原 Roadmap；
- 未完成项登记到对应 MS-02～MS-07 或 tech debt；
- MS-F0 转 `validated` 后，Lead 根据用户的 MS-01 环境证据决定恢复 MS-01 或前移 MS-02。

## Decision Log

- `2026-08-10`：用户接受“最值得现在做的四个开发包”，要求形成开发文档并交给新会话实施。
- `2026-08-10`：采用独立 MS-F0，避免把跨 Roadmap 工作塞入 MS-01 或同时激活多个原 Milestone。
- `2026-08-10`：MS-01 仅因外部训练环境事实未齐转 `blocked`；模型方向和已有 Research/Spec 不被替代。
- `2026-08-10`：四包只交付低返工基础；完整产品能力仍回到 MS-02～MS-07 验收。

