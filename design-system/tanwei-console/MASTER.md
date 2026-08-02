# 探微控制台 Design System（MASTER）

> **真源**：本文件。页面覆盖见 `pages/<name>.md`（存在则覆盖对应节）。  
> **重构方案**（含 OpenCodex 必读路径与 Adopt/Adapt/Reject）：  
> [`docs/architecture/console-frontend-refactor.md`](../../docs/architecture/console-frontend-refactor.md)  
> **参考克隆**：`docs/references/opencodex/`（只读，不进构建）

| 项 | 值 |
|----|-----|
| 产品 | 探微 Console — 安全运营 / 异常检测台 |
| 主参考 | OpenCodex GUI design system + `gui/src/styles.css` |
| 基调 | **Monochrome ops**（白/近黑）；主操作非彩色 |
| 密度 | Dense dashboard（对照 OpenCodex control/label 级，非营销留白） |
| 动效 | Subtle：120ms / 180ms only |
| 主题 | Light 默认；Dark 用 `light-dark()` 同期定义；切换 UI 可二期 |
| 栈 | React + Vite + 原生 CSS（Modules + 全局 token/primitive） |
| 状态 | **代码已实施**（一期 Phase 0–5 完成）；运行时真源 = `services/console/frontend/src/index.css` |

---

## 0. 与 OpenCodex 的关系（摘要）

本设计系统 **数值与角色命名默认对齐** OpenCodex：

| 对齐来源 | 路径 |
|----------|------|
| 原则 | `docs/references/opencodex/docs/design-system/README.md` |
| 色/字/间距/圆角/动效 | `.../foundations.md` + `gui/src/styles.css` `:root` |
| 组件行为 | `.../components.md` |
| 贡献纪律 | `.../contributing.md` |
| 技术选型理由 | `docs/adr/0005-gui-design-token-system.md` |
| 导航间距 / toggle | `docs/adr/0004-gui-toggle-contrast-and-nav-spacing.md` |

**探微刻意不同**：

| 点 | OpenCodex | 探微 |
|----|-----------|------|
| 字体 | OpenAI Sans + 韩文栈 | 系统中文 UI 栈，无 CDN |
| 侧栏 | 玻璃 + 暖色色斑 | **克制玻璃**（中性单色光晕 + backdrop-filter）；光晕去暖色化 |
| 主区宽度 | 部分 980px 阅读宽 | 运营台 **全宽** 优先 |
| 领域 | Provider / Model | Theater / Case / Pipeline |
| i18n | 强制多语言 | 一期中文硬编码可接受 |

完整 Adopt / Adapt / Reject 表见重构方案 **§2**。

---

## 1. 原则（优先级从高到低）

对齐 OpenCodex design-system README，并加上探微约束：

1. **角色先于数值** — 选 `control`/`label`，不写魔法 `13px`。  
2. **Mono 仅机器数据** — 任务 ID、edge id、URL、版本、计数、代码。  
3. **4px 网格** — 重复间距用 `--space-*`。  
4. **状态用语义色** — 成功绿 / 警告琥珀 / 危险红；主操作 monochrome。  
5. **Light 与 Dark 一起设计** — `light-dark()` 一次写完。  
6. **原生 CSS 优先于新依赖** — 不引 Tailwind / shadcn / CSS-in-JS / 远程字体。  
7. **色不单独承载意义** — 状态旁有文字或图标。  
8. **功能面板禁止装饰渐变洗** — 选中用 flat tint（`accent-soft` / `color-mix`），对齐 OpenCodex `panel-accent` 思路。  
9. **卡片嵌套 ≤ 1 层** — 不为了「分区」无脑套 card。  
10. **离线与中文可读** — 字体必须系统可用（同 ADR 0005 精神）。

---

## 2. Color

### 2.1 Semantic tokens（与 OpenCodex 同名同值）

组件内 **禁止** 直接写 hex；只引用 token。

