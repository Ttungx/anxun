# Page override: Overview（系统总览）

继承 `MASTER.md`。  
**OpenCodex 对照**：`gui/src/pages/Dashboard.tsx`、`dashboard-overview-*.tsx`、`assets/dashboard.png` — 指标卡 + 表/列表密铺，**无**营销 hero。

## 信息架构（保持区块，改皮肤）

```text
[ 可选简短 intro / 非英雄 ]
[ 指标条 metric tiles ]
[ 网格：节点 / 态势 / 可观测 / 最近活动 … ]
```

## 禁止（相对现状）

- hero 上 radial / linear 暖色光晕  
- `box-shadow: 0 14px 32px …` 类重投影  
- 26–32px 展示标题、uppercase tracking eyebrow  
- 奶油半透明按钮底 `rgb(255 253 250 / 0.7)`  

## 指标条

| 规则 | 值 |
|------|-----|
| 布局 | 3–4 列 grid；窄屏 2 或 1 |
| 磁贴 | `--raised` + `--border` + radius-sm |
| 标签 | muted + label/control |
| 数值 | semibold；重要数可用 title |

对齐 OpenCodex Dashboard 顶部 stat 卡气质（扁平、可扫）。

## 区块面板

- SolutionOverview / NetworkPosture / Observability / RecentActivity / EdgeInventory：统一 `.panel`  
- 区块标题 ≤ subtitle/title  
- 风险与状态：仅 green/amber/red（+ soft）；**禁止**散落 `#e5484d` 等 hex  
- 感染主机 chip：red-soft 底 + red 字 + mono  

## NetworkPosture

| tone | 左边线 |
|------|--------|
| high | `--red` |
| medium | `--amber` |
| low | `--green` 或信息场景 `--blue`（若语义是「低危信息」优先 green） |
| calm | `--border` |

## 验收补充

- [ ] 第一屏像运营总览，不像海报  
- [ ] 与 `opencodex/assets/dashboard.png` 同属「扁、密、中性」气质（色可 light）  
