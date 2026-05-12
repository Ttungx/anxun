---
name: tech-debt
description: 技术债务与代码熵管理（console + edge-agent + central-agent）
type: project
---

# 探微 (Tanwei) - 技术债务追踪

---

## 待处理债务

目前无活跃债务。

---

## AI Slop 警示记录

### 过度工程化

```python
# 禁止：过度抽象
class FeatureExtractorFactory: ...

# 推荐：直接实现
def extract_features(packets: List[Packet]) -> Dict: ...
```

### 巨型依赖

```python
# 禁止
import pandas as pd

# 推荐
features_dict = {"packet_count": 10, ...}
```

---

## 审查周期

每两周扫描：

- TODO/FIXME 注释
- 端云契约漂移
- 旧命名残留（`edge-test-console`、`agent-loop`）
- 依赖大小与性能基准
- 退役 agent 定义文件清理
- 文档膨胀与冗余