| 角色 | Token | Light | Dark | 用途 |
|------|-------|-------|------|------|
| 应用背景 | `--bg` | `#ffffff` | `#212121` | 主列背景 |
| 侧栏 | `--rail` | `#f9f9f9` | `#171717` | 导航轨 |
| 表面 | `--surface` | `#ffffff` | `#262626` | 面板、卡片底 |
| 抬升 | `--raised` | `#f4f4f4` | `#303030` | 行、输入底、次级块 |
| 抬升 hover | `--raised-hover` | `#ececec` | `#3a3a3a` | 行 hover |
| 边框 | `--border` | `#e6e6e6` | `#3d3d3d` | 默认 hairline |
| 弱边框 | `--border-soft` | `#f0f0f0` | `#333333` | 表行分割 |
| Hover 铺色 | `--hover` | black 3% | white 3% | 表行 hover 可选 |
| 主文本 | `--text` | `#0d0d0d` | `#ececec` | 标题、正文 |
| 次文本 | `--muted` | `#6e6e6e` | `#a6a6a6` | 说明 |
| 弱文本 | `--faint` | `#707070` | `#9a9a9a` | 元数据、placeholder |
| 主操作 | `--accent` | `#0d0d0d` | `#ececec` | Primary 按钮底 |
| 主操作 hover | `--accent-hover` | `#3d3d3d` | `#ffffff` | |
| 主操作字 | `--accent-ink` | `#ffffff` | `#0d0d0d` | Primary 按钮字 |
| 主操作软底 | `--accent-soft` | black 6% | white 9% | nav active、选中行 |
| 焦点环 | `--accent-ring` | black 50% | white 38% | `:focus-visible` |
| 成功 | `--green` | `#0a7d5c` | `#4ecb9d` | online、done |
| 成功软 | `--green-soft` | … | … | badge/底 |
| 警告 | `--amber` | `#9a4a08` | `#fbbf24` | stalled、中风险 |
| 警告软 | `--amber-soft` | … | … | |
| 危险 | `--red` | `#b91c1c` | `#f87171` | failed、高风险 |
| 危险软 | `--red-soft` | … | … | |
| 信息（少用） | `--blue` | `#1d4ed8` | `#7aa2ff` | 非 CTA；如拓扑 active |
| 信息软 | `--blue-soft` | … | … | |

实现参考：`docs/references/opencodex/gui/src/styles.css` 中 `:root` 的 `light-dark(...)` 写法。

### 2.2 主题切换

```text
:root            → color-scheme: light dark;  （跟随 OS）
:root[data-theme="light"] → color-scheme: light;
:root[data-theme="dark"]  → color-scheme: dark;
```

对齐 OpenCodex：`localStorage` 键与 cycle 控件可二期再做。

### 2.3 旧变量兼容别名（迁移期）

| 探微旧名 | 映射到 |
|----------|--------|
| `--surface-app` | `--bg` |
| `--surface-sidebar` | `--rail` |
| `--surface-panel` / `--surface-card` | `--surface` |
| `--surface-raised` | `--raised` |
| `--surface-accent` | `--accent-soft` |
| `--ink-strong` | `--text` |
| `--ink-soft` | `--muted` |
| `--ink-muted` | `--faint` |
| `--border-subtle` / `--border-strong` / `--border-color` | `--border` |
| `--accent-strong` / `--primary-color` / `--accent-primary` | `--accent` |
| `--accent-border` | `--accent` |
| `--accent-contrast` / `--primary-contrast` | `--accent-ink` |
| `--primary-hover` | `--accent-hover` |
| `--warning-color` | `--red` |
| `--text-primary` | `--text` |
| `--text-secondary` | `--muted` |
| `--text-tertiary` | `--faint` |
| `--bg-primary` | `--surface` |
| `--bg-secondary` | `--bg` |
| `--bg-tertiary` | `--rail` |
| `--shadow-panel` | `none`（内容区） |

别名是 **迁移工具**，新代码应直接写新名。

---

## 3. Typography

### 3.1 字体族

| Token | 栈 | 说明 |
|-------|-----|------|
| `--font-ui` | system-ui / Segoe UI / PingFang SC / Hiragino Sans GB / Microsoft YaHei / … | 全部 UI |
| `--font-code` | ui-monospace / SFMono / Cascadia Code / Consolas / … | 仅机器数据 |

