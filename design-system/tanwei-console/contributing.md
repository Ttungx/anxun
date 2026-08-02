# Design System Contribution Guide（探微版）

> 改编自 `docs/references/opencodex/docs/design-system/contributing.md`，适配探微约束。  
> 真源：[MASTER.md](./MASTER.md)。运行时真源：`services/console/frontend/src/index.css`。

## 新 UI 之前

1. 是否已有 `.btn` / `.panel` / `.card` / `.badge` / PageHeader 能覆盖？先搜再造。
2. 能否只用现有 token 表达？颜色/字号/圆角必须走 `var(--token)` 或全局 class。
3. 新 token 是否至少两处复用？是则写入 MASTER 并改 `index.css`。

## 禁止

- TSX 中数字 `fontSize` / `fontWeight` / `lineHeight` / `letterSpacing`（算法布局除外：虚拟列表行高、SVG viewBox、拓扑坐标）。
- 页面组件直接写角色 hex/rgb。
- 绕过 token 的 `borderRadius: 999` 等散落魔法数。
- 单页专用 `font-family`。
- 复制一套与全局 `.btn` / `.panel` / `.badge` 重复的组件而不复用。
- 仅有 hover、无 `focus-visible` 的交互控件。
- 功能面板上的装饰渐变洗（选中态用 flat `color-mix` / `accent-soft`）。
- 暖色（米/棕/青绿/棕金）角色色回归。

## 允许的例外

虚拟列表行高、图表 cell、SVG viewBox、动态进度宽度等数据/算法相关的内联值可保留，但视觉角色值必须用 token。

## 验证命令（实施 Phase 4 门禁，结果应空）

```bash
# 暖色 hex/rgb 残留（注释命中可接受）
cd services/console/frontend
rg -n "f3eee7|7c6146|150 133 108|366d64|fbfcf8|f8faf5|b84f3c|b99243|42a5f5|e5484d|f5a623|139 134 128|70 50 20|124 97 70|255 253 250" src

# TSX 内联数字样式
rg -n "fontSize:\s*[0-9]|fontWeight:\s*[0-9]|lineHeight:\s*[0-9]|letterSpacing:\s*[0-9]" src --glob "*.tsx"

# 营销 letter-spacing
rg -n "letter-spacing:\s*0\.1[0-9]" src --glob "*.css"

# 残留大圆角
rg -n "border-radius:\s*[2-3][0-9]px" src --glob "*.css"

npm test && npm run build
```

前四条应空（暖色 rg 命中注释行可接受）。最后两条必须全绿。

## QA checklist（每次视觉变更）

- [ ] light/dark 下文本与状态色可读（对比度 ≥ 4.5:1）。
- [ ] 页标题/正文/标签/代码用对应 type token。
- [ ] 桌面与 760/980/1100/1280 viewport 无横向溢出。
- [ ] hover / active / focus-visible / disabled 状态齐全。
- [ ] 状态不只靠颜色（有文字或图标）。
- [ ] `prefers-reduced-motion` 生效。
- [ ] 无 emoji 图标；无暖色角色色。
- [ ] 与 MASTER token 一致。
- [ ] 视觉变更前后截图对比。
