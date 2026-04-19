探微系统的数据持久化架构遵循"边缘轻量化、中心结构化"的设计原则，通过分层存储策略实现边缘节点快速响应与中心节点长期归档的平衡。本页详细阐述三层架构中各组件的数据存储机制、生命周期管理和备份策略。

## 存储架构总览

系统采用差异化的持久化策略：边缘侧使用内存缓存和短期文件存储，中心侧采用 SQLite 关系型数据库实现长期结构化归档，模型服务则通过只读卷挂载保证模型文件的不可变性和版本一致性。

```mermaid
flowchart TB
    subgraph Edge["边缘层存储"]
        direction TB
        EC[Evidence Cache<br/>内存缓存 TTL=900s]
        UP[Uploads 目录<br/>临时 pcap 文件]
    end
    
    subgraph Central["中心层存储"]
        direction TB
        DB[(SQLite 数据库<br/>central-agent.db)]
        RPT[reports 表<br/>边缘上报归档]
        CS[cases 表<br/>案件编排]
        CE[case_events 表<br/>事件链]
        CT[case_timeline 表<br/>时间线]
        CR[corrections 表<br/>纠错记录]
    end
    
    subgraph Model["模型层存储"]
        SVM[SVM 模型<br/>只读挂载]
        LLM[LLM 模型<br/>只读挂载]
    end
    
    EC -->|结构化上报| DB
    UP -->|处理完成后可清理| TRASH[清理策略]
    DB --> RPT
    DB --> CS
    DB --> CE
    DB --> CT
    DB --> CR
```

