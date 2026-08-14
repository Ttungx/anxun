---
name: system-optimization
description: 探微代码卫生与分层优化的候选顺序
type: decision-record
status: draft
updated_at: 2026-08-14
---

# 系统优化候选

本文件只保存会改变后续实现顺序的候选，不授权代码修改。落实前必须用 CodeGraph 和当前测试重新确认事实。

## 不变量

- 不改变 Edge 本地闭环、raw-data 边界、默认关闭开关或 Windows-first。
- 不把 `training/` 或训练虚拟环境引入运行时镜像。
- 不删除动态入口、flag-on-path 模块或被契约测试保护的兼容 seam。
- 每次只做一个行为不变、可回滚的切片。

## 候选顺序

| 顺序 | 假设 | 开工门 | 退出门 |
|---|---|---|---|
| WS1 | 删除无调用者的旧 Console 组件 | CodeGraph/导入搜索仍为 0，页面路由不依赖 | frontend test + build |
| WS2 | 删除 SVM runtime 内无调用者的 synthetic trainer helper | 全仓调用者仍为 0，`load_model` 行为不变 | SVM 测试通过 |
| WS3 | 收敛重复 feature extractor 所有权 | 先建立 train/serve 32 维向量一致契约 | 单一真源且训练/推理回归通过 |
| WS4 | 去除 SEQ_CLS runtime 对 `training.adapter_pipeline` 的 flag-on-path 导入 | 权重加载仍默认关闭，不 COPY `training/` | runtime 无 `from training.`，provider fail-closed 测试通过 |

后续候选：Central wire schema 共享、Console backend 编排拆分。它们没有批准的边界和验证门，不进入当前排期。

## 授权门

用户选择一个 WS 后，才创建最小 Development Spec；不得把多个 WS 与 TD-021～TD-035 合并成“大优化”。
