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

## 关键环境变量

| 变量 | 说明 |
|------|------|
| `EVIDENCE_CACHE_TTL_SECONDS` | edge 证据缓存 TTL |
| `EDGE_CONTEXT_URL_MAP` | central-to-edge context retrieval 路由 |
| `CENTRAL_AGENT_DB_PATH` | central SQLite 路径 |
| `EXTERNAL_LLM_BASE_URL` / `EXTERNAL_LLM_API_KEY` / `EXTERNAL_LLM_MODEL` | central LLM 接入 |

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
