# 部署

## Docker 开发模式

```powershell
docker compose up -d
```

多 edge：

```powershell
docker compose --profile multi-edge up -d
```

## 端口

| 服务 | 端口 |
|------|------|
| `console` | `3000` 宿主 / `8000` 容器 |
| `edge-agent` | `8002` |
| `central-agent` | `8003` |
| `svm-filter-service` | `8001` |
| `central-edge-model-service` | `8090` |
| `central-edge-seqcls-service` | `8091`（`--profile seqcls`，默认不启动） |

## 关键环境变量

| 变量 | 说明 |
|------|------|
| `EVIDENCE_CACHE_TTL_SECONDS` | edge 证据缓存 TTL |
| `EDGE_CONTEXT_URL_MAP` | central-to-edge context retrieval 路由 |
| `CENTRAL_AGENT_DB_PATH` | central SQLite 路径 |
| `EXTERNAL_LLM_BASE_URL` / `EXTERNAL_LLM_API_KEY` / `EXTERNAL_LLM_MODEL` | central LLM 接入 |
| `ENABLE_ADAPTERS` | 模型服务是否加载 LoRA adapter；默认 `false` |
| `DEFAULT_ADAPTER` / `DEFAULT_ADAPTER_PATH` | 显式启用 adapter 时的名称与只读挂载路径 |
| `ENABLE_SEQCLS_SHADOW` / `SEQCLS_LOAD_WEIGHTS` | Edge 判别式旁路与 provider 权重加载；均默认 `false` |
| `CENTRAL_DOMAIN_POLICY_ENFORCE` | Central Policy deny 是否阻断写入；默认 `false` |
| `CENTRAL_CONTEXT_SHADOW_ENABLED` | JIT Context 只读 shadow 端点；默认 `false` |
| `CENTRAL_AGENTIC_SHADOW_ENABLED` | runner shadow-eval 与 JSONL sidecar；默认 `false` |
| `CENTRAL_DELEGATION_ENABLED` | Delegation Gate 总开关；默认 `false`，开启后仍默认拒绝 |

## Edge 模型部署默认值

- `central-edge-model-service` 默认只加载基础模型；Compose 使用 `ENABLE_ADAPTERS=false`。
- adapter 不因本地目录存在而自动启用。只有完成 ModelPackage 验证并显式提供名称、路径和启用开关后才加载。
- `DEFAULT_ADAPTER`、`DEFAULT_ADAPTER_PATH` 为空表示没有默认 adapter，不是配置错误。
- 回滚到基础模型时清空 adapter 名称/路径并恢复 `ENABLE_ADAPTERS=false`；不覆盖模型或 adapter 工件。

`minicpm5-1b-ustc-seqcls-v1` 是 offline challenger，不得填入 `DEFAULT_ADAPTER_PATH`。独立 `central-edge-seqcls-service` 的运行边界是：

- 默认 Compose 不启动；`docker compose --profile seqcls up` 才创建容器。
- `SEQCLS_LOAD_WEIGHTS=false`，`ENABLE_SEQCLS_SHADOW=false`。
- 回滚：停 profile 并保持 Edge 开关关闭。不删除 ModelPackage。
- 预测是 `uncalibrated_softmax` / `shadow_only`，不是生产效果声明。生产 Scenario、canary 与 cutover 尚未晋升，见 [TD-031](../exec-plans/tech-debt.md)。

## 持久化与 retention

- edge evidence cache 是短期补证缓存。
- central 保存 reports、cases、case_events、case_timeline、corrections。
- central 数据库应纳入 backup。
- retention 分层：edge 短期缓存、central 中期案件与纠错、长期数据库快照。

## 联调检查

1. 从 console 发起 demo 检测。
2. 检查 `meta.central_reporting`。
3. 查询 `GET /api/cases` 和 `GET /api/cases/{case_id}`。
4. 调 `POST /api/cases/{case_id}/review`。
5. 确认 forbidden-field 对 payload/raw bytes/packet hex 等 raw-like 字段拒绝。
