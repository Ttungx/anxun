# 答辩示意图 Mermaid 汇总

本文汇总比赛答辩中需要的 5 张示意图 / 流程图，均基于当前项目文档与 `.zread/wiki/versions/2026-04-18-211821` 的架构事实整理。

## 使用说明

- 下列“高宽比”均按 `高 / 宽` 理解。
- Mermaid 本身不直接锁定导出比例，建议在渲染或截图时按对应尺寸导出。
- 每张图都单独附带 `init` 配置，尽量保持浅色、高级、克制的统一风格。
- 如需放入 PPT，建议导出为 `SVG` 后再做局部微调。

## 比例建议

| 图名 | 高宽比 | 建议尺寸 |
|------|--------|----------|
| 方案总览架构图 | `1.287` | `1400 x 1802` |
| 系统架构拓扑图 | `1.287` | `1400 x 1802` |
| 动态置信度修正 | `0.394` | `1600 x 630` |
| Docker 容器化架构示意 | `0.8` | `1400 x 1120` |
| 智慧校园无线覆盖解决方案架构示意 | `0.778` | `1400 x 1089` |

---

## 1. 方案总览架构图

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#F6F3EE",
    "primaryColor": "#E7E2D8",
    "primaryTextColor": "#2E3133",
    "primaryBorderColor": "#A8B8A5",
    "lineColor": "#7E8B7A",
    "secondaryColor": "#EFE7D7",
    "tertiaryColor": "#F4EFE6",
    "clusterBkg": "#F8F5EF",
    "clusterBorder": "#CBB792",
    "fontFamily": "HarmonyOS Sans SC, Source Han Sans SC, sans-serif"
  },
  "flowchart": {
    "curve": "linear",
    "nodeSpacing": 28,
    "rankSpacing": 36,
    "htmlLabels": true
  }
}}%%
flowchart TB
    subgraph scene["校园多区域网络场景"]
        d1["宿舍区<br/>终端密集 / 流量多样"]
        d2["教学区<br/>课堂终端 / 无线接入"]
        d3["实验室区<br/>科研设备 / 数据敏感"]
        d4["办公区<br/>业务终端 / 管理流量"]
    end

    subgraph edge["边缘智能检测层"]
        e1["Edge-Agent 1<br/>流重组 → 双重截断 → SVM初筛<br/>→ LLM精判 → Incident聚合"]
        e2["Edge-Agent 2<br/>流重组 → 双重截断 → SVM初筛<br/>→ LLM精判 → Incident聚合"]
        e3["Edge-Agent 3<br/>流重组 → 双重截断 → SVM初筛<br/>→ LLM精判 → Incident聚合"]
        local["原始流量留在本地<br/>边缘完成实时检测"]
    end

    pkg["Event Package<br/>结构化情报上传"]
    handle["Retrieval Handle<br/>证据句柄"]
    note1["只上传结构化情报<br/>不上传原始 pcap / payload"]

    subgraph center["中心协同研判层"]
        c1["Central-Agent<br/>案件编排 / 跨区域关联<br/>复核纠错 / 动作下发"]
        c2["Console 统一控制台<br/>检测发起 / 结果展示 / 全网分析"]
        c3["共享分类模型服务<br/>多个 edge 共享推理能力"]
        c4["外部 LLM 复核接口<br/>中心侧综合研判"]
    end

    slogan["边缘实时检测，中心协同研判，结构化情报上云"]

    d1 --> e1
    d2 --> e2
    d3 --> e3
    d4 --> e2

    e1 --> pkg
    e2 --> pkg
    e3 --> pkg
    local --- e2
    pkg --> c1
    handle -.按需回拉.-> c1
    note1 --- pkg

    c2 --> e1
    c2 --> c1
    c3 --- e1
    c3 --- e2
    c3 --- e3
    c1 --> c4
    c1 --> c2
    slogan --- c1

    classDef scene fill:#F4EFE6,stroke:#CBB792,color:#2E3133,stroke-width:1px;
    classDef edge fill:#EEF2EA,stroke:#A8B8A5,color:#2E3133,stroke-width:1.2px;
    classDef center fill:#EEE8DE,stroke:#7E8B7A,color:#2E3133,stroke-width:1.2px;
    classDef accent fill:#F8F5EF,stroke:#C96A4B,color:#2E3133,stroke-width:1.2px;

    class d1,d2,d3,d4 scene;
    class e1,e2,e3,local edge;
    class c1,c2,c3,c4 center;
    class pkg,handle,note1,slogan accent;
