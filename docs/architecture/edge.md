# Edge 架构

## 职责

`edge-agent` 面向本地热路径：尽快完成检测，保留可补证证据，并在 central 不可用时保持本地闭环。

Loop：

```text
sense -> filter -> analyze -> fuse -> report -> act
```

| 阶段 | 说明 |
|------|------|
| `sense` | 接收 pcap/pcapng 或 demo 样本，重组流和元信息 |
| `filter` | 调用 `svm-filter-service` 做低成本初筛 |
| `analyze` | 对可疑窗口调用 `central-edge-model-service` 分类 |
| `fuse` | 聚合多流结论，形成行为级 incident 和 `local_context` |
| `report` | 返回本地结果，按配置上报 event package |
| `act` | 响应 central 的补证和观察动作 |

## 运行原则

- 本地检测不依赖 central 成功。
- 上报失败写入 `meta.central_reporting`，不阻断结果返回。
- 证据缓存是短期补证机制，不是长期归档。
- edge 运行时保持轻量，不引入 torch/transformers/tensorflow/pandas。
