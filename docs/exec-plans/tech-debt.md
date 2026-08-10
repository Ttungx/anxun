---
name: tech-debt
description: 探微技术债务与漂移记录
type: debt
status: active
updated_at: 2026-08-09
---

# 技术债务追踪

## 待处理债务

| ID | 标题 | 风险 | 处理方向 |
|----|------|------|----------|
| TD-016 | Windows-first 入口仍有 bash-only 辅助脚本 | 开发体验割裂，后续 agent 可能误用 WSL 假设 | 逐步补齐 PowerShell 等价脚本；保留 bash 兼容入口 |
| TD-017 | Central memory/correlation 缺少系统化效果样本集 | attach/merge/new assignment 的误合并或漏合并难量化 | 建立多流、多 edge、多时间窗口样本集并纳入 central-agent 测试 |
| TD-018 | 文档中历史比赛材料可能包含旧 KPI | 后续写作或 agent 接手时误把展示指标当工程红线 | 比赛材料保留为历史/对外材料，工程约束只从核心文档读取 |
| TD-021 | MiniCPM5-1B 本地 vLLM 兼容链未验证 | 模型卡要求 `vllm>=0.21`，当前服务固定 `vllm==0.19.0`；no-think、显式 max-model-len、readiness 和单 adapter 重启切换尚无证据 | MS-01 升级并锁定 serve 环境，补兼容矩阵、warmup/readiness、context/显存/soak 与 rollback 测试 |

## 已解决债务

| ID | 标题 | 解决方式 |
|----|------|----------|
| TD-015 | SVM 训练/推理特征不一致导致异常召回率低 | 统一特征提取器 + RBF 重训，异常检测率从 63% 提升至 93%（见 latest report `services/svm-filter-service/models/saved/metadata.json`） |
| TD-019 | 核心文档保留 WSL 和固定带宽压降旧约束 | 2026-07-01 重写 AGENTS、architecture、deployment、api specs、active plan；Windows-first 与当前 2.0.0 架构成为新真源 |
| TD-020 | Compose adapter 默认值与容器契约测试冲突 | 2026-08-09 决定 adapter 默认禁用、经验证 ModelPackage 显式启用；同步 Compose 与部署文档，全量入口通过 |

## 审查周期

每两周扫描：

- TODO/FIXME 注释
- API 文档与 Pydantic/TypeScript 类型漂移
- forbidden-field 校验和文档 allowlist 漂移
- Windows-first 验证入口是否仍覆盖全量回归
- central memory/correlation 误判样本是否进入测试
- 重依赖是否进入 edge/console/svm 运行时
- 历史文档是否被误引用为当前工程约束

## AI Slop 警示

避免用抽象替代事实：

```python
# 避免：看似灵活但没有约束
class UniversalAgentMemory:
    ...

# 推荐：围绕当前数据流设计
def assign_case_from_signals(event, candidate_cases):
    ...
```

避免用长 prompt 替代记忆：

```text
错误方向：每次把所有历史事件塞进 prompt。
正确方向：结构化 facts 入库，检索出与当前 case 有关的 bundle，再交给 runner。
```
