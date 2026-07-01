# 文档维护

## 文件职责

- `AGENTS.md`：入口地图和不可违反的最小约束。
- `docs/product`：产品定位和非目标。
- `docs/architecture`：服务职责、数据流、边界。
- `docs/contracts`：API 和跨服务数据契约。
- `docs/operations`：开发、验证、部署。
- `docs/harness`：agent 工作方式和文档规则。

## 瘦身规则

1. 一个文件只回答一个主要问题。
2. 超过 160 行时优先拆分。
3. 旧路径文档只做索引。
4. 删除已失效环境假设和历史 KPI。
5. 示例只保留能保护契约的最小 shape。

## 同步规则

行为变化时同步：

- 代码
- 测试
- TypeScript 类型或 Pydantic model
- `docs/contracts` 或 `docs/architecture`

验证入口变化时同步：

- `AGENTS.md`
- `docs/operations/verification.md`
- `scripts/test.ps1`
- 文档契约测试
