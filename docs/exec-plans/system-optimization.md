---
name: system-optimization
description: 探微代码卫生与分层优化决策稿（第一性原理）
type: decision-record
status: draft
updated_at: 2026-08-14
---

# 系统优化决策稿（代码卫生与分层）

## 1. 本文是什么 / 不是什么

本文是 **Accepted Target / work-state**：记录探微代码卫生与分层的第一性原理诊断，以及后续落实工作的顺序与门。它**不是 Current Truth**，不描述系统当前承诺，不改变任何运行行为。落实者是后续独立 worker：本文不授权任何人现在删代码、合并服务、改默认开关或动脏工作树。

本文引用并依赖 [architecture-deep-review.md](architecture-deep-review.md)（上层架构方向的收敛短入口），不替代它；产品方向与当前事实以 `docs/product`、`docs/architecture`、`docs/contracts`、`docs/operations` 为准，本文只做诊断与排序。体裁与状态按 [docs/harness/documentation-system.md](../harness/documentation-system.md) 的工件矩阵：`decision-record` / `draft` 属于 Accepted Target 层，不进入 Current Truth，也不进入执行授权层（那是 `$start-work` 之后的事）。

### 引用的公理（引用或紧释义，不重写）

1. 难点是关联不是单次分类：把分散的流、主机、时间窗口和边缘节点连接成可解释事件，单流误报会消耗大量排查成本。见 [docs/product/positioning.md](../product/positioning.md)。
2. 低成本 / 高质量 / 易维护三支柱：edge 热路径轻量化，central 只消费结构化情报；结论带证据、case、timeline、correlation 和 correction，可复核可改进；服务边界清晰，Windows-first 开发，约束由测试保护。见 [docs/product/positioning.md](../product/positioning.md)。
3. edge 负责本地检测闭环，central 负责结构化记忆和跨事件研判，console 负责人机操作；central 不重跑 edge 检测；edge→central 默认只走结构化情报，raw pcap / payload / raw bytes / packet hex 不进默认契约，central→edge 只做结构化补证和动作。见 [docs/architecture/overview.md](../architecture/overview.md)、[docs/architecture/data-boundary.md](../architecture/data-boundary.md)。
4. 生产模型禁止在线自更新；Correction 和 agent 产物默认是不可信 Learning Candidate，回流数据边界未验证前不得激活学习闭环。见 [docs/exec-plans/master-roadmap.md](master-roadmap.md)。
5. 声明不得超过证据：Current Truth 只描述已验证行为，目标能力在 Milestone 通过后才晋升；证据等级为 Method-Reproduced → Lab-Generalized → Scenario-Validated → Shadow-Validated，没有现场证据时只能声明实际取得的等级。见 [docs/exec-plans/master-roadmap.md](master-roadmap.md)。
6. [AGENTS.md](../../AGENTS.md) 十条硬约束（每条一行释义，权威原文以链接为准）：
   1. Windows 是默认开发主机；WSL 只作 Docker Desktop 后端或 bash 兼容层。
   2. 虚拟环境用 uv：部署环境 `.venv`、训练环境 `.venvs/train`；commit message 用中文。
   3. 完成前优先运行 `.\scripts\test.ps1`；`bash ./scripts/test.sh` 是兼容入口。
   4. edge-agent 必须能在 central-agent 不可用时完成本地检测闭环，上报状态写入结果元数据。
   5. central-agent 不重跑边缘检测，基于 event、case、memory、correlation 与按需补证做研判。
   6. edge→central 默认禁止原始 pcap、payload、raw bytes、完整 packet hex 或等价 raw 字段。
   7. console 不直接调用 svm/cems 模型服务；模型服务只通过 edge-agent 进入用户工作流。
   8. edge-agent、console backend、svm-filter-service 运行时不得引入 torch/transformers/tensorflow/pandas 等重依赖。
   9. 修改 API 或跨服务契约时，必须同步测试、前端类型、后端适配和 `docs/contracts/`。
   10. 不回滚不相关改动；遇到工作树已有变化时先判断是否相关。

*本文超出活跃真源约 160 行的建议长度；进入任何落实 Milestone 前必须按第 6 节工作流拆分，不为行数机械切割。*

## 2. 声明 vs 生产 + Must-NOT

### 2.1 声明 vs 生产

声明列来自 [active-plan.md](active-plan.md)（pointer）与 roadmap 文字；生产列必须能落到 validation 或代码证据，`active-plan.md` 只出现在声明列，不作为生产证据。判定规则：任何能力上线或替换的断言，必须能在 validation 文件的「已取得 / 未取得」或代码默认值里找到对应项；找不到就按未晋升处理。

