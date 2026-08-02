# Page override: Theater（协同态势）

继承 `MASTER.md`。OpenCodex **无对等页**；壳与 panel/badge 仍用 MASTER。密度可对照 Dashboard 多块信息，**不**对照 provider workspace 业务行。

## 信息架构（保持）

```text
[ StatusBar 全宽 ]
[ Topology + Timeline 主列 | Chat 侧列 ]
```

## 布局

| 项 | 规则 |
|----|------|
| 主/侧栏 | 现有 grid 比例可保留；gap 用 `--space-3`–`4` |
| StatusBar | 高 ~34–38px；`surface` + `border`；**无**奶油底、无过度胶囊装饰 |
| 最小高度 | 继续用 `--console-theater-*` 等，按 MASTER 下调后的 dense 值 |

## TheaterStatusBar

| 元素 | Token / 规则 |
|------|----------------|
| 条背景 | `--surface` |
| 边框 | `--border` |
| 在线点 | `--green` + `--green-soft` 外晕 |
| 指标字 | label/control；数值 semibold |
| 时钟 | mono 可选 |

对照气质：OpenCodex 顶栏控件扁、信息密度高（非其具体 DOM）。

## TheaterTopology

| 元素 | 规则 |
|------|------|
| 链路 stroke | `--text` / `--faint`，opacity 降低；**废除** `#366d64` 青绿 |
| 端点 fill | `--text` |
| 中心 pulse | `--accent-soft` fill + `--border` stroke |
| 节点卡 | `--surface` + `--border`；中心卡可用 `--raised` 或更深边 |
| 严重度左边线 | high=`--red`，medium=`--amber`，low=`--green` |
| active 边 | 可选 `--blue` / `--blue-soft`（信息，非 CTA） |
| flow 动画 | 可保留；`prefers-reduced-motion` 下关闭 |
| 阴影 | 节点卡 **无** 大阴影 |

## TheaterTimeline

| 元素 | 规则 |
|------|------|
| 面板 | `.panel` 级 surface |
| 表头 | `--raised`；字 label + medium |
| 行 | surface；border-soft 分割 |
| 标题 | ≤ subtitle，避免 22px+ 展示体 |
| 事件时间 | mono / caption |

表语法对齐 OpenCodex `.tbl` 精神（头 muted、行 hover）。

## TheaterChatPanel

| 元素 | 规则 |
|------|------|
| 面板底 | `--surface`（废除绿纸 `#f8faf5`） |
| 消息 | border + surface；user 可用 `--raised` |
| assistant | 左边线 `3px solid var(--text)` |
| user | 左边线 `--faint` |
| 错误 | `--red` |
| 发送按钮 | `.btn-primary` pill |
| 输入 | `.input` focus ring |

## 验收补充

- [ ] 无青绿/奶油纸感  
- [ ] 严重度仅靠 token 色 + 文案/标签  
- [ ] 对话主按钮 monochrome  