- **禁止** Google Fonts / CDN（对齐 ADR 0005 离线可用性）。  
- OpenCodex 的 OpenAI Sans / Pretendard / Noto Sans KR：**不照搬**。

### 3.2 字号角色（与 OpenCodex 同）

| 角色 | Class | Token | px | 用途 |
|------|-------|-------|-----|------|
| Micro | `.text-micro` | `--text-micro` | 10 | 极短状态 |
| Caption | `.text-caption` | `--text-caption` | 11 | 元数据、侧栏 note |
| Label | `.text-label` | `--text-label` | 12 | 字段标签、表头、code |
| Control | `.text-control` | `--text-control` | 13 | 按钮、导航、筛选 |
| Body | `.text-body` | `--text-body` | 14 | 正文、卡片标题 |
| Subtitle | `.text-subtitle` | `--text-subtitle` | 16 | 品牌名、区块标题 |
| Title | `.text-title` | `--text-title` | 20 | **页标题**、关键数值 |
| Display | `.text-display` | `--text-display` | 24 | 空态大数（慎用） |

### 3.3 字重与行高

| 角色 | Token | 值 |
|------|-------|-----|
| regular / medium / semibold / bold | `--weight-*` | 400 / 500 / 600 / 700 |
| tight / ui / body / relaxed | `--leading-*` | 1.2 / 1.35 / 1.5 / 1.6 |

**禁止**：通篇 800；`letter-spacing: 0.08–0.12em` + `uppercase` 营销 eyebrow。

### 3.4 工具类

与 OpenCodex 一致提供：`.text-*`、`.font-medium` / `.font-semibold`、`.muted`、`.mono`（tabular-nums）。

---

## 4. Spacing / Radius / Control / Layout

### 4.1 Spacing（4px 网格，同 OpenCodex）

| Token | 值 | Token | 值 |
|-------|-----|-------|-----|
| `--space-0-5` | 2px | `--space-1` | 4px |
| `--space-1-5` | 6px | `--space-2` | 8px |
| `--space-3` | 12px | `--space-4` | 16px |
| `--space-5` | 20px | `--space-6` | 24px |
| `--space-8` | 32px | `--space-10` | 40px |
| `--space-12` | 48px | `--space-16` | 64px |

用法经验：控件内 4–8；卡片内 12–16；页分段 16–24（探微 denser，少用 48–64 空）。

兼容旧名：`--space-xs/sm/md/lg/xl/2xl` → 映射到上表。

### 4.2 Radius（同 OpenCodex）

| Token | 值 | 用途 |
|-------|-----|------|
| `--radius-2xs` | 4px | 焦点修正、小单元 |
| `--radius-xs` | 6px | 芯片 |
| `--radius-sm` | 8px | 输入、行、小卡 |
| `--radius` | 12px | **默认面板/卡片** |
| `--radius-lg` | 16px | 模态（若有） |
| `--radius-pill` | 999px | 按钮、badge、segmented |

**废除**探微 `--console-panel-radius: 28px`。

### 4.3 控件与图标

| Token | 值 |
|-------|-----|
| `--control-sm/md/lg/touch` | 28 / 34 / 40 / 44 |
| `--icon-sm/md/lg` | 14 / 16 / 20 |
| `--motion-fast/normal` | 120ms / 180ms |
| `--prose-measure` | 70ch（说明文字，非表格） |
| `--z-sticky/overlay/popover/modal` | 20 / 30 / 40 / 50 |

### 4.4 探微布局常量（目标）

| Token | 目标 | 说明 |
|-------|------|------|
| `--console-sidebar-width` | 220px（窄 188–200） | OpenCodex 232；略收 |
| `--console-main-pad` | 20px 24px 32px 级 | 非 30px 全向大垫 |
| `--console-page-gap` | 14–16px | 原 28 |
| `--console-panel-pad` | 14–16px | 原 30；OpenCodex panel 18，我们 denser |
| `--console-panel-radius` | `var(--radius)` = 12 | 原 28 |
| `--console-header-title-size` | `var(--text-title)` = 20px | 原 2.35rem |
| theater/workspace/archive min 宽高 | 按页覆盖略降 | 见 `pages/*` |

### 4.5 阴影