| 声明（active-plan / roadmap 文字） | 生产（validation / 代码证据） |
|---|---|
| 生产路径是 SVM 硬级联 + CaseViewBundle runner（active-plan.md:21） | 生产路径仍为 SVM 硬级联 + CaseViewBundle runner；同输入 Scenario、canary、cutover 未晋升，见 [validation/03-edge-multipath-runtime.md](validation/03-edge-multipath-runtime.md)（cutover 未晋升，第 11 行）与 [edge.md](../architecture/edge.md)（第 31-32 行"生产检测仍是硬级联"） |
| MS-03 多路径检测闭环已关闭（master-roadmap.md:71） | Behavior 在 SVM 前 fan-out 只写 shadow 记录，Fusion 快照默认 shadow_only（`admission_eligible=false`），RoutePolicy 默认确定性 `hard-cascade`，见 [edge.md](../architecture/edge.md) 第 31 行与 validation/03 第 16-18 行 |
| MS-02 SEQ_CLS 旁路可加载预测 | SEQ_CLS 默认关：`ENABLE_SEQCLS_SHADOW=false` 时 edge 不调用 seqcls 服务（[edge.md](../architecture/edge.md) 第 29 行）；权重加载 `SEQCLS_LOAD_WEIGHTS=false` 默认，未加载引擎 fail-closed（`services/central-edge-seqcls-service/app/config.py:22`、`app/main.py:92`） |
| MS-03 cutover=TD-031（active-plan.md:13） | cutover 未晋升，列为 TD-031，见 [tech-debt.md](tech-debt.md) 第 18 行 |
| MS-04 完整状态机=TD-032（active-plan.md:13） | 完整 Case/Incident 状态机、Session 与 A0-A5 未晋升，Policy enforce 默认关，见 [validation/04-central-domain-kernel.md](validation/04-central-domain-kernel.md)（第 15、22 行）与 [tech-debt.md](tech-debt.md) 第 25 行 |
| MS-05 Graph=TD-033（active-plan.md:13） | Factual/Hypothesis Graph 与 memory tier 未晋升，生产 runner 仍吃 `bundle.to_dict()`，见 [validation/05-investigation-context-substrate.md](validation/05-investigation-context-substrate.md)（第 18、22 行）与 [tech-debt.md](tech-debt.md) 第 26 行 |
| MS-06 pi-agent-core=TD-034（active-plan.md:13） | pi-agent-core 与 runner 替换未晋升，shadow-eval 默认关闭，见 [validation/06-central-agentic-runtime.md](validation/06-central-agentic-runtime.md)（第 15、23 行）与 [tech-debt.md](tech-debt.md) 第 27 行 |
| MS-07 真实委派=TD-035（active-plan.md:13） | Delegation Gate 默认拒绝（`CENTRAL_DELEGATION_ENABLED=false` 时 `allow=false`），真实委派未晋升，见 [validation/07-selective-multi-agent.md](validation/07-selective-multi-agent.md)（第 15-17、21 行）与 [tech-debt.md](tech-debt.md) 第 28 行 |
| MS-08 受控学习脚手架在路线中 | MS-08 仍是 planned，激活条件未满足（MS-00-MS-07 未稳定、回流数据边界未验证），不自动训练，见 [roadmaps/08-controlled-learning-scaffolding.md](roadmaps/08-controlled-learning-scaffolding.md)（第 15-19、32-35 行） |

读表方法：同一行里，声明列描述「路线文字怎么说」，生产列描述「代码/validation 实际是什么」。两列不一致不是文档错误，而是本文件要暴露的迁移态；所有迁移态都已挂到 TD 编号，由 tech-debt.md 承接，不由本文件决定优先级。

### 2.2 Must-NOT for a hygiene worker

后续优化 worker 在落实任何工作流时不得：

1. 删除契约保护模块：`collaboration.ts` / `collaboration.py` 被 `tests/test_collaboration_event_contract.py` 锁定，删改须同步契约测试。
2. 无 train/serve 对照测试就合并两份 `feature_extractor`；TD-015 已为特征漂移付过一次代价（tech-debt.md:37）。
3. 把 `training/` COPY 进任何运行时镜像；ceqs 镜像当前刻意不包含它。
4. 把 `.venvs/train` 合并进 `.venv`；那会把 importorskip 变成 CUDA 硬依赖。
5. `git clean` 或提交当前脏工作树：写作时（2026-08-14）工作树有 22 个已修改路径，全部是进行中的文档结构调整（contracts、architecture、exec-plans 各 validation、operations），另有本文件为唯一新增未跟踪文件；`.gitignore`、`training/`、`docs/exec-plans/archive/`、`remote-ssh/`、`design-system/` 即使曾被改动也不得触碰、不得 stage。
6. 改写 Current Truth 或 `architecture-deep-review.md`；本文与它们各自独立。
7. 未在写作时现场 `diff` 就断言两份 feature_extractor 字节相同。