```

---

## 2. 系统架构拓扑图

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#F6F3EE",
    "primaryColor": "#E7E2D8",
    "primaryTextColor": "#2E3133",
    "primaryBorderColor": "#A8B8A5",
    "lineColor": "#7E8B7A",
    "secondaryColor": "#EFE7D7",
    "tertiaryColor": "#F4EFE6",
    "clusterBkg": "#F8F5EF",
    "clusterBorder": "#CBB792",
    "fontFamily": "HarmonyOS Sans SC, Source Han Sans SC, sans-serif"
  },
  "flowchart": {
    "curve": "linear",
    "nodeSpacing": 28,
    "rankSpacing": 36,
    "htmlLabels": true
  }
}}%%
flowchart TB
    subgraph cp["控制平面 Control Plane"]
        console["Console<br/>检测任务发起 / 状态查看<br/>案件查询 / 全网分析入口"]
    end

    subgraph ep["边缘执行平面 Edge Execution Plane"]
        edge1["Edge-Agent edge1<br/>五阶段检测 / 证据缓存 / 事件上报"]
        edge2["Edge-Agent edge2<br/>五阶段检测 / 证据缓存 / 事件上报"]
        edge3["Edge-Agent edge3<br/>五阶段检测 / 证据缓存 / 事件上报"]
        svm["svm-filter-service<br/>32维特征向量快速初筛"]
        model["central-edge-model-service<br/>共享 LLM 分类推理服务"]
    end

    subgraph cc["中心认知平面 Central Cognitive Plane"]
        central["Central-Agent<br/>案件编排 / 跨 edge 关联<br/>复核纠错 / 动作下发"]
        store["Report Store / Case Store<br/>案件 / 事件 / 时间线持久化"]
        ext["外部 LLM API<br/>中心复核分析"]
    end

    deny1["禁止：Console 不能直连 SVM"]
    deny2["禁止：Console 不能直连模型服务"]
    single["默认：单 edge 定向检测"]
    edge_only["中心仅接收结构化事件<br/>原始流量不进入中心"]

    console -->|检测任务提交| edge1
    console -->|按配置可路由| edge2
    console -->|按配置可路由| edge3
    console -->|案件查询 / 全网分析| central

    edge1 -->|SVM 初筛| svm
    edge2 -->|SVM 初筛| svm
    edge3 -->|SVM 初筛| svm

    edge1 -->|分类推理| model
    edge2 -->|分类推理| model
    edge3 -->|分类推理| model

    edge1 -->|Event Package 上报| central
    edge2 -->|Event Package 上报| central
    edge3 -->|Event Package 上报| central

    central -.证据回拉 / 动作下发.-> edge1
    central -.证据回拉 / 动作下发.-> edge2
    central -.证据回拉 / 动作下发.-> edge3
    central -->|案件持久化| store
    central -->|中心复核分析| ext

    single --- console
    edge_only --- central
    deny1 --- console
    deny2 --- console

    classDef plane fill:#F8F5EF,stroke:#CBB792,color:#2E3133,stroke-width:1px;
    classDef service fill:#EEF2EA,stroke:#A8B8A5,color:#2E3133,stroke-width:1.2px;
    classDef center fill:#EEE8DE,stroke:#7E8B7A,color:#2E3133,stroke-width:1.2px;
    classDef warn fill:#F5E7E2,stroke:#C96A4B,color:#2E3133,stroke-width:1.1px;

    class console,edge1,edge2,edge3,svm,model,central,store,ext service;
    class deny1,deny2,single,edge_only warn;
```

---