| 用途 | 规则 |
|------|------|
| 内容面板 / 卡片 | **默认无阴影** 或仅 hairline border |
| 下拉 / 模态 | `--shadow-sm` / `--shadow`（对齐 OpenCodex 浮层） |
| 禁止 | `0 10px 30px` 级大投影堆叠营销感 |

---

## 5. Motion

- 仅状态理解：hover 颜色/边框、drawer、toggle。  
- **禁止**装饰性无限动画作为默认（拓扑 flow 可保留，但降对比，且 `prefers-reduced-motion: reduce` 时关闭）。  
- **禁止** hover `translateY` 造成布局抖动（OpenCodex btn 也不做抬起位移）。

---

## 6. Components

规格对齐 `docs/references/opencodex/docs/design-system/components.md`，下列为探微执行版。

### 6.1 App shell

| 规则 | 值 / 行为 |
|------|-----------|
| 桌面结构 | `grid: sidebar \| main`，`100vh`，sidebar sticky |
| 侧栏宽 | 220px |
| 侧栏底 | 克制玻璃：`--glass-rail`（中性）+ `backdrop-filter: var(--glass-blur)`；右边框 `--border`；光晕去暖色化；不支持 blur 时降级实色 `--rail` |
| 品牌 | `.text-subtitle` + semibold；一行产品名 |
| 导航 | 纵向 flex，`gap: 4px`（ADR 0004） |
| nav 项 | padding `8px 10px`；`text-control`；muted → hover/active text |
| active | `background: accent-soft`；semibold；可选 icon 17px |
| 脚注状态 | 小 panel：badge + 一行状态值 |
| ≤1100px | 侧栏改顶区网格，不挡主内容 |
| ≤760px | 触控目标趋向 44px |

对照实现：OpenCodex `.app` / `.sidebar` / `.nav-item`。

### 6.2 Page header

| 规则 | 行为 |
|------|------|
| 形态 | **非卡片**：无全宽大 border 面板、无渐变、无重阴影 |
| 左 | title（20px）+ 一行 `.muted` 说明（`page-sub`） |
| 右 | 紧凑 status（raised + border）+ actions |
| eyebrow | 删除或降为 caption 普通句，禁止 uppercase tracking |

对照：OpenCodex `.page-head` / `.page-sub`。

### 6.3 Buttons

| 变体 | Class | 样式要点 |
|------|-------|----------|
| Primary | `.btn.btn-primary` | accent 底、accent-ink 字、pill |
| Ghost | `.btn.btn-ghost` | border + bg/surface |
| Danger | `.btn.btn-danger` | red 字/边，soft hover |
| Small | `.btn.btn-sm` | 更小 padding，label 字号 |
| Icon | `.btn-icon` | 28×28，需 aria-label |

- 默认 `text-control` + `weight-medium`。  
- 重要性靠变体色，不靠盲目加大。  
- disabled：`opacity: 0.55`。

对照：OpenCodex `.btn` 段。

### 6.4 Panels / cards

| Class | 行为 |
|-------|------|
| `.card` | surface + border + radius；**padding 由内容定** |
| `.panel` | 同上 + 默认 padding 14–16（OpenCodex 18，我们 denser） |
| `.panel-accent` | flat tint，无渐变 |

嵌套 ≤ 1 层。

### 6.5 Badges

| Class | 语义 |
|-------|------|
| `.badge-muted` | 中性元数据 |
| `.badge-green` | 成功 / 在线 / 完成 |
| `.badge-amber` | 警告 / 停滞 / 中风险 |
| `.badge-err` 或 red 变体 | 失败 / 高风险 |
| `.badge-accent` | 选中/强调（非状态） |

高度约 22px；`text-caption`；pill。不替代正文。

### 6.6 Tables / lists

- 表头：label + medium + muted。  
- 单元格：control。  
- 数字：`.mono` / tabular。  
- 行 hover：`--hover`。  
- 窄屏：横向滚动优先于藏列（对齐 OpenCodex）。

### 6.7 Inputs

- placeholder = faint；值 = text；错误 = red。  
- focus：border 加强 + `box-shadow: 0 0 0 3px accent-soft`。  

### 6.8 Notice

