# 模型训练工作区

这里只维护探微 Edge 任务模型的可复现训练链。当前基座是 `MiniCPM5-1B`；始终保存独立 adapter，不 merge、不量化、不生成 GGUF。

## 当前状态

- USTC、Botnet、DoH 已分别完成判别式 `SEQ_CLS` adapter 训练；首个工程接入包是 USTC `minicpm5-1b-ustc-seqcls-v1`。
- 三个结果都只具备同源隔离评估，不代表生产有效；TrafficLLM 全任务训练不是当前目标。
- 本地 RTX 4060 Laptop 8GB 只做数据、加载和最多 2 个 optimizer step 的验证；质量训练使用 ModelScope A10 24GB。

## 目录

| 路径 | 责任 |
| --- | --- |
| `adapter_pipeline/` | 唯一受维护的数据、训练、评估和 ModelPackage 实现 |
| `MiniCPM5-1B/` | 本地基座快照，不提交 Git |
| `trafficllm_raw_data/` | 只读原始数据镜像 |
| `TrafficLLM/` | 上游论文与源码参考（revision `95b88f7357dbdd24873be9744e223c9dbf193007`），不进入运行路径 |
| `tanwei-adapter-tran-log/` | 被 MS-00 引用的旧证据，不进入当前训练 |
| `archive/` | 旧 Qwen 实现，只作历史证据 |

`data/`、`artifacts/`、`reports/` 默认是可再生本地产物；唯一提交的数据快照是 `data/ustc_e0_local/`。当前入口见 [adapter_pipeline/README.md](adapter_pipeline/README.md)。
