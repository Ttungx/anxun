# Page override: Archive（威胁归档）

继承 `MASTER.md`。  
**OpenCodex 对照**：

- 表/列表：`.tbl` / 行 hover（`styles.css` `.tbl` 段）  
- 筛选：segmented 或扁 filter bar（`components.md` 分割筛选）  
- master-detail 宽：同 workspace，列表当 rail（约 260–320）、详情 `1fr`  

## 信息架构（保持）

```text
[ 筛选条 ]
[ 列表 rail | 详情：报告 / 证据 / 复核 … ]
```

## 筛选条

- 扁：一行 control，**不要**大卡片再套一层  
- 输入 focus ring = accent-soft  
- 筛选项多时用 segmented + 换行，不藏 

## 列表

| 规则 | 值 |
|------|-----|
| 宽 | `--console-archive-list-min/max` ~260–320 |
| 行 | padding 10–12；border；默认 raised/surface |
| 选中 | accent-soft 底 + 可辨边 |
| 元数据 | caption/label；ID/时间 mono |
| hover | hover / raised-hover |

## 详情

- 外层 panel  
- 内部分区：最多一层子 card  
- 复核/时间线/证据：同一 border 语言；badge 表状态  
- 长文本/JSON：mono + raised 代码块（对齐 OpenCodex `.api-code` 气质）

## 验收补充

- [ ] 列表可扫、选中清晰  
- [ ] 无米色大卡片嵌套  
- [ ] 复核入口对比度足够  