产品级门（合并服务、热路径 LLM、自动训练、shadow/RoutePolicy/多 Agent 默认开、削弱 Windows-first、新开 Milestone、激活 MS-08）以 [active-plan.md](active-plan.md) 为准；本文件不授权任何产品级变更。

## 3. 实际拓扑与分层诊断

### (a) 六个运行时服务，HTTP-only 边

六个运行时服务：console、edge-agent、svm-filter-service、central-edge-model-service（cems）、central-edge-seqcls-service（ceqs）、central-agent。职责分工见 [docs/architecture/overview.md](../architecture/overview.md)（第 18-25 行）：

| 服务 | 职责 |
|---|---|
| console | 操作入口、任务发起、case/correlation/observability/chat 展示 |
| edge-agent | 流量接入、SVM 初筛、窗口化、LLM 分类、行为融合、证据缓存、动作执行 |
| svm-filter-service | 轻量 SVM 初筛 |
| central-edge-model-service | OpenAI-compatible 生成式 edge 分类模型代理 |
| central-edge-seqcls-service | 默认关闭的 MiniCPM5 `SEQ_CLS` 旁路；只产生不可裁决预测 |
| central-agent | event ingest、case assignment、memory/correlation、LLM tool runner、review/correction/action |

服务之间只有 HTTP 边，全仓无 `from services.*` 导入（grep 0 命中）。ceqs 不在默认 compose profile（`--profile seqcls` 才启动，docker-compose.yml:325-328）。端口约定：console 3000、svm 8001、edge-agent 8002、central-agent 8003、cems 8090、ceqs 8091（`SEQCLS_BASE_URL=http://central-edge-seqcls-service:8091`，docker-compose.yml:109）。

```text
operator -> console frontend -> console backend
console backend -> edge-agent / central-agent（HTTP）
edge-agent -> svm-filter-service           POST /api/classify
edge-agent -> central-edge-model-service   OpenAI-compatible chat 接口
edge-agent -> central-edge-seqcls-service  shadow 旁路（默认关，--profile seqcls）
edge-agent <-> central-agent               结构化 reports/events + context/actions
central-agent -> external LLM              EXTERNAL_LLM_* 配置的 API
```

各边的契约形态：edge→svm 是 `POST /api/classify` 的 32 维特征分类；edge→cems 是 OpenAI-compatible 生成式接口（`services/edge-agent/app/classification_model_client.py` 封装）；edge→ceqs 是 `tanwei-seqcls-request/v1` / `tanwei-seqcls-prediction/v1` 的 shadow 旁路，预测是不可裁决的 softmax，不产生 verdict 或 Incident（ceqs README 契约节）；edge↔central 是结构化 Event Package / report archive 与 context retrieval / action dispatch（见 [data-boundary.md](../architecture/data-boundary.md)）；central→external LLM 走 `EXTERNAL_LLM_*` 配置，请求被 allowlist 与 16 KiB/64 KiB 上限约束。

console backend 只配置 `EDGE_AGENT_URL` / `CENTRAL_AGENT_URL`（`services/console/backend/app/main.py:75-76`），不直连任何模型服务（AGENTS.md 约束 7）。

### (b) 共享代码事实

唯一共享包是根目录 `tanwei_traffic/`，只 COPY 进 edge-agent 与 ceqs 镜像（`services/edge-agent/Dockerfile:24`、`services/central-edge-seqcls-service/Dockerfile:27`）。central-agent **不导入** `tanwei_traffic`（grep 0 命中），在 `services/central-agent/app/models.py` 自行声明 wire models（`EventEnvelope` 第 105 行、`EventPackageIn` 第 129 行、`EdgeReportIn` 第 76 行、`CorrectionRecord` 第 172 行等），因此 central 侧的字段语义只能靠契约测试和双端类型同步，没有单一包可 import。共享包由 `tests/test_tanwei_traffic.py` 扫描，禁止 torch/transformers/pandas/scapy。共享包发布没有版本管理：两个 Dockerfile 各自 COPY 当前工作树，改动即时生效，这是「无 `packages/` 层」的直接后果（见 Table C）。

central 侧不复用共享包是刻意的：wire models 在 `services/central-agent/app/models.py` 独立声明（`EventEnvelope`、`EventPackageIn`、`EdgeReportIn`、`CorrectionRecord`、`CaseRecord` 等 30+ 个模型），与 edge 契约通过 `tests/test_harness_contracts.py`、`tests/test_collaboration_event_contract.py` 等测试桥接。代价是同一字段语义在 edge 包与 central 模型里各写一遍，漂移只能靠测试发现；收益是 central 不背共享包的依赖负担。WS5（central 共享 wire schema）就是针对这个代价的 later candidate，本文只提名不给门。