## 3. 动态置信度修正

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#F6F3EE",
    "primaryColor": "#E7E2D8",
    "primaryTextColor": "#2E3133",
    "primaryBorderColor": "#A8B8A5",
    "lineColor": "#7E8B7A",
    "secondaryColor": "#EFE7D7",
    "tertiaryColor": "#F4EFE6",
    "clusterBkg": "#F8F5EF",
    "clusterBorder": "#CBB792",
    "fontFamily": "HarmonyOS Sans SC, Source Han Sans SC, sans-serif"
  },
  "flowchart": {
    "curve": "linear",
    "nodeSpacing": 24,
    "rankSpacing": 30,
    "htmlLabels": true
  }
}}%%
flowchart LR
    in1["输入 1<br/>SVM 置信度<br/>svm_confidence"]
    in2["输入 2<br/>LLM 标签 / 置信度<br/>llm_label / llm_confidence"]
    in3["输入 3<br/>流上下文特征<br/>dst_port / packet_count / evidence_signals"]

    merge["候选结果汇总<br/>classification + flow context"]
    cand{"guardrail_candidate ?"}
    protect{"LLM 是否高置信 Normal ?"}
    smb{"SMB 冲突 ?<br/>dst_port = 445<br/>packet_count ≥ 3<br/>SVM ≥ 0.7"}
    scan{"扫描冲突 ?<br/>evidence_signals 含 scan<br/>SVM ≥ 0.7"}
    hard{"强冲突 ?<br/>SVM ≥ 0.9<br/>LLM = Normal<br/>LLM 低置信"}

    keep["保持原始结果<br/>final_label 不变<br/>guardrail_adjusted = false"]
    fix["修正为 Suspicious<br/>final_reason = overruled_by_guardrail<br/>guardrail_adjusted = true"]
    output["输出结果<br/>final_label / final_reason / guardrail_adjusted"]
    note["仅在高风险信号与低置信 Normal 明显冲突时<br/>触发保守纠偏"]

    in1 --> merge
    in2 --> merge
    in3 --> merge
    merge --> cand

    cand -- 否 --> keep
    cand -- 是 --> protect
    protect -- 是 --> keep
    protect -- 否 --> smb
    smb -- 是 --> fix
    smb -- 否 --> scan
    scan -- 是 --> fix
    scan -- 否 --> hard
    hard -- 是 --> fix
    hard -- 否 --> keep
    keep --> output
    fix --> output
    note --- fix

    classDef input fill:#EEF2EA,stroke:#A8B8A5,color:#2E3133,stroke-width:1.1px;
    classDef judge fill:#F4EFE6,stroke:#CBB792,color:#2E3133,stroke-width:1.1px;
    classDef safe fill:#E9F1E6,stroke:#7E8B7A,color:#2E3133,stroke-width:1.2px;
    classDef risk fill:#F5E7E2,stroke:#C96A4B,color:#2E3133,stroke-width:1.2px;
    classDef output fill:#EEE8DE,stroke:#7E8B7A,color:#2E3133,stroke-width:1.2px;

    class in1,in2,in3,merge input;
    class cand,protect,smb,scan,hard judge;
    class keep safe;
    class fix,note risk;
    class output output;
```

---

## 4. Docker 容器化架构示意

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#F6F3EE",
    "primaryColor": "#E7E2D8",
    "primaryTextColor": "#2E3133",
    "primaryBorderColor": "#A8B8A5",
    "lineColor": "#7E8B7A",
    "secondaryColor": "#EFE7D7",
    "tertiaryColor": "#F4EFE6",
    "clusterBkg": "#F8F5EF",
    "clusterBorder": "#CBB792",
    "fontFamily": "HarmonyOS Sans SC, Source Han Sans SC, sans-serif"
  },
  "flowchart": {
    "curve": "linear",
    "nodeSpacing": 24,
    "rankSpacing": 34,
    "htmlLabels": true
  }
}}%%
flowchart TB
    user["Browser / User"]

    subgraph host["Docker Host"]
        subgraph net["tanwei-internal 内部网络"]
            console["console<br/>3000 / 512MB"]
            central["central-agent<br/>8003 / 512MB"]
            edge1["edge-agent edge1<br/>8002 / 500MB<br/>默认单 edge"]
            edge2["edge-agent-edge2<br/>8004 / 500MB<br/>multi-edge profile"]
            edge3["edge-agent-edge3<br/>8005 / 500MB<br/>multi-edge profile"]
            svm["svm-filter-service<br/>8001 / 300MB"]
            model["central-edge-model-service<br/>8090 / 4GB + GPU"]
        end

        vol1[("central-agent-data<br/>案件归档卷")]
        vol2[("/models:ro<br/>共享模型权重")]
        vol3[("uploads<br/>edge1 临时目录")]
        vol4[("uploads-edge2<br/>edge2 临时目录")]
        vol5[("uploads-edge3<br/>edge3 临时目录")]
        vol6[("/app/demo-samples:ro<br/>演示样本")]
    end

    mode["默认单 edge 部署<br/>开启 multi-edge profile 后增加 edge2 / edge3"]
    share["共享模型服务<br/>避免每个 edge 重复部署 LLM"]

    user --> console
    console --> edge1
    console --> central

    edge1 --> svm
    edge2 --> svm
    edge3 --> svm

    edge1 --> model
    edge2 --> model
    edge3 --> model

    edge1 --> central
    edge2 --> central
    edge3 --> central

    central -.证据回拉 / 动作下发.-> edge1
    central -.证据回拉 / 动作下发.-> edge2
    central -.证据回拉 / 动作下发.-> edge3

    central --- vol1
    model --- vol2
    edge1 --- vol3
    edge2 --- vol4
    edge3 --- vol5
    edge1 --- vol6

    mode --- edge1
    share --- model

    classDef service fill:#EEF2EA,stroke:#A8B8A5,color:#2E3133,stroke-width:1.15px;
    classDef infra fill:#F4EFE6,stroke:#CBB792,color:#2E3133,stroke-width:1.1px;
    classDef accent fill:#EEE8DE,stroke:#7E8B7A,color:#2E3133,stroke-width:1.15px;

    class console,central,edge1,edge2,edge3,svm,model service;
    class vol1,vol2,vol3,vol4,vol5,vol6,user infra;
    class mode,share accent;
```

