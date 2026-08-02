# Page override: Workspace（检测工作台）

继承 `MASTER.md`。  
**OpenCodex 对照**：

- 控件：`.btn` / `.input` / segmented（`components.md` 分割筛选）  
- 宽度思想：provider workspace 的 **rail + detail**（rail 固定、detail `1fr`）— **只借布局比例，不借 provider 行 DOM**  
- 路径：`docs/design-system/components.md` § Provider workspace 中 rail 240–280 思路 → 探微左栏约 300–360  

## 信息架构（保持）

```text
[ 左：样本源 / 上传 / demo | 右：流水线进度 + 结果快照 ]
```

## 左栏

| 元素 | 规则 |
|------|------|
| 容器宽 | minmax(300–360) 级（token：`--console-workspace-left-*`） |
| 源切换 | segmented / 双 tab：min-height ~64（非 88）；active = accent-soft + text 边 |
| 列表行 | raised + border；hover raised-hover |
| 主行动 | `.btn-primary` |
| 次行动 | `.btn-ghost` |
| 文件区 | dashed border + raised；说明 muted |

## 右栏 — WorkflowProgressPanel

| 状态 | 边/底 |
|------|--------|
| active | amber + amber-soft |
| done | green + green-soft |
| stalled / slow | amber + amber-soft |
| failed | red + red-soft |

| 元素 | 规则 |
|------|------|
| summary 卡 | 四列扁平 raised；无奶油渐变 |
| 进度 track | `--raised` |
| 进度 fill | **`--accent` 实心**（废除棕金 gradient） |
| 指标 chip | accent-soft 底 |

## 验收补充

- [ ] 源切换与主按钮一眼可点  
- [ ] 进度状态靠 token + 文案，不靠棕金装饰  