### (c) latent flag-on-path 分层违规（ceqs → training）

`services/central-edge-seqcls-service/app/runtime.py:84` 的 `from training.adapter_pipeline.discriminative_adapter import configure_classification_head` 位于 torch `try/except ImportError`（77-82 行）**之外**，只有在 torch 导入成功后才会执行。而 ceqs Dockerfile 不 COPY `training/`（只 COPY requirements、`tanwei_traffic/`、scripts、app），docker-compose 把 `./training:/models:ro` 挂载到 `/models`（docker-compose.yml:337-340），这并不使 `training` 包可导入。因此一旦权重加载路径被打开且容器内 torch 可用，该导入会失败。**不得声称「seqcls 运行时今天就是坏的」**：默认 `SEQCLS_LOAD_WEIGHTS=false`（config.py:22），main.py:92 直接用 `UnloadedEngine("SEQCLS_LOAD_WEIGHTS=false")` fail-closed，只有配置显式开启后才走到 `try_load_torch_engine`（main.py:97），该路径默认不可达。这是一个 latent（flag 打开才显现）的缝合缺口，不是当前故障。该缺口有测试覆盖（`tests/test_seqcls_runtime_contract.py` 等锁定 fail-closed 语义），WS4 的出口门直接引用它们：改完 `runtime.py` 后这些契约测试必须全绿。

### (d) feature extractor 三重所有权

`services/edge-agent/app/feature_extractor.py` 与 `services/svm-filter-service/feature_extractor.py` 第 4 行都自称 "SINGLE source of truth"（本文写作时已读两文件头部确认头注释一致；未做全文件 diff，**不断言字节相同**）。第三变体 `tanwei_traffic/views.py` 的 `to_svm_feature_view`（第 77 行）只被训练侧使用（`training/adapter_pipeline/scripts/probe_frozen_representations.py:220`），不进 edge 运行时。三处语义必须一致，否则训练与推理向量漂移。TD-015 已经为「训练/推理特征不一致」付过一次代价（tech-debt.md:37，统一特征提取器后异常检测率 63% → 93%），所以 WS3 的 entry 门要求先落 train/serve 向量一致契约测试，再动文件。本文不指定 canonical 归属，只锁定不变量：edge-agent 那份是线上路径，svm 那份是训练路径，两者语义不得漂移。

### (e) SVM 训练链散落

训练脚本游离于 `training/` 之外：`services/svm-filter-service/models/train_svm.py`（真实数据训练入口，load_model 的报错日志也指引向它，main.py:160-163）、`scripts/train_svm_real_data.py`；`services/svm-filter-service/app/main.py:167` 的 `train_default_model` 是死代码（DEV/TEST ONLY，用合成数据训练兜底模型），写作时全仓 grep 仅命中定义处，`load_model`（main.py:145-164）不调用它，缺失模型时只记日志，`/ready` 返回 503，不会静默训练合成模型。也就是说 svm 服务有三个「训练」入口，但只有一个真实数据路径、一个游离脚本、一个内嵌死代码，训练侧的事实归属难以追踪。

运行时模型装配在 compose 里：`./services/svm-filter-service/models:/app/models:ro`（docker-compose.yml:65），`SVM_MODEL_PATH=/app/models/svm_model.pkl`（docker-compose.yml:67）。也就是说模型产物由宿主机目录挂进容器，`train_svm.py` 的输出路径与运行时装配路径必须人为对齐，这也是训练链散落的运维面。

### (f) verified clean（写作时 2026-08-14）

grep `import torch|from torch|import transformers|import pandas` 于 `services/edge-agent/app`、`services/console/backend/app`、`services/svm-filter-service/app`：0 命中；vllm 同样 0 命中（`grep -rln "vllm"` 三个目录均无文件）。console frontend 是 TypeScript 前端，不存在 Python 重依赖问题，不在扫描范围内。重依赖只存在于训练侧（`.venvs/train`，实测 torch 2.10.0+cu128、transformers 5.6.2、peft 0.18.1）。console backend 的对外依赖只有 `EDGE_AGENT_URL` / `CENTRAL_AGENT_URL` 两个环境变量（main.py:75-76、83、114）。该清理由 `tests/test_harness_contracts.py` 的 FORBIDDEN_IMPORTS 扫描机械保护（见第 5 节）。这份核查是后续所有 WS 的基线：任何工作流若向这三个目录引入重依赖，契约扫描会先红，无需人工审查。

