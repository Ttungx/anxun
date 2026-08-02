# 探微 Console 前端深层重构方案

> **状态**：**已实施**（一期 Phase 0–5 完成，2026-08-01）  
> **日期**：2026-07-31（修订：细化 OpenCodex 对照）；2026-08-01（实施完成）  
> **范围**：`services/console/frontend`  
> **视觉真源**：[design-system/tanwei-console/MASTER.md](../../design-system/tanwei-console/MASTER.md)  
> **页面覆盖**：`design-system/tanwei-console/pages/*.md`  
> **贡献纪律**：[design-system/tanwei-console/contributing.md](../../design-system/tanwei-console/contributing.md)  
> **只读参考根目录**：[`docs/references/opencodex/`](../references/opencodex/)（**禁止**拷入运行时依赖或构建产物）

本文是可执行的重构说明书。一期（Phase 0–5）已实施完成；Phase 6（结构深化）留二期。

---

## 目录

1. [决策摘要](#0-决策摘要)
2. [问题与目标](#1-问题与目标)
3. [参考体系（OpenCodex 详表）](#2-参考体系opencodex-详表) ← **实施时必读**
4. [探微 vs OpenCodex 对照](#3-探微-vs-opencodex-对照)
5. [目标架构](#4-目标架构)
6. [视觉与组件规格](#5-视觉与组件规格)
7. [文件级改造清单](#6-文件级改造清单)
8. [实施阶段](#7-实施阶段)
9. [开发效率与纪律](#8-开发效率与纪律)
10. [风险、验证、开放问题](#9-风险验证开放问题)

---

## 0. 决策摘要

| 决策 | 选择 | 依据 |
|------|------|------|
| 产品形态 | 安全运营 / 异常检测台 | `docs/product/positioning.md` |
| 视觉目标 | 从「米色演示/编辑排版」→「单色高密度运营台」 | 日用值守，非答辩展示 |
| 主参考 | **OpenCodex GUI 设计系统与实现** | 同栈 React+Vite+原生 CSS；单色 ops 语法成熟 |
| 辅参考 | ui-ux-pro-max 密度旋钮 + a11y 清单 | 仅采纳 density/motion/variance；否决蓝 CTA/Fira/落地页 |
| 重构深度 | **深层视觉 + 前端结构收敛** | API / view-model / 检测语义一期不动 |
| 技术栈 | 继续 React 18 + Vite + CSS Modules | 对齐 OpenCodex ADR 0005：不引 Tailwind/CSS-in-JS/组件库 |
| 迁移策略 | Token 兼容别名 → Shell → primitive → 逐页 | 少改 TSX，可分 PR |
| 主题 | light/dark **token 同期**；切换 UI 二期 | 对齐 OpenCodex `light-dark()` + `data-theme` |
| 玻璃 | **克制玻璃**：中性单色光晕 + sidebar backdrop-filter；暖色玻璃否决 | 用户决策；OpenCodex 玻璃体系去暖色化采纳 |
| 死代码 | SolutionOverview（无引用）删除 | neat-freak；消除冲突设计语言 |
| 语义色 | high=red / medium=amber / low=green，全站统一 | 用户决策；严格对齐 OpenCodex |
| 不做 | 改后端契约、重写业务、fork OpenCodex 进构建 | 边界清晰 |

**一句话**：把 OpenCodex 的 **token 纪律、壳层语法、primitive 配方** 迁到探微；**不**迁其 Provider/代理业务页，**不**搬玻璃装饰与韩文/OpenAI 字体栈。

---

## 1. 问题与目标

### 1.1 现状诊断（探微）

| 类别 | 现状 | 为何不行 |
|------|------|----------|
| 色板 | `#f3eee7` 暖米色、棕 accent `#7c6146` | 像纸质演示，不像安全运营台 |
| 几何 | `--console-panel-radius: 28px`、panel-pad 30px | 卡片过大，一屏信息少 |
| 字号 | 页头 `2.35rem`、区块 26–32px、`letter-spacing: 0.12em` uppercase | 营销体；与 ops 扫描冲突 |
| Token | `--ink-*` / `--surface-*` / `--bg-*` / `--text-*` 多套并存 | 改色漏改；无 light/dark |
| 装饰 | radial/linear 暖色光晕、重 `box-shadow` | OpenCodex 明确反对功能面板渐变洗（`FE-GRADIENT-02` 同类纪律） |
| Primitive | 按钮/徽章/面板在各 module 复制 | 风格漂移 |
| 领域色 | 拓扑青绿、流程棕金、聊天墨绿 | 与 monochrome + 语义状态色冲突 |
| 结构 | `App.tsx` 巨石状态 | 视觉改时易误伤；拆分放二期 |

### 1.2 目标体验

面向校园/园区安全值守：

| 目标 | 可观察表现 |
|------|------------|
| 打开即用 | 侧栏当前项清晰；页头一行说明 + 状态 |
| 可扫描 | 指标/列表/时间线对齐；同角色同字号 |
| 可重复操作 | pill 主按钮、ghost 次按钮；hover/focus/disabled 齐全 |
| 可信 | 无营销光晕；绿/琥珀/红只表状态；主操作 monochrome |

### 1.3 成功标准（可验收）

1. 视觉符合 MASTER：单色基调、dense 间距、无米色/28px 营销圆角  
2. 同角色组件全站一致（btn / panel / badge / page-head）  
3. 四页功能与现有 vitest **不回归**  
4. `npm test` + `npm run build` 绿；完成声明前 `.\scripts\test.ps1`  
5. **零**新增运行时 UI 依赖  
6. `src/**/*.{css,tsx}` 无新的页面级 hex/rgb 角色色（算法尺寸除外）  
7. 新 UI 贡献遵守「先搜 primitive / 只用 token」（对齐 OpenCodex contributing）  

---

## 2. 参考体系（OpenCodex 详表）

### 2.1 参考根与原则

| 项 | 说明 |
|----|------|
| 本地克隆 | `docs/references/opencodex/` |
| 上游 | https://github.com/lidge-jun/opencodex |
| 使用方式 | **只读对照**；允许人工摘抄 token 名、class 配方、交互规则进探微文档与 CSS |
| 禁止 | `import` 其包、拷 `gui/dist`、拷业务 page、把其 `bun` 工具链当探微默认 |
| 版本意识 | 参考以当前克隆为准；上游演进不自动同步，需要时人工 diff 关键文件 |

**参考优先级（冲突时）**

1. 探微产品约束（`AGENTS.md`、数据边界、中文运营场景）  
2. 本方案 + MASTER 已写死的适配结论  
3. OpenCodex **design-system 文档 + ADR**  
4. OpenCodex **`gui/src/styles.css` / `ui.tsx` 实现**  
5. ui-ux-pro-max / 其他社区范例  

### 2.2 必读路径地图（实施前打开）

| 优先级 | OpenCodex 路径 | 读什么 | 探微如何用 |
|--------|----------------|--------|------------|
| P0 | `docs/design-system/README.md` | 六条原则、源结构 | 写入 MASTER 原则 |
| P0 | `docs/design-system/foundations.md` | 色/字/间距/圆角/动效表 | **数值默认对齐**，字体栈改中文系统 |
| P0 | `docs/design-system/components.md` | shell、btn、input、card、tbl、badge、toggle、响应式 | 组件规格与 class 命名参考 |
| P0 | `docs/design-system/contributing.md` | 禁止 inline 字号色值、复用 primitive、验证 checklist | 探微贡献纪律与 grep 门禁 |
| P0 | `docs/adr/0005-gui-design-token-system.md` | 为何原生 CSS token、拒 Tailwind/远程字体 | 技术选型 ADR 级理由 |
| P0 | `docs/adr/0004-gui-toggle-contrast-and-nav-spacing.md` | 侧栏 nav `gap: 4px`；toggle 暗色对比 | shell 导航间距、开关态 |
| P0 | `gui/src/styles.css`（`:root` + shell + btn/card/panel/badge/tbl/input/page-head） | **运行时真源** | 实施时对照抄 token 与 class 结构 |
| P1 | `gui/src/ui.tsx` | Switch / Select / Notice / EmptyState | 二期可仿；一期用 CSS class 即可 |
| P1 | `gui/src/icons.tsx` | outline 图标族、尺寸 | 一期手写 4 个 nav SVG 即可 |
| P1 | `gui/src/App.tsx` | theme `data-theme`、侧栏结构、nav active | shell 交互骨架 |
| P1 | `gui/src/pages/Dashboard.tsx` + `dashboard-overview-*.tsx` | 指标卡 + 表 + 密铺 | Overview 密度参考 |
| P1 | `assets/dashboard.png` | 暗色运营台观感 | 视觉验收对照 |
| P2 | `structure/07_design-methodology.md` | design-first、六 dials | 新表面先定 mood/density 再写功能 |
| P2 | `structure/05_gui-and-management-api.md` | GUI 服务边界（了解即可） | **不**迁鉴权模型 |
| P2 | `gui/AGENTS.md` | a11y、少依赖、验证命令 | 对齐「不引多余依赖」 |
| P3 | `gui/src/styles/*-workspace.css` 等 | Provider/Models 工作区 | **默认不参考**（领域不同） |
| P3 | `docs-site/` | 营销文档站 | **不参考** |
| — | `src/` 代理运行时、adapters | 后端 | **完全无关** |

### 2.3 明确「参考什么 / 不参考什么」

#### A. 必须参考（Adopt）

| 主题 | OpenCodex 具体内容 | 探微落点 |
|------|-------------------|----------|
| 产品语法 | 文件头注释：*Infra console in the OpenAI product grammar: white/near-black monochrome, pill buttons, hairline borders, flat surfaces, mono for machine ids* | MASTER 基调句；全站执行 |
| 角色 token | `--bg/--rail/--surface/--raised/--text/--muted/--faint` | `index.css` 同名优先 |
| 单色主操作 | `--accent` light=`#0d0d0d` dark=`#ececec`；`--accent-ink` 反色 | 主按钮、焦点环家族 |
| 状态色 | `--green/--amber/--red` + `*-soft` | 进度、风险、在线点 |
| 信息蓝（克制） | `--blue/--blue-soft` 仅「有新东西」类提示 | 拓扑 active 可选；**不作主 CTA** |
| light-dark | `:root { color-scheme }` + `light-dark()` + `[data-theme]` | 一期 token 写全；切换 UI 二期 |
| 字号角色 | micro→display 八档 + `.text-*` 工具类 | 全局 class；禁页面随意 px |
| 字重/行高 | 400/500/600/700；tight/ui/body/relaxed | 同左 |
| Mono 边界 | 仅 model id / url / 版本 / 计数 / 代码 | 任务 ID、edge id、时间戳、pcap 名 |
| 间距 | 4px 网格 `--space-*` | 同名；dense 运营台 |
| 圆角 | 2xs→pill；面板 12、控件 pill | 废除探微 28px |
| 控件高 | 28/34/40/44 | 按钮与触控 |
| 动效 | 120ms / 180ms；`prefers-reduced-motion` | 全局 |
| Shell | `grid 232px 1fr`；`.nav-item` 8×10 padding；nav `gap: 4px` | 探微侧栏约 220px 可微调 |
| 页头 | `.page-head` + `.page-sub`：title 20px + muted 说明，**非大卡片** | 替换当前 PageHeader 卡片英雄 |
| 按钮 | `.btn` / `.btn-primary` / `.btn-ghost` / `.btn-danger` / `.btn-sm` / `.btn-icon` | 全局 class 首选名 |
| 面板 | `.card` 仅边框背景；`.panel` 含 padding；嵌套≤1 | 同纪律 |
| 面板强调 | `.panel-accent` 用 `color-mix` 扁 tint，**禁止渐变洗** | 选中源、active 行 |
| 徽章 | `.badge-green/amber/muted` | 状态与元数据 |
| 表 | `.tbl` / `.tbl-wrap`；数字 `.num` mono | 归档列表、provider 表类密度 |
| 输入 | `.input` focus = border + accent-soft ring | 上传/对话/筛选 |
| Notice | `.notice-ok/err/warn` | 错误条、成功提示 |
| 贡献纪律 | 禁 TSX 数字 fontSize；禁页面 hex；先搜再造 | 探微 contributing 段 |
| 验证 grep | contributing 中的 rg 命令模式 | Phase 4 门禁 |
| 技术否决 | ADR 0005：拒 CSS-in-JS、utility framework、远程字体 | 写死 |

#### B. 适配后参考（Adapt）

| 主题 | OpenCodex | 探微适配 |
|------|-----------|----------|
| 字体栈 | OpenAI Sans + Pretendard + 韩文 fallback | **系统中文栈**（Segoe UI / PingFang SC / Microsoft YaHei）；仍 **无 CDN** |
| 侧栏宽 | 232px | **220px**（更 dense；窄屏 188–200） |
| 主区 max-width | 部分页 `main-inner` 980px | 运营台 **全宽**（theater/workspace 需要）；overview 可读宽可选 |
| 玻璃 rail | `backdrop-filter` + ambient `body::before` 色斑 | **克制采纳**：保留 backdrop-filter + 光晕结构，但光晕去暖色化为中性单色；带 reduced-transparency / @supports 降级 |
| 侧栏背景 | glass 半透明（暖色斑） | 克制玻璃（中性单色光晕） |
| i18n | 全 key、多语言、`lint:i18n` | 一期 **保持中文硬编码**；纪律可二期 |
| hash 路由 | `app-routing` / `use-app-route-state` | 一期内存 section；二期可仿 hash |
| 图标库 | 完整 `icons.tsx` | 一期 4 个 nav outline 即可 |
| workspace shell | provider rail 240–280 + detail | 用于 **workspace 左栏 / archive 列表** 的宽度语法，不搬 provider 行语法 |
| Segmented control | Usage 筛选 pill 组 + `aria-pressed` | 样本源切换、归档筛选可仿 |
| EmptyState | `ui.tsx` | 空归档、无任务时二期 |

#### C. 明确不参考（Reject）

| 主题 | 原因 |
|------|------|
| Providers / Models / Combos / Subagents / CodexAuth / Claude / Grok 页 | 代理管理领域，与检测/案件无关 |
| `styles-*-workspace.css` 业务布局细节 | 同上；只借「rail+detail」思想 |
| OAuth / API key 脱敏 UI 细则 | 探微无对等模型；案件脱敏另有契约 |
| Management API 鉴权三凭证 | 探微 console backend 已有边界 |
| docs-site / 营销 landing | 与应用壳相反 |
| OpenCodex 运行时 `src/adapters` 等 | 非前端视觉 |
| 把 OpenCodex 整仓当 monorepo 子包 | 维护与安全边界污染 |

### 2.4 推荐对照阅读顺序（实施者 60–90 分钟）

1. `docs/design-system/README.md` + `foundations.md` + `components.md`（概念）  
2. `docs/adr/0005` + `0004`（决策）  
3. `gui/src/styles.css`：`:root`（约 1–150 行）→ shell/nav → `.page-head` → `.btn` → `.card/.panel` → `.badge` → `.tbl` → `.input`  
4. `assets/dashboard.png` 目视  
5. 回到本方案 §3、§6 勾文件  

### 2.5 辅参考（非 OpenCodex）

| 来源 | 采纳 | 否决 |
|------|------|------|
| ui-ux-pro-max design dials | density 9 / motion 2 / variance 3；a11y checklist | 蓝 accent、Fira+Google Fonts、Exaggerated Minimalism、GSAP、落地页 Hero |
| Linear / Vercel Dashboard | 列表密度、导航克制（目视） | 不引入其栈 |
| Grafana / SOC 台 | 多栏与状态密度（目视） | 不引入其栈 |

---

## 3. 探微 vs OpenCodex 对照

### 3.1 产品与信息架构

| 维度 | OpenCodex | 探微（保持） |
|------|-----------|--------------|
| 用户 | 本地代理运维者 | 校园/园区安全值守 |
| 主导航 | Dashboard, Providers, Models, … | **theater / overview / workspace / archive** |
| 核心对象 | provider、model、usage、log | edge、task、case、report、topology |
| 主路径 | 配 provider → 看状态 | 看态势 → 提交检测 → 归档复核 |

**结论**：视觉语言可对齐；**导航与领域组件自研**，只借用壳与 primitive。

### 3.2 技术栈对照

| 项 | OpenCodex GUI | 探微 Console | 策略 |
|----|---------------|--------------|------|
| 框架 | React 19 + Vite | React 18 + Vite | 保持 18；模式可抄 |
| 样式 | 全局 `styles.css` 为主 | CSS Modules 为主 | **token+全局 primitive 进 `index.css`**；layout 仍 module |
| 包管理 | bun | npm | 保持 npm |
| 测试 | bun test | vitest + RTL | 保持 vitest |
| i18n | 强制 | 无 | 一期不动 |
| 路由 | hash | 内存 state | 一期不动 |

### 3.3 视觉语言对照（目标态 = OpenCodex 侧）

| 角色 | 探微现状（问题） | 目标（对齐 OpenCodex） |
|------|------------------|------------------------|
| 背景 | 暖米色渐变 | `--bg` 白/近黑 |
| 侧栏 | `#ece6de` | `--rail` |
| 主操作 | 棕 `#7c6146` | monochrome `--accent` |
| 面板圆角 | 28px | 12px |
| 页标题 | ~2.35rem 卡片英雄 | 20px 平页头 |
| 阴影 | 大 panel shadow | 内容区无重阴影；浮层才 shadow |
| 状态 | 散落 hex | green/amber/red token |

### 3.4 组件映射（OpenCodex class → 探微）

| OpenCodex | 探微现状近似 | 目标 |
|-----------|--------------|------|
| `.app` + `.sidebar` + `.main` | `.shell` / `.sidebar` / `.mainColumn` | 保留 BEM module 名或逐步靠拢；**视觉对齐** |
| `.nav-item` / `.active` | `.navItem` / `.navItemActive` | 密度与 active 语法对齐 |
| `.page-head` / `.page-sub` | `PageHeader` 大卡片 | 去卡片，对齐 page-head |
| `.btn-primary` 等 | `.primaryAction` / 各页自建 | 收敛到全局 `.btn*` 或统一 module |
| `.panel` / `.card` | `.panel` / 各页 hero | 去渐变；padding 14–18 |
| `.badge-*` | `.sidebarBadge` 等 | 语义变体齐全 |
| `.tbl` | 归档列表自定义 | 表/列表行 hover 对齐 |
| `.input` | file/textarea 分散 | focus ring 统一 |
| `.notice-*` | `.errorText` 等 | 可升级为 notice |
| `Switch` | checkbox 广播等 | 二期 |

### 3.5 探微领域组件（OpenCodex 无对等，自研视觉规则）

| 探微组件 | 视觉规则来源 |
|----------|--------------|
| TheaterTopology | MASTER + monochrome stroke；严重度 token |
| TheaterTimeline | tbl 行语法 + raised 表头 |
| TheaterChatPanel | panel + 消息 card；assistant 左边线 `--text` |
| TheaterStatusBar | 扁 bar = surface + border；点 = green |
| WorkflowProgressPanel | summary 四卡；进度 fill=`--accent`；态 soft 底 |
| Case* 复核面板 | panel + badge；不动业务字段 |
| Upload / Demo 库 | segmented / list row 对齐 |

---

## 4. 目标架构

### 4.1 目录职责

```text
services/console/frontend/src/
  index.css                 【重建】token 真源 + 全局 primitive + reset
  App.tsx                   一期少动；二期拆 hooks
  App.module.css            shell / 通用布局
  pages/                    四页拼装 + 页级 grid
  sections/                 总览/归档业务块
  components/               领域组件
  components/theater/       态势子面
  components/workflow-progress/
  api/  lib/  types/        【一期冻结业务逻辑】
  main.tsx
```

设计文档（非运行时）：

```text
design-system/tanwei-console/MASTER.md     视觉真源
design-system/tanwei-console/pages/*.md    页覆盖
docs/architecture/console-frontend-refactor.md  本方案
docs/references/opencodex/                 只读参考
```

### 4.2 样式架构（对齐 OpenCodex ADR 0005）

```text
index.css
  ├── semantic color (light-dark)
  ├── spacing / radius / motion / type
  ├── legacy aliases (--ink-strong → --text …)
  ├── typography utilities (.text-label …)
  └── primitives (.btn, .panel, .badge, .notice …)

*.module.css
  └── 仅：grid、顺序、领域特例（拓扑 SVG）
       颜色/字号/圆角 → var(--token) 或全局 class
```

**禁止**（对齐 OpenCodex contributing）：

- TSX 中数字 `fontSize` / `fontWeight` / `lineHeight` / `letterSpacing`（算法布局除外）  
- 页面组件直接写角色 hex/rgb  
- 为单页发明新 font-family  
- 复制一套与 `.btn/.panel/.badge` 重复的组件而不复用  

**允许例外**：虚拟列表行高、SVG viewBox、拓扑坐标等算法值。

### 4.3 状态与路由（分期）

| 层级 | 一期 | 二期 |
|------|------|------|
| 视觉 token / shell / 四页皮肤 | ✅ | 微调 |
| 全局 primitive class | ✅ | 抽 `components/ui` 若需要 |
| `App.tsx` 拆 hooks | ❌ | ✅ |
| hash 深链 | ❌ | 可参考 OpenCodex routing |
| dark 切换控件 | token only | UI 参考 OpenCodex theme cycle |
| i18n | ❌ | 可选 |

**一期铁律：能只改 CSS 就不改 TSX；改 TSX 仅限 className / 页头结构微调。**

### 4.4 与仓库硬约束

- Windows 开发；验证 `.\scripts\test.ps1`  
- 不改 edge/central 契约；不传 raw pcap 到 central  
- console 不直连模型服务  
- 前端不加 torch 等重依赖  

---

## 5. 视觉与组件规格

完整数值表见 **MASTER.md**（与 OpenCodex `foundations.md` 对齐）。此处只列实施时不可破的约束：

1. `index.css` 为视觉数值唯一真源；改 token 必须同步 MASTER  
2. 主操作 monochrome；状态仅 green/amber/red（+ soft）  
3. 页标题 role = title（20px）；禁止再引入 2rem+ 营销标题  
4. 面板 radius ≤ 12px；内容区无大阴影  
5. 禁止暖色 radial/linear 装饰渐变；选中态用 flat `color-mix` / accent-soft  
6. 拓扑/聊天/进度的硬编码色全部退回 token  
7. focus-visible 使用 accent-ring 家族；状态不只靠颜色  

OpenCodex 关键实现锚点（抄配方时打开）：

| 配方 | 约略位置（`gui/src/styles.css`） |
|------|----------------------------------|
| `:root` tokens | 文件头部 `:root { … }` |
| shell / nav | `.app` / `.sidebar` / `.nav-item` |
| page-head | `.page-head` / `.page-sub` |
| buttons | `.btn` 段 |
| card/panel | `.card` / `.panel` / `.panel-accent` |
| badge | `.badge` 段 |
| table | `.tbl` 段 |
| input | `.input` 段 |
| notice | `.notice` 段 |

---

## 6. 文件级改造清单

### 6.1 探微源文件清单与动作

#### 地基

| 文件 | 动作 | OpenCodex 对照 |
|------|------|----------------|
| `index.css` | **重写** token + 别名 + primitive + reduced-motion | `styles.css` `:root` + utilities |
| `App.module.css` | shell/nav/btn/panel 去装饰加密 | shell + btn + panel |
| `App.tsx` | 一期尽量不动 | — |
| `main.tsx` | 不动 | — |

#### Shell 组件

| 文件 | 动作 | 对照 |
|------|------|------|
| `components/SidebarNav.tsx` | CSS 优先；可选 icon | `.nav-item` |
| `components/PageHeader.tsx` + `.module.css` | **去卡片英雄** | `.page-head` |
| `components/Topbar.tsx` | 若仍挂载则对齐 | — |

#### 页面

| 文件 | 动作 |
|------|------|
| `pages/OverviewPage.tsx` + `.module.css` | 去 hero 光晕；指标扁平 |
| `pages/WorkspacePage.tsx` + `.module.css` | 源切换/按钮 token |
| `pages/ArchivePage.tsx` + `.module.css` | master-detail densify |
| `pages/TheaterPage.tsx` + `.module.css` | 多栏 gap；子组件吃 token |

#### 领域 CSS（硬编码清理优先）

| 文件 | 清什么 | 目标 |
|------|--------|------|
| `theater/TheaterTopology.module.css` | `#366d64` 等 | stroke text/faint；严重度 token |
| `theater/TheaterChatPanel.module.css` | 绿纸底 | surface/raised |
| `theater/TheaterStatusBar.module.css` | 奶油/旧绿 | surface + green 点 |
| `theater/TheaterTimeline.module.css` | `#fbfcf8` | raised/surface |
| `workflow-progress/WorkflowProgressPanel.module.css` | 棕金条 | accent fill；态 soft |
| `sections/NetworkPostureSection.module.css` | 风险 hex | token |
| `sections/OverviewSections.module.css` | 奶油底/旧徽章 | token |
| `pages/OverviewPage.module.css` | hero 渐变 | panel 平 |
| `SolutionOverview.module.css` | 32px 标题/光晕 | title 级 |
| `DemoSampleLibrary.module.css` / `UploadWorkspace.module.css` / `ResultArchive.module.css` | 旧主色渐变 | accent |

#### 业务 TS（一期冻结）

`api/*`、`types/*`、`lib/view-models*`、`lib/case-*`、`lib/taskSession*`、`workflowProgress.ts`（逻辑）、各 `*Panel.tsx` 业务 props——**不改行为**；仅当需要换 className 时碰 TSX。

### 6.2 建议新增（文档/门禁，非必须先写代码）

| 项 | 说明 |
|----|------|
| `design-system/.../contributing.md` | 可从 OpenCodex contributing 改编探微版（实施 Phase 4 前补） |
| 测试或 script：`rg` 禁暖色 hex | 对齐 OpenCodex 验证 rg |

### 6.3 全局 primitive 推荐 class 名（与 OpenCodex 同名，降低对照成本）

```text
.btn .btn-primary .btn-ghost .btn-danger .btn-sm
.panel .card .panel-accent
.badge .badge-green .badge-amber .badge-muted .badge-err
.notice .notice-ok .notice-err .notice-warn
.text-label .text-control .text-body .text-title .muted .mono
```

探微现有 `.primaryAction` 可在 Phase 2–3 **双挂** class（`primaryAction btn btn-primary`）再删旧样式，降低一次改爆风险。

---

## 7. 实施阶段

原则：每阶段可合并、可测；对照 OpenCodex 文件做完再进下一阶段。

### Phase 0 — 文档与基线（当前）

- [x] 本方案（含 OpenCodex 详表）  
- [x] MASTER + pages  
- [x] 实施前：前端 `npm test` 基线（25 文件 / 141 测试全绿）；玻璃决策同步文档  

### Phase 1 — Token 地基（0.5–1 日）

**对照**：OpenCodex `foundations.md` + `styles.css` `:root`

1. [x] 重写 `index.css`：完整 token、`light-dark`、旧变量别名  
2. [x] 收紧 `--console-*` 布局常量  
3. [x] 加入 `.text-*` / `.muted` / `.mono`  
4. [x] `npm test` 全绿  

**出口**：色温离开米色；大标题/大圆角常量已降。✅

### Phase 2 — Shell + PageHeader（0.5 日）

**对照**：`.sidebar` / `.nav-item` / `.page-head` / `.btn`；ADR 0004 gap

1. [x] `App.module.css` shell（暖渐变/营销 eyebrow/translateY 全清）  
2. [x] PageHeader 去卡片英雄 → page-head  
3. [x] 全局 primitive class 落地（btn/panel/card/badge/tbl/input/notice/dot/segmented）  
4. [x] Sidebar 密度（gap 4px + accent-soft active + 克制玻璃）  

**出口**：第一眼是运营台壳。✅

### Phase 3 — 四页与领域皮肤（1–2 日）

顺序：**Overview → Workspace → Archive → Theater**（硬编码最多的 theater 最后）。

每页：

1. [x] 去 gradient/shadow/uppercase tracking  
2. [x] 状态色 → token（high=red / medium=amber / low=green 全站统一）  
3. [x] 按钮/徽章 → primitive  
4. [x] 该页相关 vitest  

**对照**：Dashboard 密度（Overview）；workspace rail 思想（Workspace/Archive）；自研 theater 规则（MASTER pages/theater）。

**出口**：四页无暖色硬编码；状态语义一致。✅

### Phase 4 — 收敛与门禁（0.5–1 日）

**对照**：OpenCodex contributing 验证段

- [x] 删除死代码 SolutionOverview（ts + module.css + test）  
- [x] rg 门禁：暖色/营销装饰/大圆角/TSX 内联样式全清零  
- [x] 独立 contributing.md 文档  
- [x] `npm test` + `npm run build` 双绿  

全仓完成声明：`.\scripts\test.ps1`（注：根级 `test_container_slimming_contracts` 失败为会话前 docker-compose.yml adapter 配置变更导致，与前端重构无关）

### Phase 5 — 全量验证与文档收口（0.5 日）

- [x] 前端 vitest 24 文件 / 140 测试全绿  
- [x] 前端 build 成功（82 模块）  
- [x] MASTER + refactor 状态更新为「已实施」  
- [x] 方案挂入 `docs/architecture/overview.md` 索引  
- [ ] git 提交（待用户确认时机）  

### Phase 6 — 结构深化（二期，可选）

- 拆 `App.tsx` hooks  
- hash 路由（可看 OpenCodex `app-routing.ts` 思想）  
- theme 切换 UI（可看 OpenCodex `cycleTheme`）  
- `ui.tsx` 级 Select/Switch  
- 虚拟列表  

---

## 8. 开发效率与纪律

| 策略 | 做法 | 来自 |
|------|------|------|
| 别名迁移 | 旧 CSS 变量 → 新 token | 降低 module 爆破 |
| 同名 primitive | `.btn` 等与 OpenCodex 同名 | 对照成本↓ |
| 少动 TSX | 优先 CSS；保留 testid/文案 | 测稳 |
| 双挂 class | 旧 module + 新全局并存再删 | 渐进 |
| 分 PR | Phase 1–2 先合 | 易审 |
| 参考只读 | 不进 node_modules/构建 | 边界 |
| 先搜再造 | 已有 panel/btn 禁止再发明 | OpenCodex contributing |
| 范围冻结 | 不借机改检测文案/API | AGENTS |

### 工作量

| 阶段 | 人日 |
|------|------|
| Phase 1–2 | ~1 |
| Phase 3 | 1–2 |
| Phase 4 | 0.5–1 |
| **一期** | **~2.5–4** |
| Phase 5 | 另计 |

---

## 9. 风险、验证、开放问题

### 9.1 风险

| 风险 | 缓解 |
|------|------|
| 别名掩盖硬编码 | Phase 4 rg 暖色/旧绿 |
| 测试绑 DOM | 保留 testid；少改层级 |
| `light-dark()` 浏览器 | 现代浏览器；默认 light 可接受 |
| 拓扑对比度 | text/faint stroke + 文字状态 |
| 大 diff | 按 Phase 提交 |
| 文档漂移 | MASTER 真源；改 token 同步文档 |
| 误搬 OpenCodex 业务 | §2.3 C 否决表；CR 检查 |

### 9.2 验证

**自动**

```powershell
cd services/console/frontend
npm test
npm run build
# 完成后
cd ..\..\..
.\scripts\test.ps1
```

**手工**

| 项 | 方法 |
|----|------|
| 导航 | 四 section 切换 |
| 工作台 | demo/上传 → 进度色可读 |
| 归档 | 列表+详情+复核入口 |
| 态势 | 拓扑/时间线/对话 |
| a11y | Tab 焦点；760/1100 布局 |
| 视觉 | 对照 `opencodex/assets/dashboard.png` 气质 + MASTER 清单 |

**视觉验收清单**

- [ ] 无米色底、无 28px 营销圆角  
- [ ] 主按钮 monochrome pill  
- [ ] 状态仅绿/琥珀/红  
- [ ] 页标题 ≤ title(20px) 量级  
- [ ] 面板平表面  
- [ ] 侧栏 active 可分离（gap 4px 级）  
- [ ] 无新页面级角色 hex  

### 9.3 开放问题（默认）

| 问题 | 默认 |
|------|------|
| 一期 dark 切换 UI？ | 否；token 预留 |
| lucide 依赖？ | 否 |
| 改中英文案？ | 否 |
| hash 路由？ | 二期 |
| 侧栏是否加 icon？ | 可选，不阻塞 |
| 品牌名 | 保留「探微」 |
| panel padding 14 vs OpenCodex 18？ | 探微 dense 用 14–16，可接受 |
| 玻璃材质？ | **已定案**：克制玻璃（中性单色光晕 + sidebar backdrop-filter），带降级 |
| 死代码 SolutionOverview？ | **已定案**：删除 |
| 语义色 low？ | **已定案**：low→green，严格对齐 OpenCodex |
| TSX 改动尺度？ | **已定案**：允许展示组件结构调整；冻结 App.tsx 业务核心 + testid/aria/data-* |

### 9.4 实施入口

批准后严格顺序：

1. Phase 1 `index.css`  
2. Phase 2 shell + PageHeader + `.btn*`  
3. Phase 3 四页 + theater/workflow  
4. Phase 4 rg 门禁 + test/build  

**未批准前不改** `services/console/frontend` 实现代码。

---

## 附录 A — OpenCodex 文档索引（克隆内）

```text
docs/references/opencodex/
  docs/design-system/
    README.md
    foundations.md
    components.md
    contributing.md
  docs/adr/
    0004-gui-toggle-contrast-and-nav-spacing.md
    0005-gui-design-token-system.md
  gui/src/styles.css          ← 运行时视觉真源
  gui/src/ui.tsx
  gui/src/icons.tsx
  gui/src/App.tsx
  gui/src/pages/Dashboard.tsx
  gui/AGENTS.md
  structure/07_design-methodology.md
  assets/dashboard.png
```

## 附录 B — 探微前端源清单（改造范围边界）

见 §6.1；测试文件 `*.test.*` 随组件断言更新，不主动扩断言样式。

## 附录 C — 相关探微文档

| 文档 | 关系 |
|------|------|
| `docs/product/positioning.md` | 产品场景 |
| `docs/architecture/overview.md` | 系统拓扑 |
| `docs/contracts/*` | **本期不改** |
| `AGENTS.md` | 硬约束 |
| `design-system/tanwei-console/MASTER.md` | 视觉真源 |
