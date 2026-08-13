# 架构总览

## 一句话架构

edge 负责本地检测闭环，central 负责结构化记忆和跨事件研判，console 负责人机操作。

```text
operator -> console
console -> edge-agent -> svm-filter-service / central-edge-model-service
console -> central-agent
edge-agent -> central-agent       event package / report archive
central-agent -> edge-agent       context retrieval / action dispatch
central-agent -> external LLM API
```

## 服务职责

| 服务 | 职责 |
|------|------|
| `console` | 操作入口、任务发起、case/correlation/observability/chat 展示 |
| `edge-agent` | 流量接入、SVM 初筛、窗口化、LLM 分类、行为融合、证据缓存、动作执行 |
| `svm-filter-service` | 轻量 SVM 初筛 |
| `central-edge-model-service` | OpenAI-compatible 生成式 edge 分类模型代理 |
| `central-edge-seqcls-service` | 默认关闭的 MiniCPM5 `SEQ_CLS` 旁路；只产生不可裁决预测 |
| `central-agent` | event ingest、case assignment、memory/correlation、LLM tool runner、review/correction/action |

## 关键边界

- console 不直接调用底层模型服务。
- edge 上报 central 的默认数据是结构化 event package。
- central 不重跑 edge 检测。
- central-to-edge 只做结构化补证和动作。
- raw pcap/payload/raw bytes/packet hex 不进入 central 默认契约。

## 详细入口

- edge 本地闭环：`docs/architecture/edge.md`
- central 记忆与 agent loop：`docs/architecture/central.md`
- 数据边界：`docs/architecture/data-boundary.md`
- console 视觉真源与 token 体系：`design-system/tanwei-console/MASTER.md`