不得把"合并服务"或"引入 `packages/` 目录"列为本文要求的下一步；central 共享 wire schema 只作为 later workstream（WS5）提名。

## 4. 死代码 / 重复 / 过时分级清单

本计划不删除任何东西，只分级。删除判据（落实者遵守）：只有当 0 导入者 **且** 不受契约测试保护 **且** 不是入口点 / 插件 / 动态加载 / flag 门控模块时，才可删；三条有一条不满足就降级到 Table B。落实者删除前必须重新 grep，本文件内的 grep 结论是写作时快照。分级而不是直接删，是因为无法枚举调用者的代码不能安全删除（SE4G 弃用原则）：Table B 就是「看似可删、实则被契约或流程锁定」的枚举，删它们等于删掉机械保护。

### Table A：高置信后续可删（本计划不删）

| path | class | how concluded | confidence |
|---|---|---|---|
| `services/console/frontend/src/components/OverviewBand.tsx` | dead | 写作时 grep `\bOverviewBand\b` 于 `services/console/frontend/src` 仅命中定义文件（第 8 行导出） | 高 |
| `services/console/frontend/src/components/Topbar.tsx` | dead/疑似 | 写作时 grep `\bTopbar\b` 无页面引用，只有定义自身；OpenCodex 前端重构（commit 69502c5「重构控制台前端：对齐 OpenCodex 设计语言」）后无页面映射 | 中高，落实前必须重新 grep |
| `services/console/frontend/src/components/TaskSummary.tsx` | dead/疑似 | 同上（App.tsx 中出现的 `ActiveTaskSummary` 是 API 类型名，非本组件，词边界 grep 不命中） | 中高，落实前必须重新 grep |
| `services/console/frontend/src/components/StageDetailBoard.tsx` + `StageDetailBoard.test.tsx` | dead/疑似 | 写作时 grep 只有测试文件引用组件自身（`StageDetailBoard.test.tsx:3`） | 中高，落实前必须重新 grep |

说明：Table A 的判定基于写作时（2026-08-14）的 grep 结果，是快照不是终身结论；WS1 的 entry 门强制落实者重新 grep，导入者不再为 0 就降级处理。

### Table B：看似死代码但不可删

| path | class | how concluded | confidence |
|---|---|---|---|
| `services/console/frontend/src/lib/collaboration.ts` | unsafe | 无运行时引用（grep 无页面导入，`case-collaboration.ts` 是另一个模块），但被 `tests/test_collaboration_event_contract.py` 锁定，与 `collaboration.py` 互为镜像 | 高 |
| `services/central-agent/app/collaboration.py` | unsafe | 无运行时引用（grep 仅 storage.py 注释提及），被同一契约测试锁定；删任一侧都会让另一侧失去镜像 | 高 |
| `training/archive/qwen35_lora_trainer.py` | frozen | 被 training-workspace 契约测试（`tests/test_training_workspace_docs.py`）冻结，是已归档训练记录不是死代码 | 高 |
| ceqs 服务（`services/central-edge-seqcls-service/`） | wired, not dead | flag-off（`ENABLE_SEQCLS_SHADOW=false`、`SEQCLS_LOAD_WEIGHTS=false`）但已接线、已测试（tests 5 个文件 + `tests/test_seqcls_runtime_contract.py` 等契约测试） | 高 |
| 根 `requirements.txt` | active bootstrap | `docs/operations/windows-dev.md:16` 的 `.venv` 引导入口（同一文件第 17-22 行逐服务安装各自 requirements） | 高 |

Table B 的共同点：删除收益几乎为零（无运行时调用方），删除成本高（破坏契约测试、冻结记录或文档引导），因此一律保留，只由 tech-debt.md 或训练工作区自己的流程处置。

### Table C：结构性模式（不是一次性死代码）

这些是「重复出现、修一处不够」的模式，对应 WS3-WS6 的结构性工作流，不做一次性修补：

| pattern | 证据 |
|---|---|
| feature_extractor 双份所有权 | edge-agent 与 svm-filter-service 各一份，都自称 SINGLE source of truth（见 3d） |
| SVM 训练脚本游离于 `training/` 之外 | `models/train_svm.py`、`scripts/train_svm_real_data.py` 不在训练工作区 |
| svm runtime 内嵌死 `train_default_model` | main.py:167，仅定义、无调用（见 3e） |
| console backend `main.py` 编排膨胀 | 单文件承载 env 解析、客户端构造、数十个端点（约 800+ 行） |
| 无 `packages/` 层 / Dockerfile COPY 耦合 | 共享代码只能靠两个 Dockerfile 各自 COPY `tanwei_traffic/`，无包管理边界 |
| 框架版本漂移 | `.venv` 本地 fastapi 0.138.0 vs 服务 pin 0.109.0（central-agent/edge-agent/svm）与 0.136.0（cems/ceqs） |