- `.notice-ok` / `.notice-err` / `.notice-warn`：多行状态，带图标更佳。  
- 用于上传失败、任务失败、连接异常。

### 6.9 Icons

- outline 一致；sm/md/lg = 14/16/20。  
- active = text，idle = faint。  
- 禁止 emoji 图标。  
- 一期可手写导航 SVG；不必上 Phosphor/Lucide 依赖。

### 6.10 Segmented（样本源 / 筛选）

对齐 OpenCodex segmented filters：

- `role="group"`；按钮 `aria-pressed`。  
- pill 相邻；窄屏整组换行，不藏选项。  
- 探微：workspace 源切换、archive 筛选优先用此语法。

---

## 7. 页面级（结构可暂不变）

| 页 | 文件覆盖 | 一句话 |
|----|----------|--------|
| theater | `pages/theater.md` | 多栏工作区；拓扑 monochrome；状态条扁 |
| overview | `pages/overview.md` | 去 hero 光晕；指标密铺 |
| workspace | `pages/workspace.md` | 左源右进度；进度条 accent |
| archive | `pages/archive.md` | master-detail；筛选扁 |

OpenCodex **无** theater/case 对等页；密度可看 Dashboard 表+stat，工作区宽度可看 provider workspace「rail + detail」思想（不搬业务行）。

---

## 8. 贡献纪律（改编自 OpenCodex contributing）

### 8.1 新 UI 之前

1. 是否已有 `.btn` / `.panel` / `.badge` / PageHeader 能覆盖？  
2. 能否只用现有 token 表达？  
3. 新 token 是否至少两处复用？是则写入 MASTER 并改 `index.css`。  

### 8.2 禁止

- TSX 数字 `fontSize` / `fontWeight` / `lineHeight` / `letterSpacing`（算法除外）  
- 页面级角色 hex/rgb  
- 绕过 token 的 `borderRadius: 999` 等散落魔法数  
- 单页专用 font-family  
- 复制一套与全局 primitive 重复的按钮/面板  
- 仅有 hover、无 focus-visible 的控件  

### 8.3 验证（实施 Phase 4）

```text
rg -n "f3eee7|7c6146|150 133 108|366d64|fbfcf8" services/console/frontend/src
rg -n "fontSize:\s*[0-9]|fontWeight:\s*[0-9]" services/console/frontend/src --glob "*.tsx"
rg -n "letter-spacing:\s*0\.1" services/console/frontend/src --glob "*.css"
cd services/console/frontend && npm test && npm run build
```

### 8.4 交付清单

- [ ] 正文对比度 ≥ 4.5:1（light/dark）  
- [ ] 可点击 `cursor: pointer`  
- [ ] hover / active / focus-visible / disabled  
- [ ] 状态不只靠颜色  
- [ ] `prefers-reduced-motion`  
- [ ] 760 / 1100 / 1280 无横向误溢出  
- [ ] 无 emoji 图标  
- [ ] 与 MASTER token 一致  

---

## 9. 明确否决（ui-ux-pro-max 等）

| 建议 | 决定 |
|------|------|
| 蓝 `#2563EB` 作主 CTA | 否 → monochrome accent |
| Fira + Google Fonts | 否 → 系统栈 |
| Exaggerated Minimalism / 超大字 | 否 → dense ops |
| Landing Hero / conversion | 否 → 应用壳 |
| GSAP scroll reveal | 否 |
| 厚阴影 + hover 抬起 | 否 |
| 玻璃拟态作为默认壳 | 暖色玻璃否；**中性单色克制玻璃采纳**（仅 sidebar + body::before 光晕，去暖色化，带 reduced-transparency / @supports 降级） |

---

## 10. 文档维护

| 变更 | 同步 |
|------|------|
| 改 token 数值 | MASTER + `index.css` 同 PR |
| 改组件视觉角色 | MASTER §6 + 必要时重构方案 §5/§6 |
| 改页面信息架构 | `pages/*.md` + 重构方案（若超视觉） |
| 上游 OpenCodex 大改 | 人工 diff `foundations`/`styles.css`，决定是否采纳 |

**代码已实施**：以 `index.css` 为运行时真源，本文为契约说明。