Sources: [docker-compose.yml](docker-compose.yml#L325-L327), [storage.py](central-agent/app/storage.py#L1-L100), [evidence_cache.py](edge-agent/app/evidence_cache.py#L16-L53)

## 边缘智能体存储机制

### 证据缓存层

EvidenceCache 实现了事件级证据的短期内存缓存，采用 TTL（Time-To-Live）机制自动驱逐过期数据。缓存支持四个粒度级别的证据回拉：`summary_plus`（摘要级）、`evidence_plus`（证据级）、`correlated_flows`（关联流级）、`raw_window`（原始窗口级），中心侧可根据研判需求按级别拉取证据详情。

缓存核心参数通过环境变量 `EVIDENCE_CACHE_TTL_SECONDS` 配置，默认值为 900 秒（15 分钟）。该设计确保边缘节点无需持久化大量历史证据，同时为中心侧提供足够的时间窗口完成跨 Edge 关联分析。缓存驱逐策略为惰性清理：在每次 `put` 或 `get` 操作时检查并删除过期条目。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L17-L80), [main.py](edge-agent/app/main.py#L92-L100)

### 上传文件工作目录

边缘智能体的 `uploads/` 目录作为 pcap 文件上传的短期工作目录，通过 Docker 卷挂载映射到宿主机 `./edge-agent/uploads`。该目录生命周期与检测任务绑定：文件上传后经五阶段检测流水线处理，任务完成后即可进入清理队列。当前实现中，清理策略由运维层面控制，建议根据磁盘容量配置定期清理脚本。

多 Edge 协同模式下，每个边缘实例拥有独立的 uploads 目录：`edge-agent/uploads`（edge1）、`edge-agent/uploads-edge2`（edge2）、`edge-agent/uploads-edge3`（edge3），通过环境变量 `EDGE_ID` 区分实例身份。

Sources: [docker-compose.yml](docker-compose.yml#L96-L100), [main.py](edge-agent/app/main.py#L88-L90)

## 中心智能体持久化架构

### SQLite 数据库设计

中心智能体采用 SQLite 作为主数据库，通过 `CENTRAL_AGENT_DB_PATH` 环境变量指定路径（默认 `/app/data/central-agent.db`）。数据库通过 Docker 命名卷 `central-agent-data` 实现跨容器生命周期的持久化。

数据库初始化时创建五张核心表：

| 表名 | 职责 | 关键字段 |
|------|------|----------|
| `reports` | 边缘上报原始归档 | `report_id`, `edge_id`, `report_json` |
| `cases` | 案件编排状态机 | `case_id`, `status`, `priority`, `edge_ids_json` |
| `case_events` | 案件关联事件链 | `event_id`, `case_id`, `edge_id`, `event_json` |
| `case_timeline` | 案件时间线记录 | `timeline_id`, `entry_type`, `payload_json` |
| `corrections` | 纠错记录与模型反馈 | `record_id`, `edge_label`, `central_label`, `correction_reason` |

所有表均建立了面向查询优化的索引：`reports(edge_id, reported_at DESC)` 支持边缘维度的时序查询，`case_events(case_id, reported_at DESC)` 加速案件事件回溯，`corrections(created_at DESC)` 优化纠错记录浏览。

Sources: [storage.py](central-agent/app/storage.py#L19-L57), [Dockerfile](central-agent/Dockerfile#L31-L34)

### 事件插入与案件自动创建

事件插入接口 `insert_event` 实现了智能案件关联逻辑：若请求携带 `case_id` 且案件存在，事件将挂载到该案件并更新 `updated_at` 时间戳；若案件不存在或未指定 `case_id`，系统自动创建新案件并设置 `primary_event_id` 为当前事件 ID。案件自动创建时会初始化 `status` 为 `new`、`priority` 为 `medium`。

时间戳处理采用 UTC 统一标准化策略：所有输入时间戳经 `datetime.fromisoformat` 解析后强制转换为 UTC 时区，确保跨时区事件的时间序一致。存储格式为 ISO 8601 微秒精度（如 `2026-04-12T08:00:00.000000+00:00`）。

Sources: [storage.py](central-agent/app/storage.py#L125-L223), [test_case_store.py](central-agent/tests/test_case_store.py#L102-L118)

### 跨边缘关联信号存储

`build_correlation_summary` 方法实现了跨 Edge 信号聚合逻辑，从案件事件中提取三类关联信号：共享身份标识（`host_id`, `asset_id`, `user_id`）、共享威胁指标（IOCs）、时间窗口跨度。聚合结果包含 `edge_count`（涉及边缘节点数）、`cross_edge_signal_count`（跨边缘信号数）等统计字段，为全网研判提供数据支撑。

关联信号通过内存字典 `signal_map` 累积，最终过滤出 `edge_ids >= 2` 的信号作为跨边缘关联证据。时间窗口计算基于事件 `reported_at` 字段的排序最小值与最大值差值。

Sources: [storage.py](central-agent/app/storage.py#L242-L320)

## 卷挂载与数据生命周期

### Docker 卷配置策略

系统定义两类 Docker 卷：

| 卷名 | 挂载点 | 内容 | 生命周期建议 |
|------|--------|------|--------------|
| `central-agent-data` | `/app/data` | SQLite 数据库文件 | 跨部署持久化，纳入备份计划 |
| `uploads` | `/app/uploads`（各 edge） | pcap 临时文件 | 短期保留，定期清理 |

模型文件采用宿主机目录只读挂载（`./model:/models:ro`、`./svm-filter-service/models:/app/models:ro`），确保模型版本不被运行时意外修改。中心智能体的数据库目录 `central-agent-data` 卷未指定驱动，默认使用 Docker 本地驱动，数据存储在 `/var/lib/docker/volumes/` 下。

Sources: [docker-compose.yml](docker-compose.yml#L325-L327), [deployment.md](docs/references/deployment.md#L200-L220)

### 分层保留策略

根据数据价值与访问频率，系统建议三阶段保留策略：

| 阶段 | 数据类型 | 保留周期 | 存储位置 |
|------|----------|----------|----------|
| 短期 | Edge 证据缓存、调试日志 | 15 分钟（TTL） | 边缘内存 |
| 中期 | cases、corrections、reports | 30-90 天 | 中心 SQLite |
| 长期 | 归档快照、合规审计 | 1 年以上 | 备份介质 |

短期数据由 TTL 自动清理；中期数据建议定期执行 SQLite 导出（`sqlite3 central-agent.db .dump > backup.sql`）；长期备份应包含完整数据库快照与元数据索引，支持合规审计与模型回溯训练。

Sources: [deployment.md](docs/references/deployment.md#L200-L220)

## 线程安全与并发控制

ReportStore 通过 `threading.Lock` 实现写操作的互斥保护，确保 SQLite 在多线程环境下的数据一致性。所有写操作（`insert_report`, `insert_event`, `create_case`, `resolve_case` 等）均在 `with self._lock` 上下文中执行，读操作无需加锁以提升并发吞吐。

SQLite 连接采用上下文管理器模式：`_connect` 方法返回 `sqlite3.Connection` 对象，配置 `row_factory=sqlite3.Row` 实现字典式字段访问。连接在 `with` 块结束时自动关闭，避免连接泄漏。数据库路径在初始化时创建父目录（`self.db_path.parent.mkdir(parents=True, exist_ok=True)`），支持首次部署自动建库。

Sources: [storage.py](central-agent/app/storage.py#L14-L17), [storage.py](central-agent/app/storage.py#L700-L710)

## 数据安全与上云红线

系统严格限制敏感字段上云，以下数据类型禁止进入中心与外部 LLM 的通信契约：

- 原始 pcap 二进制文件
- 原始网络 payload 内容
- 十六进制包转储（如 `packet hex`）
- 调试栈信息、环境变量、本地路径

允许上云的结构化字段包括：事件包身份标识（`event_id`, `edge_id`, `flow_id`）、边缘评估结论（`edge_label`, `edge_confidence`）、检索句柄元数据（`evidence_id`, `available_levels`）、案件状态与时间线。此设计确保网络流量原始数据留在边缘侧，仅结构化情报上报中心。

Sources: [deployment.md](docs/references/deployment.md#L220-L235), [models.py](central-agent/app/models.py#L1-L50)

## 生产部署建议

### 数据卷备份方案

对于生产环境，建议为 `central-agent-data` 卷配置外部备份机制：

1. **定期快照**：每小时执行 `docker run --rm -v central-agent-data:/data -v $(pwd):/backup alpine tar czf /backup/central-data-$(date +%Y%m%d-%H%M).tar.gz /data`
2. **异地容灾**：将快照同步至对象存储（S3/MinIO）或异地备份服务器
3. **恢复测试**：定期验证快照可恢复性，确保备份有效性

SQLite 数据库支持在线备份（`sqlite3 central-agent.db ".backup 'backup.db'"`），可在服务运行期间执行不影响读写操作。

Sources: [deployment.md](docs/references/deployment.md#L200-L220)

### 边缘节点清理脚本

建议为 `uploads/` 目录配置定时清理任务：

```bash
# 每日清理 7 天前的 pcap 文件
0 2 * * * find /path/to/uploads -name "*.pcap*" -mtime +7 -delete
```

清理任务应在边缘检测任务低峰期执行，避免影响实时检测性能。

Sources: [deployment.md](docs/references/deployment.md#L200-L220)

## 监控指标

建议监控以下数据持久化指标：

| 指标 | 阈值 | 说明 |
|------|------|------|
| SQLite 文件大小 | < 5 GB | 超过后考虑分库或归档 |
| uploads 目录占用 | < 10 GB | 超过后触发清理脚本 |
| Evidence Cache 命中率 | > 80% | 低于阈值时考虑延长 TTL |
| 数据库写锁等待时间 | < 100 ms | 超过后检查并发瓶颈 |

Sources: [storage.py](central-agent/app/storage.py#L1-L913), [evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81)

## 扩展阅读

- **边缘检测数据流**：[五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu) 了解 pcap 文件在边缘侧的处理流程
- **中心数据模型**：[事件包结构定义](25-event-package-jie-gou-ding-yi) 了解上报到中心的数据格式规范
- **跨边缘关联**：[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi) 了解如何利用持久化数据实现全网研判
- **失败隔离策略**：[失败隔离与降级策略](32-shi-bai-ge-chi-yu-jiang-ji-ce-lue) 了解数据写入失败时的容错机制