磁盘级杂物（`.tmp/`、`.zread/`、`docs/references/opencodex`）是 on-disk only，未被 git 跟踪，不列为 git 跟踪死代码，也不在本计划删除范围内；它们属于用户快照或展示材料（见 AGENTS.md「文档维护红线」），任何清理都另走决策，不由本文件触发。

## 5. 测试与依赖危害

1. 规范套件是 `.\scripts\test.ps1`（兼容入口 `bash ./scripts/test.sh`）。写作时已读脚本确认顺序：MS-00 System Scenario CLI（`tests/system_scenarios/test_ms00_baseline.py`，输出到 `docs/exec-plans/validation/ms00-ss0-report.json`）→ 根 pytest → 六个服务 pytest（central-agent、edge-agent、svm-filter-service、console backend、cems、ceqs）→ npm test（`--run`）→ npm build。脚本无跳过参数（`$ErrorActionPreference = "Stop"` 且 `Invoke-Native` 非零即 throw），任一步失败即中断，全绿才算过。除两个训练管线测试的 `importorskip` 外无可选项（`tests/training_adapter_pipeline/test_discriminative_adapter.py:65` skip safetensors、`test_trainer.py:69` skip torch）。根 pytest 同时覆盖契约扫描测试（test_harness_contracts / test_tanwei_traffic / test_container_slimming_contracts / test_collaboration_event_contract 等）。
2. 双 venv 不可合并：`.venv` 瘦（写作时实测 fastapi 0.138.0，无 torch/transformers/pandas/vllm），由根 `requirements.txt` 经 `uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt` 引导（windows-dev.md:16）；`.venvs/train` 胖（实测 torch 2.10.0+cu128、transformers 5.6.2、peft 0.18.1，来自 `training/requirements.txt` 引导）。合并会把训练测试的 skip 变成 CUDA 硬依赖，任何环境缺 GPU 就红。禁止。
3. 无 uv.lock / 无 CI：`.venv` 版本与 service pins 漂移，写作时实测本地 fastapi 0.138.0，而 central-agent / edge-agent / svm-filter-service pin `fastapi==0.109.0`，cems / ceqs pin `0.136.0`。无锁文件意味着新机器装出的 `.venv` 可能又一次漂移。实际影响：本地验证通过的版本组合与容器内 pin 的版本组合可能不同，行为差异只在容器环境显现，且没有 CI 兜底。记为 hazard，不在本计划「修复」。
4. 三个契约测试文件名（都是源码扫描器，是轻运行时约束与镜像瘦身的机械保护）：`tests/test_harness_contracts.py`（`FORBIDDEN_IMPORTS` 扫描 edge-agent / console backend / svm app 的禁入依赖，第 27 行起，与第 3(f) 节 verified clean 的核查范围一致；同时校验 exec-plans 文档链接与 frontmatter）、`tests/test_tanwei_traffic.py`（共享包禁 torch/transformers/pandas/scapy）、`tests/test_container_slimming_contracts.py`（Dockerfile COPY 断言，锁住 tanwei_traffic 的 COPY 方式）。另有 `tests/test_seqcls_runtime_contract.py` 等 ceqs 侧契约测试锁定权重加载与 fail-closed 语义，WS4 必须保持它们全绿。
5. `test.ps1` 自引用：`test_harness_contracts.py`（第 167-230 行）断言 `test.ps1` 必须覆盖的 Python 服务与 frontend 片段；后续重构测试入口（改顺序、换目标）必须同步更新该测试，否则契约测试自己会红。

CI 或 lockfile 只作为可选 later hazard 提及，不作为本文件的必做 next workstream；不得向 `.venv` 安装 torch。这些危害的共性是：它们都是「现在没坏、一改就坏」的静默约束。第 2.2 节 Must-NOT 与本节第 4 条的契约扫描测试，是这些约束仅有的机械保护，落实者不得绕过。

执行口径：服务级变更可以先跑局部测试（`pytest services/<svc>/tests`）加速迭代，但完成声明必须以全量 `.\scripts\test.ps1` 为准（AGENTS.md 约束 3）；本文件的 WS1-WS4 落实验收统一按各自 exit 门 + 全量套件执行。本节的五条与第 2.2 节 Must-NOT 互相印证：2.2 是行为禁令，本节是禁令背后的机制说明。

## 6. 后续落实工作流 + 与既有文档关系 + owner

