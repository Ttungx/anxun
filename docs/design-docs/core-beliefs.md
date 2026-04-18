---
name: core-beliefs
description: 探微系统在 console + edge-agent + central-agent 架构下的核心信仰与红线
type: project
---

# 核心信仰与物理约束

## 1. 架构信仰

1. `console` 是统一控制台，不再是”单边缘测试页面”。
2. `edge-agent` 必须可以独立完成边缘检测闭环。
3. `central-agent` 消费结构化情报、编排案件复核，并可向 edge 下发 `increase_observation` / `track_entity` 动作，但不重跑边缘检测。
4. 全网综合研判必须由管理员手动触发，不做自动实时联动。
5. 端云链路永远优先带宽与隐私安全。

## 2. 部署与资源约束

系统面向边缘部署场景，默认 Docker 容器化运行。

| 维度 | 规格 |
|------|------|
| 内存 | 2GB ~ 4GB |
| 存储 | 10GB ~ 50GB SSD |
| 总容器内存上限（基础闭环） | ~2.3GB |
| 共享 edge 分类推理方式 | central-edge-model-service + vLLM + HuggingFace weights |
| central-agent 推理方式 | 外部 LLM API |

## 3. 技术栈红线

### 3.1 允许的技术栈

| 类别 | 允许 |
|------|------|
| 语言 | Python 3.10 |
| Web 框架 | FastAPI |
| 网络解析 | scapy |
| 机器学习 | scikit-learn, libsvm |
| 分词器 | sentencepiece |
| 共享 edge 分类运行时 | vLLM + HuggingFace weights |
| central-agent 推理接入 | 通过 Base URL + API Key 访问外部 LLM |

### 3.2 绝对禁止的依赖/模式

| 禁止库/模式 | 适用范围 | 替代方案 | 原因 |
|--------|----------|----------|------|
| torch/tensorflow 直接进 `edge-agent` | `edge-agent` | 远程调用 `central-edge-model-service` | 避免把重推理栈带到边缘编排层 |
| transformers 直接进 `edge-agent` | `edge-agent` | 远程调用 `central-edge-model-service` | 依赖链臃肿 |
| pandas | 全仓主运行时 | 原生 dict/list | 内存开销大 |
| `central-agent` 本地常驻巨型模型 | `central-agent` | 外部 LLM API | 继续保持中心研判层轻量 |

## 4. 工程指标红线

| 指标 | 目标值 | 红线值 |
|------|--------|--------|
| SVM 推理延迟 | < 1ms | > 10ms 告警 |
| LLM 推理延迟 | < 100ms | > 500ms 告警 |
| 端到端检测延迟 | < 5s | > 30s 超时 |
| 带宽压降率 | > 70% | < 50% 不达标 |

## 5. 端云数据安全红线

### 5.1 绝对禁止上云

- 原始 pcap 二进制
- 原始 payload
- 完整数据包十六进制
- 边缘 prompt/完整模型输出
- 本地路径、内部 URL、环境变量、异常栈

### 5.2 必须保留的上云信息

- `edge_id`、`report_id`、`schema_version`
- 五元组与流量元信息
- SVM 与边缘分类结果
- 压缩 token 与带宽压降统计

## 6. 运行边界红线

1. `edge-agent` 失败不传播为全网不可用。
2. `edge-agent -> central-agent` 上报失败不阻断边缘本地完成。
3. `central-agent` 单 Edge 分析失败不破坏归档。
4. `central-agent` 全网分析失败不影响单 Edge 查询和分析。