---

## 5. 智慧校园无线覆盖解决方案架构示意

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#F6F3EE",
    "primaryColor": "#E7E2D8",
    "primaryTextColor": "#2E3133",
    "primaryBorderColor": "#A8B8A5",
    "lineColor": "#7E8B7A",
    "secondaryColor": "#EFE7D7",
    "tertiaryColor": "#F4EFE6",
    "clusterBkg": "#F8F5EF",
    "clusterBorder": "#CBB792",
    "fontFamily": "HarmonyOS Sans SC, Source Han Sans SC, sans-serif"
  },
  "flowchart": {
    "curve": "linear",
    "nodeSpacing": 24,
    "rankSpacing": 34,
    "htmlLabels": true
  }
}}%%
flowchart LR
    subgraph biz["校园业务场景层"]
        dorm["宿舍区<br/>手机 / 笔记本 / IoT 终端"]
        teach["教学区<br/>课堂终端 / 教学业务"]
        lab["实验室区<br/>科研设备 / 数据敏感"]
        office["办公区<br/>办公终端 / 管理流量"]
    end

    subgraph ap["无线接入层"]
        ap1["AP 接入簇 A"]
        ap2["AP 接入簇 B"]
        ap3["AP 接入簇 C"]
        ap4["AP 接入簇 D"]
    end

    subgraph agg["区域汇聚层"]
        ac1["区域汇聚 1<br/>AC / 汇聚交换"]
        ac2["区域汇聚 2<br/>AC / 汇聚交换"]
        ac3["区域汇聚 3<br/>AC / 汇聚交换"]
        ac4["区域汇聚 4<br/>AC / 汇聚交换"]
    end

    subgraph edge["边缘智能监测层"]
        edge1["Edge-Agent 1<br/>本地异常流量检测"]
        edge2["Edge-Agent 2<br/>原始流量本地保留"]
        edge3["Edge-Agent 3<br/>结构化情报上送"]
    end

    subgraph center["中心协同层"]
        soc["校园中心机房 / 安全运营中心"]
        central["Central-Agent<br/>跨区域关联 / 案件研判"]
        console["Console 统一控制台<br/>可视化展示 / 检测发起"]
        model["共享模型服务"]
    end

    note1["无线覆盖到区域，智能检测下沉到边缘"]
    note2["原始流量本地留存，结构化情报统一研判"]

    dorm --> ap1 --> ac1 --> edge1
    teach --> ap2 --> ac2 --> edge2
    lab --> ap3 --> ac3 --> edge3
    office --> ap4 --> ac4 --> edge2

    edge1 -->|结构化情报| central
    edge2 -->|结构化情报| central
    edge3 -->|结构化情报| central

    central --> soc
    central --> console
    model --- edge1
    model --- edge2
    model --- edge3

    note1 --- edge1
    note2 --- central

    classDef biz fill:#F4EFE6,stroke:#CBB792,color:#2E3133,stroke-width:1.1px;
    classDef access fill:#EEF2EA,stroke:#A8B8A5,color:#2E3133,stroke-width:1.1px;
    classDef center fill:#EEE8DE,stroke:#7E8B7A,color:#2E3133,stroke-width:1.15px;
    classDef accent fill:#F5E7E2,stroke:#C96A4B,color:#2E3133,stroke-width:1.15px;

    class dorm,teach,lab,office biz;
    class ap1,ap2,ap3,ap4,ac1,ac2,ac3,ac4,edge1,edge2,edge3 access;
    class soc,central,console,model center;
    class note1,note2 accent;
```