每行工作流 = hypothesis / files / Must-NOT / entry / exit。顺序来自 Fowler 重构定义（先保行为，再动结构）：WS0 锁约束，WS1-WS2 删无行为影响的死代码，WS3-WS4 修分层与重复但保持语义（strangler 式小步），WS5-WS6 是结构性候选，WS7 指向已有债务队列。落实者以独立 `$start-work` 计划执行，每项都有门；未过 entry 门就不得开工。门语义：entry 是开工前提（通常是一次 re-grep 或一项契约测试），exit 是完成证据（测试绿 + 无回归 + 无静默漂移路径）；不设门的 WS5/WS6 只是提名，不进入任何排期。

**WS0（always on）** 不是一次性的工作流，而是其他所有工作流的常驻前提，对应 master-roadmap.md 的全局不变量：Edge 本地闭环、raw 不进 Central、生产模型不自我更新、声明不超过证据。它的 Must-NOT 就是 AGENTS.md 十条与第 2.2 节 Must-NOT 的总和。

WS 编号不是 Milestone 编号：任何 WS 落实都不自动开启 Milestone，里程碑的开启权始终在 [active-plan.md](active-plan.md)（不新开 Milestone 是当前门，WS0 常驻锁定）。

| id | hypothesis | files | Must-NOT | entry | exit |
|---|---|---|---|---|---|
| WS0 (always on) | 约束锁定，其他工作流的前提 | 全部 | 不新开 Milestone；不激活 MS-08；不默认开启任何 shadow/RoutePolicy/多 Agent；不动脏工作树 | 恒真 | 无 exit，常驻 |
| WS1 | Table A 高置信死 UI 可删且无回归 | `OverviewBand.tsx`、`Topbar.tsx`、`TaskSummary.tsx`、`StageDetailBoard.tsx`(+test) | 不删 Table B 任何文件；不动页面路由语义 | 重新 grep 导入者仍为 0 | 组件删除；frontend `npm test` + `npm run build` 绿；App.tsx 页面映射无回归 |
| WS2 | svm `train_default_model` 可删 | `services/svm-filter-service/app/main.py` | 不改 `load_model` 行为 | 全仓 grep 仅定义处（含测试） | svm 测试绿 |
| WS3 | feature_extractor 统一为单一模块，另一份 re-export 或删除 | 两份 feature_extractor、训练侧脚本 | 删除前不先落契约测试；不静默改 32 维语义 | 新增/保留 train/serve 向量一致契约测试（TD-015 已为此付过一次代价） | 单一 canonical 文件；train/serve 测试绿；无静默漂移路径 |
| WS4 | ceqs runtime→training 缝合 | `runtime.py`、ceqs Dockerfile、compose | **不** COPY `training/` 进镜像 | `SEQCLS_LOAD_WEIGHTS` 仍默认 false | `runtime.py` 无 `from training.`；seqcls 契约测试绿；权重加载路径 fail-closed 或用复制进来的 helper |
| WS5 (later candidate) | central 共享 wire schema（提名不给门） | `tanwei_traffic/`、central-agent models.py | 不并入 WS0-WS4 | 不设门 | 不设门 |
| WS6 (later candidate) | console backend 编排拆分（提名不给门） | `services/console/backend/app/main.py` | 不并入 WS0-WS4 | 不设门 | 不设门 |
| WS7 (已在队列) | TD-021..035 逐项消化（不重复立项） | [tech-debt.md](tech-debt.md) | 本文不新增债务条目，只指向 | 按 tech-debt.md 各自门 | 按 tech-debt.md 各自门 |

WS3 与 WS4 与既有债务条目有重叠但不重复：TD-015 已解决（特征统一的历史），WS3 是防止再次漂移的结构动作；TD-021（SEQ_CLS 真实 GPU 加载未测）与 WS4 的权重加载路径相关，但 WS4 只修导入缝合，不负责 GPU 验证，GPU 事项仍归 TD-021。重叠处各自保留在 tech-debt.md 的队列里，本文不改变它们的优先级。

### 与既有文档关系

本文件 **链接到** [architecture-deep-review.md](architecture-deep-review.md)、[master-roadmap.md](master-roadmap.md)、[tech-debt.md](tech-debt.md)、[active-plan.md](active-plan.md)、`docs/architecture/*`、[docs/harness/documentation-system.md](../harness/documentation-system.md)，不替代它们。第 2.1 表的生产列还直接引用 `docs/exec-plans/validation/*`（MS-02..07 的稳定证据），那是「声明 vs 生产」的裁决依据链。各自职责边界：

