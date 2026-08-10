---
name: msf0-central-domain-foundation-development
description: FND-02 Central 兼容命令层、Session、Policy dry-run、审计和出境策略实施规格
type: development-spec
status: approved
updated_at: 2026-08-10
---

# FND-02 Development Spec：Central Domain Foundation

## 授权与目标

建立 MS-03 将来可接管的确定性 seam，但不提前切换目标 Case/Incident 生命周期。所有外部 API 和 current status 先保持兼容。

## 当前事实

- `cases.status` 是自由 TEXT；HTTP review、human review、batch adjudicator 和工具路径分散调用 store 写方法。
- `resolve_case()` 没有集中 transition guard；timeline 由调用者另写，可能漂移。
- action 权限主要由 intent/tool allowlist 和 action allowlist组成，没有 A0–A5 Policy Engine。
- timeline 有 entry-type/role 枚举，但无统一 audit envelope、hash chain 或 tamper check。
- External LLM 有 allowlist/size guard；配置散落于 `llm_client.py`/`security.py`，非 JSON 内容存在检查缺口。
- 无 `DomainCommand`、`DomainResult`、`InvestigationSession`、`ResolutionPolicy` 生产对象。

## 范围

### D1 兼容 DomainCommand/DomainResult

- 新建轻量 `services/central-agent/app/domain/`；
- 首批命令只包装 current 行为：resolve、request-human-review、submit-human-review、dispatch-action；
- HTTP、batch 和 agent tools 通过同一 command service 写入；
- `DomainResult` 返回 status、case version/snapshot、timeline/audit refs 和错误，不要求调用者从 reasoning trace 反解写入结果；
- 对外 response/status 不变。

### D2 Investigation Session additive persistence

- SQLite additive table，至少保存 session id、case id、intent、status、budget、checkpoint、runtime/model refs、opened/updated/terminated reason；
- runner 开始、degraded/max-iteration/正常终止写 checkpoint；
- 恢复只重建执行状态，不自动重放已执行写工具；
- 不复用 chat conversation store 冒充领域 Session。

### D3 Resolution Policy dry-run

- pure evaluator 输入 current case snapshot、proposed result、evidence refs、actor/capability；
- 输出 allow/deny/missing requirements/reasons；
- 首版 production write path 保持 legacy-compatible；dry-run 只记录差异，不阻止现有路径；
- 不提前固定最终 Incident 分类和 A0–A5 完整矩阵。

### D4 Audit envelope

- 所有 command 统一生成 schema-versioned envelope：entry id、command id、actor/role/runtime、case/session refs、occurred/recorded time、payload/result refs；
- entry type 和 role 在写入层验证；
- payload 继续经过 structured-intel/raw guard；
- hash-chain/tamper evidence 可作为 additive 字段；历史行允许明确 `legacy-unlinked`，不伪造 backfill 完整性。

### D5 Deterministic egress policy

- 把 allowlist、roles、size limits、denied intel fields 封装为显式 policy object/version；
- 所有 External LLM 请求在网络发送前统一验证；
- 非 JSON 字符串和 tool schema 同样走安全检查；
- 保持当前 `EXTERNAL_LLM_EGRESS_REJECTED` 和不发网络请求语义。

## 非目标

- 目标 Case/Incident 全状态机、Resolution Policy 最终门和 A0–A5 完整授权；
- Event/Signal schema cutover；
- Graph/ContextFrame/pi runtime；
- authn/authz 产品化；
- 改变 Edge ingest 本地闭环或自动合案语义。

## 预计代码边界

- 新增 `services/central-agent/app/domain/`；
- `services/central-agent/app/storage.py` additive schema/repository；
- `services/central-agent/app/main.py` 兼容 adapter；
- `services/central-agent/app/batch_adjudicator.py`；
- `services/central-agent/app/agent/runner.py`、写工具和 `adjudication_helpers.py`；
- `services/central-agent/app/llm_client.py`、`security.py`；
- central tests 与必要 Current contract 候选。

## 迁移顺序

1. Characterization tests 固定 HTTP/batch/tool 当前输出与 timeline。
2. 新 command service 调用现有 store，双路径结果比较。
3. 串行把 HTTP、batch、tool 切到 command service；旧函数保留短期 adapter。
4. 添加 Session table/repository 和 runner checkpoint，不改变 Case。
5. 添加 Resolution Policy dry-run 与差异审计。
6. 集中 egress policy；保持错误码。
7. audit envelope additive 接线并验证 legacy rows。

## 数据库与失败策略

- migration 只使用当前 `CREATE TABLE IF NOT EXISTS`/`_ensure_column` 兼容模式；
- Session/audit 写失败不能破坏 Event ingest 或 Edge 本地闭环；写路径必须有明确 degraded/audit failure；
- command id 用于调用内幂等；不得改变 event/report 409 语义；
- 重启恢复不得重复执行 action/correction/resolve。

## 测试

- HTTP、batch、tool command parity；
- illegal/duplicate transition 在 dry-run 中可见；legacy path 行为不变；
- Session create/checkpoint/recover/terminate，重启不重复写；
- audit envelope enum/raw/tamper/legacy-unlinked；
- action allowlist 和 intent whitelist 负向测试；
- egress forbidden key、oversize、non-JSON、tool schema，网络调用次数为 0；
- Event/report idempotency 与 Central ingest 不回归。

建议命令：

```powershell
python -m pytest services/central-agent/tests/test_agent_runner.py -q
python -m pytest services/central-agent/tests/test_central_agent_api.py -q
python -m pytest services/central-agent/tests/test_batch_adjudicator.py -q
python -m pytest services/central-agent/tests/test_llm_client.py -q
python -m pytest services/central-agent/tests/test_tools.py -q
```

## 完成门

- 所有 Central 写入口通过同一兼容 command seam；
- Session 可恢复且不重复副作用；
- Policy dry-run 可解释但不改变生产状态；
- audit/egress 机械保护通过；
- API/status/action/Event 兼容；
- feature gate 关闭可回到 legacy adapter。

## 回滚

关闭 command/session/policy/audit feature gate，恢复 legacy write adapters；additive table/column 保留但停止读取。不得删除历史 Case/timeline/action/correction。