- `architecture-deep-review.md`：上层架构方向约束（主链、本地闭环、provenance、单 Investigator 默认）。
- `master-roadmap.md`：迁移顺序、依赖和证据门；本文件的 WS 顺序与它不冲突，WS0 即它的全局不变量。
- `tech-debt.md`：跨 Milestone 债务队列（TD-021..035）；本文件的 WS2/WS3/WS4 若与债务条目重叠，以 tech-debt.md 为准合并。
- `active-plan.md`：唯一恢复入口和产品级门；本文不改变任何门。
- `docs/architecture/*`：当前服务职责与数据边界；本文的拓扑诊断以它们为真源。
- `documentation-system.md`：权威边界与 frontmatter 规则；本文是 `decision-record` / `draft`，符合其状态矩阵。

声明 vs 生产的裁决权始终在 validation / 代码 / 契约测试，本文只是索引与排序。本文件被后续计划 supersede 时，按 documentation-system.md 的晋升与替代规则处理，不原地改写。

读者指引：后续优化 worker 先读本文件第 2.2、5、6 节再动手；产品方向疑问回 `architecture-deep-review.md`；顺序与证据门回 `master-roadmap.md`；排期与产品级门回 `active-plan.md`。

本文件的关闭路径：WS1 落实并验证后，由后续计划按 documentation-system.md 规则将其标记 superseded 或归档；本文件不自动进入 archive，也不需要任何人手动归档。

### Owner 与下一步

Owner：后续独立 worker。Next step：用 `$start-work` 开新计划执行 **WS1 only**（本文档唯一的下一步实现）；TD-021..035 另行排队，不得与本文件工作流合并立项。

本文不授权任何实施动作：不删文件、不合并服务、不开 Milestone、不激活 MS-08、不改默认开关、不提交脏工作树。落实者必须先按 WS1 写新的实现计划并获得批准，再动手。

## 附录：写作时核查记录（2026-08-14）

以下 grep 均在本文写作时于仓库根目录执行，是第 3、4 节判定的快照依据，与 git 提交点无关，供后续落实者复核。本附录是工作记录不是真源；真源仍在代码、validation 与契约测试里。

| 核查项 | 命令（示意） | 结果 |
|---|---|---|
| 轻运行时无重依赖 | `grep 'import torch\|from torch\|import transformers\|import pandas'` 于 edge-agent/app、console/backend/app、svm-filter-service/app | 0 命中 |
| vllm 检查 | `grep -rln "vllm"` 三个运行时目录 | 无文件 |
| central 不导入共享包 | `grep "tanwei_traffic"` 于 services/central-agent | 0 命中 |
| 共享包 COPY | `grep "COPY tanwei_traffic"` edge-agent/Dockerfile、ceqs/Dockerfile | 各 1 命中（:24 / :27） |
| ceqs 不 COPY training | `grep "training\|COPY"` ceqs/Dockerfile | 无 training COPY（:23-30 仅 requirements/tanwei_traffic/scripts/app/start.sh） |
| compose /models 挂载 | `grep "training\|/models"` docker-compose.yml | `./training:/models:ro`（:19 cems、:337 ceqs） |
| OverviewBand 导入者 | `grep '\bOverviewBand\b'` frontend/src | 仅定义文件（:8 导出） |
| Topbar / TaskSummary / StageDetailBoard | `grep '\bTopbar\b\|\bTaskSummary\b\|\bStageDetailBoard\b'` frontend/src | 仅定义自身与自身测试 |
| train_default_model 调用 | `grep "train_default_model"` 全仓 | 仅 main.py:167 定义处 |
| 跨服务 Python 导入 | `grep 'from services\.\|import services\.'` services/ | 0 命中（HTTP-only 佐证） |
| console 环境变量 | `grep "EDGE_AGENT_URL\|CENTRAL_AGENT_URL"` console/backend/app | 仅 main.py:75-76、83、114、813 |
| `.venv` 实测 | 列 `.venv/Lib/site-packages` + fastapi 版本 | fastapi 0.138.0；无 torch/transformers/pandas/vllm |
| `.venvs/train` 实测 | 列 `.venvs/train/Lib/site-packages` | torch 2.10.0+cu128、transformers 5.6.2、peft 0.18.1 |
| service pins | `grep "fastapi"` 各服务 requirements.txt | 0.109.0（central-agent/edge-agent/svm）、0.136.0（cems/ceqs） |
| 训练测试 importorskip | `grep "importorskip"` tests/training_adapter_pipeline/ | test_discriminative_adapter.py:65、test_trainer.py:69 |
| 脏工作树 | `git status --short` | 22 个已修改文档路径 + 本文件（唯一新增未跟踪） |

核查命令均可复跑；若复跑结果与本文不符，以运行代码为准更新本文并注明新日期。

快照日期与 frontmatter 的 `updated_at` 一致（2026-08-14）；若跨日复跑，请先更新本附录日期，再引用其中结论。
