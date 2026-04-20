# Console CPA-Inspired Mid Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor the console frontend into three clearly distinct pages with CPA-inspired layout rhythm, improved readability, and preserved existing detection/archive capabilities.

**Architecture:** Keep the existing backend API client contracts, but split the frontend into shell, page, and section layers. Move the always-on control plane content out of the shared page root, make `系统总览` the default landing page, and rebuild spacing, page headers, and section containers to match the approved CPA-inspired direction without using sticky top headers.

**Tech Stack:** React 18, TypeScript, Vite, Vitest, Testing Library, CSS Modules

---

## File Map

- `console/frontend/src/App.tsx`
  - Shell-level state coordination and page routing.
- `console/frontend/src/App.test.tsx`
  - End-to-end-ish component tests for navigation, task flow, and archive behavior.
- `console/frontend/src/App.module.css`
  - Existing global shell styles that will be slimmed down and/or delegated.
- `console/frontend/src/components/SidebarNav.tsx`
  - Primary navigation for `overview`, `workspace`, `archive`.
- `console/frontend/src/components/Topbar.tsx`
  - Current sticky page header that should be replaced or simplified.
- `console/frontend/src/components/TaskSummary.tsx`
  - Existing summary card usable in overview/workspace with page-specific wrapping.
- `console/frontend/src/components/PipelinePanel.tsx`
  - Existing task-stage panel reusable on the workspace page.
- `console/frontend/src/components/UploadWorkspace.tsx`
  - Existing upload module for the workspace page.
- `console/frontend/src/components/DemoSampleLibrary.tsx`
  - Existing demo sample picker for the workspace page.
- `console/frontend/src/components/ResultArchive.tsx`
  - Existing archive detail renderer, to be embedded in a split-layout archive page.
- `console/frontend/src/components/CaseReviewPanel.tsx`
  - Existing case review UI, to stay on the archive page only.
- `console/frontend/src/components/OverviewBand.tsx`
  - Existing overview hero that can be reduced to summary-focused content.
- `console/frontend/src/components/WorkflowChain.tsx`
  - Existing pipeline visualization usable on overview/workspace.
- `console/frontend/src/components/PageHeader.tsx`
  - New non-sticky page header component for title, summary, and page-scoped actions.
- `console/frontend/src/components/PageHeader.module.css`
  - New header styles.
- `console/frontend/src/pages/OverviewPage.tsx`
  - New default landing page with platform summary and global insight sections.
- `console/frontend/src/pages/OverviewPage.module.css`
  - Page-level section spacing and layout for overview.
- `console/frontend/src/pages/WorkspacePage.tsx`
  - New workspace page that contains task creation, progress, and result snapshot only.
- `console/frontend/src/pages/WorkspacePage.module.css`
  - Page-level section spacing and layout for workspace.
- `console/frontend/src/pages/ArchivePage.tsx`
  - New archive page with filters, list/detail layout, and case review.
- `console/frontend/src/pages/ArchivePage.module.css`
  - Page-level section spacing and split layout for archive.
- `console/frontend/src/sections/EdgeInventorySection.tsx`
  - New overview section for edge cards and latest edge inventory.
- `console/frontend/src/sections/NetworkInsightSection.tsx`
  - New overview section for network analysis summary.
- `console/frontend/src/sections/RecentActivitySection.tsx`
  - New overview section for recent task/archive summary.
- `console/frontend/src/sections/WorkspaceSnapshotSection.tsx`
  - New workspace section for compact post-run snapshot cards.
- `console/frontend/src/sections/ArchiveFilterBar.tsx`
  - New archive filter row for edge/status selectors.
- `console/frontend/src/sections/ArchiveListPanel.tsx`
  - New archive-side list panel.
- `console/frontend/src/sections/ArchiveDetailPanel.tsx`
  - New archive-side detail wrapper around `ResultArchive` and `CaseReviewPanel`.

## Task 1: Lock the New Three-Page IA With Failing Frontend Tests

**Files:**
- Modify: `console/frontend/src/App.test.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the failing test proving overview is the default landing page**

```tsx
  it('opens on 系统总览 by default and hides workspace-only controls', async () => {
    render(<App />)

    expect(await screen.findByRole('heading', { name: '系统总览' })).toBeInTheDocument()
    expect(screen.queryByText('Sample Source')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '本地上传' })).not.toBeInTheDocument()
  })
```

- [ ] **Step 2: Run the overview-default test and verify it fails first**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "opens on 系统总览 by default"
```

Expected:

```text
FAIL
```

because the current default title and visible control-plane/workspace content are still mixed together.

- [ ] **Step 3: Add the failing test proving workspace and archive pages do not share the same always-on control plane body**

```tsx
  it('renders distinct page bodies for workspace and archive', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    expect(await screen.findByRole('heading', { name: '检测工作台' })).toBeInTheDocument()
    expect(screen.getByText('Sample Source')).toBeInTheDocument()
    expect(screen.queryByText('案件复核')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))
    expect(await screen.findByRole('heading', { name: '威胁归档' })).toBeInTheDocument()
    expect(screen.queryByText('Sample Source')).not.toBeInTheDocument()
    expect(screen.getByText('案件复核')).toBeInTheDocument()
  })
```

- [ ] **Step 4: Run the new distinct-page test and verify it fails before implementation**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "renders distinct page bodies for workspace and archive"
```

Expected:

```text
FAIL
```

because `controlPlaneSection` currently remains visible regardless of selected section.

- [ ] **Step 5: Add the failing test locking the non-sticky page-header contract**

```tsx
  it('uses a non-sticky page header for the active page', async () => {
    const { container } = render(<App />)

    await screen.findByRole('heading', { name: '系统总览' })

    const header = container.querySelector('[data-testid="page-header"]')
    expect(header).toBeInTheDocument()
    expect(header).not.toHaveClass('topbar')
    expect(header).not.toHaveAttribute('data-sticky', 'true')
  })
```

- [ ] **Step 6: Run the sticky-header contract test and confirm it fails**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "uses a non-sticky page header"
```

Expected:

```text
FAIL
```

because the current implementation still uses `Topbar` as a sticky header.

- [ ] **Step 7: Commit the red tests**

```bash
rtk git add /root/anxun/console/frontend/src/App.test.tsx
rtk git commit -m "test: lock console three-page layout contract"
```

## Task 2: Extract the Shell and Replace the Sticky Header

**Files:**
- Create: `console/frontend/src/components/PageHeader.tsx`
- Create: `console/frontend/src/components/PageHeader.module.css`
- Modify: `console/frontend/src/components/SidebarNav.tsx`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/App.module.css`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the new header component with explicit non-sticky semantics**

```tsx
import styles from './PageHeader.module.css'

type PageHeaderProps = {
  eyebrow: string
  title: string
  detail: string
  statusLabel: string
  statusDetail: string
  actions?: React.ReactNode
}

export function PageHeader({
  eyebrow,
  title,
  detail,
  statusLabel,
  statusDetail,
  actions,
}: PageHeaderProps) {
  return (
    <header className={styles.header} data-testid="page-header">
      <div className={styles.copy}>
        <span className={styles.eyebrow}>{eyebrow}</span>
        <h1 className={styles.title}>{title}</h1>
        <p className={styles.detail}>{detail}</p>
      </div>
      <div className={styles.statusCard}>
        <span className={styles.statusEyebrow}>运行状态</span>
        <strong>{statusLabel}</strong>
        <span>{statusDetail}</span>
      </div>
      {actions ? <div className={styles.actions}>{actions}</div> : null}
    </header>
  )
}
```

- [ ] **Step 2: Add the header CSS that explicitly does not use sticky positioning**

```css
.header {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(220px, 0.78fr) auto;
  gap: var(--space-lg);
  align-items: start;
  padding: 28px 30px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-xl);
  background:
    linear-gradient(135deg, rgb(150 133 108 / 0.08), transparent 30%),
    var(--surface-panel);
  box-shadow: var(--shadow-panel);
}
```

- [ ] **Step 3: Run the non-sticky header test and confirm it still fails until wired into `App.tsx`**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "uses a non-sticky page header"
```

Expected:

```text
FAIL
```

because `App.tsx` still renders `Topbar`.

- [ ] **Step 4: Replace the sticky `Topbar` usage in `App.tsx` with `PageHeader` and simplify `SidebarNav`**

Wire the shell like this near the root render:

```tsx
      <div className={styles.mainColumn}>
        <PageHeader
          eyebrow={activePage.header.eyebrow}
          title={activePage.header.title}
          detail={activePage.header.detail}
          statusLabel={consoleViewModel.stateLabel}
          statusDetail={message || currentStage.label}
          actions={activePage.header.actions}
        />

        <main className={styles.content}>{activePage.body}</main>
      </div>
```

And reduce `SidebarNav` so it only renders primary navigation and status, not duplicated “mini page descriptions” that fight with the main header.

- [ ] **Step 5: Remove sticky header rules from `App.module.css`**

Delete or replace the current sticky rules:

```css
.topbar {
  position: sticky;
  top: var(--space-lg);
  z-index: 10;
}
```

and update `.mainColumn` / `.content` spacing to use section rhythm instead of a sticky offset.

- [ ] **Step 6: Run the full app test file and fix any navigation regressions**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx
```

Expected:

```text
PASS
```

after updating any assertions that still reference `Topbar` semantics.

- [ ] **Step 7: Commit the shell/header extraction**

```bash
rtk git add \
  /root/anxun/console/frontend/src/App.tsx \
  /root/anxun/console/frontend/src/App.module.css \
  /root/anxun/console/frontend/src/components/PageHeader.tsx \
  /root/anxun/console/frontend/src/components/PageHeader.module.css \
  /root/anxun/console/frontend/src/components/SidebarNav.tsx
rtk git commit -m "refactor: replace sticky console header with page header shell"
```

## Task 3: Build the New Default Overview Page

**Files:**
- Create: `console/frontend/src/pages/OverviewPage.tsx`
- Create: `console/frontend/src/pages/OverviewPage.module.css`
- Create: `console/frontend/src/sections/EdgeInventorySection.tsx`
- Create: `console/frontend/src/sections/NetworkInsightSection.tsx`
- Create: `console/frontend/src/sections/RecentActivitySection.tsx`
- Modify: `console/frontend/src/App.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the failing test that overview excludes workspace form controls while rendering global insight**

```tsx
  it('renders overview as a summary page with edge inventory and no upload form', async () => {
    render(<App />)

    expect(await screen.findByText('边缘节点列表')).toBeInTheDocument()
    expect(screen.getByText('全网综合研判')).toBeInTheDocument()
    expect(screen.queryByText('本地上传')).not.toBeInTheDocument()
    expect(screen.queryByText('演示样本')).not.toBeInTheDocument()
  })
```

- [ ] **Step 2: Run the overview-summary test and verify it fails before the page split**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "renders overview as a summary page"
```

Expected:

```text
FAIL
```

because the current root still mixes other page concerns into the shared body.

- [ ] **Step 3: Implement the dedicated overview page and section blocks**

Create `OverviewPage.tsx` with a container like:

```tsx
import styles from './OverviewPage.module.css'
import { EdgeInventorySection } from '../sections/EdgeInventorySection'
import { NetworkInsightSection } from '../sections/NetworkInsightSection'
import { RecentActivitySection } from '../sections/RecentActivitySection'
import { TaskSummary } from '../components/TaskSummary'

export function OverviewPage(props: OverviewPageProps) {
  return (
    <div className={styles.page}>
      <section className={styles.heroSection}>
        <TaskSummary
          stateLabel={props.consoleStateLabel}
          stageLabel={props.stageLabel}
          stageDetail={props.stageDetail}
          metrics={props.heroMetrics}
        />
      </section>

      <EdgeInventorySection
        edges={props.edges}
        selectedEdgeId={props.selectedEdgeId}
        onSelectEdge={props.onSelectEdge}
      />

      <NetworkInsightSection analysis={props.networkAnalysis} error={props.networkAnalysisError} />

      <RecentActivitySection
        selectedEdgeReport={props.selectedEdgeReport}
        edgeReports={props.edgeReports}
      />
    </div>
  )
}
```

- [ ] **Step 4: Add overview page spacing to match the approved CPA-inspired section rhythm**

```css
.page {
  display: grid;
  gap: var(--space-2xl);
}

.heroSection,
.sectionBlock {
  display: grid;
  gap: var(--space-lg);
  padding: 28px 30px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-xl);
  background: var(--surface-panel);
  box-shadow: var(--shadow-panel);
}
```

- [ ] **Step 5: Wire the overview page as the default `section === 'overview'` render path**

In `App.tsx`, replace the inline overview JSX with:

```tsx
  const activePage = section === 'overview'
    ? {
        header: overviewHeader,
        body: (
          <OverviewPage
            edges={edges}
            selectedEdgeId={selectedEdgeId}
            onSelectEdge={setSelectedEdgeId}
            selectedEdgeReport={selectedEdgeReport}
            edgeReports={edgeReports}
            networkAnalysis={networkAnalysis}
            networkAnalysisError={networkAnalysisError}
            consoleStateLabel={consoleViewModel.stateLabel}
            stageLabel={currentStage.label}
            stageDetail={error || message || currentStage.detail}
            heroMetrics={consoleViewModel.heroMetrics}
          />
        ),
      }
```

- [ ] **Step 6: Run the overview-focused tests and confirm they pass**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "overview"
```

Expected:

```text
PASS
```

- [ ] **Step 7: Commit the overview page split**

```bash
rtk git add \
  /root/anxun/console/frontend/src/App.tsx \
  /root/anxun/console/frontend/src/pages/OverviewPage.tsx \
  /root/anxun/console/frontend/src/pages/OverviewPage.module.css \
  /root/anxun/console/frontend/src/sections/EdgeInventorySection.tsx \
  /root/anxun/console/frontend/src/sections/NetworkInsightSection.tsx \
  /root/anxun/console/frontend/src/sections/RecentActivitySection.tsx
rtk git commit -m "feat: split console overview into dedicated summary page"
```

## Task 4: Build the Dedicated Workspace and Archive Pages

**Files:**
- Create: `console/frontend/src/pages/WorkspacePage.tsx`
- Create: `console/frontend/src/pages/WorkspacePage.module.css`
- Create: `console/frontend/src/pages/ArchivePage.tsx`
- Create: `console/frontend/src/pages/ArchivePage.module.css`
- Create: `console/frontend/src/sections/WorkspaceSnapshotSection.tsx`
- Create: `console/frontend/src/sections/ArchiveFilterBar.tsx`
- Create: `console/frontend/src/sections/ArchiveListPanel.tsx`
- Create: `console/frontend/src/sections/ArchiveDetailPanel.tsx`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/App.test.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the failing workspace-page test proving it contains task creation and not archive review**

```tsx
  it('renders the workspace page as task creation plus stage tracking', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    expect(await screen.findByText('Sample Source')).toBeInTheDocument()
    expect(screen.getByText('本地上传')).toBeInTheDocument()
    expect(screen.getByText('演示样本')).toBeInTheDocument()
    expect(screen.queryByText('案件复核')).not.toBeInTheDocument()
  })
```

- [ ] **Step 2: Add the failing archive-page test proving it uses a list/detail reading layout**

```tsx
  it('renders archive as list-plus-detail instead of a shared long control-plane page', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByRole('region', { name: '归档列表' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: '归档详情' })).toBeInTheDocument()
    expect(screen.queryByText('Sample Source')).not.toBeInTheDocument()
  })
```

- [ ] **Step 3: Run the workspace/archive tests and confirm they fail first**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "workspace page|archive as list-plus-detail"
```

Expected:

```text
FAIL
```

- [ ] **Step 4: Implement `WorkspacePage.tsx`**

```tsx
export function WorkspacePage(props: WorkspacePageProps) {
  return (
    <div className={styles.page}>
      <section className={styles.sectionBlock}>
        {/* sample source + upload/demo actions */}
      </section>

      <section className={styles.sectionBlock}>
        <PipelinePanel stage={props.stage} progress={props.progress} message={props.message} />
      </section>

      <WorkspaceSnapshotSection result={props.result} selectedEdge={props.selectedEdge} />
    </div>
  )
}
```

- [ ] **Step 5: Implement `ArchivePage.tsx` with explicit split layout**

```tsx
export function ArchivePage(props: ArchivePageProps) {
  return (
    <div className={styles.page}>
      <ArchiveFilterBar
        caseEdgeFilter={props.caseEdgeFilter}
        availableEdgeIds={props.availableEdgeIds}
        onCaseEdgeFilterChange={props.onCaseEdgeFilterChange}
      />

      <div className={styles.splitLayout}>
        <ArchiveListPanel
          reports={props.edgeReports}
          selectedReportId={props.selectedReportId}
          onSelectReport={props.onSelectReport}
          selectedCaseId={props.selectedCaseId}
          cases={props.cases}
          onSelectCase={props.onSelectCase}
        />

        <ArchiveDetailPanel
          result={props.result}
          selectedEdgeReport={props.selectedEdgeReport}
          selectedCase={props.selectedCase}
          selectedCaseSnapshot={props.selectedCaseSnapshot}
          corrections={props.corrections}
        />
      </div>
    </div>
  )
}
```

- [ ] **Step 6: Wire both pages into the `App.tsx` active-page switch and remove the old inline page bodies**

```tsx
  const activePage =
    section === 'workspace'
      ? { header: workspaceHeader, body: <WorkspacePage {...workspaceProps} /> }
      : section === 'archive'
        ? { header: archiveHeader, body: <ArchivePage {...archiveProps} /> }
        : { header: overviewHeader, body: <OverviewPage {...overviewProps} /> }
```

- [ ] **Step 7: Run the full frontend test suite and confirm the page split does not break existing capabilities**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand
```

Expected:

```text
PASS
```

- [ ] **Step 8: Commit the workspace/archive split**

```bash
rtk git add \
  /root/anxun/console/frontend/src/App.tsx \
  /root/anxun/console/frontend/src/App.test.tsx \
  /root/anxun/console/frontend/src/pages/WorkspacePage.tsx \
  /root/anxun/console/frontend/src/pages/WorkspacePage.module.css \
  /root/anxun/console/frontend/src/pages/ArchivePage.tsx \
  /root/anxun/console/frontend/src/pages/ArchivePage.module.css \
  /root/anxun/console/frontend/src/sections/WorkspaceSnapshotSection.tsx \
  /root/anxun/console/frontend/src/sections/ArchiveFilterBar.tsx \
  /root/anxun/console/frontend/src/sections/ArchiveListPanel.tsx \
  /root/anxun/console/frontend/src/sections/ArchiveDetailPanel.tsx
rtk git commit -m "feat: split console workspace and archive into dedicated pages"
```

## Task 5: Rebuild the Visual Rhythm and Reduce Density

**Files:**
- Modify: `console/frontend/src/App.module.css`
- Modify: `console/frontend/src/components/PageHeader.module.css`
- Modify: `console/frontend/src/pages/OverviewPage.module.css`
- Modify: `console/frontend/src/pages/WorkspacePage.module.css`
- Modify: `console/frontend/src/pages/ArchivePage.module.css`
- Modify: `console/frontend/src/components/SidebarNav.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the failing test for section-block grouping in the main content**

```tsx
  it('renders overview content inside distinct section blocks with readable grouping', async () => {
    const { container } = render(<App />)

    await screen.findByRole('heading', { name: '系统总览' })

    expect(container.querySelectorAll('[data-section-block="true"]').length).toBeGreaterThanOrEqual(3)
  })
```

- [ ] **Step 2: Run the section-block grouping test and verify it fails first**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand App.test.tsx -t "distinct section blocks"
```

Expected:

```text
FAIL
```

because the current markup still lacks explicit section-block semantics.

- [ ] **Step 3: Add data attributes and spacing tokens to each page-level section block**

For each major page container, wrap sections with markup like:

```tsx
<section className={styles.sectionBlock} data-section-block="true">
  <div className={styles.sectionHeader}>
    <span className={styles.sectionEyebrow}>Edge Inventory</span>
    <h2 className={styles.sectionTitle}>边缘节点列表</h2>
  </div>
  {children}
</section>
```

- [ ] **Step 4: Rebuild spacing and density rules to match the approved CPA-like rhythm**

Use CSS rules like:

```css
.page {
  display: grid;
  gap: 28px;
}

.sectionBlock {
  display: grid;
  gap: 20px;
  padding: 30px;
  border: 1px solid var(--border-subtle);
  border-radius: 28px;
  background: var(--surface-panel);
  box-shadow: 0 10px 30px rgb(70 50 20 / 0.05);
}

.splitLayout {
  display: grid;
  grid-template-columns: minmax(280px, 360px) minmax(0, 1fr);
  gap: 24px;
}
```

- [ ] **Step 5: Simplify sidebar item density to align with the new main-column readability**

Update the sidebar item structure so each nav card has:

```tsx
<button className={...}>
  <span className={styles.navLabel}>{item.label}</span>
  <span className={styles.navNote}>{item.note}</span>
</button>
```

but with increased internal padding and reduced decorative noise, avoiding crowded stacked text.

- [ ] **Step 6: Run the full frontend suite and verify no regressions**

Run:

```bash
rtk cd /root/anxun/console/frontend && npm test -- --runInBand
```

Expected:

```text
PASS
```

- [ ] **Step 7: Commit the visual-system rebuild**

```bash
rtk git add \
  /root/anxun/console/frontend/src/App.module.css \
  /root/anxun/console/frontend/src/components/PageHeader.module.css \
  /root/anxun/console/frontend/src/pages/OverviewPage.module.css \
  /root/anxun/console/frontend/src/pages/WorkspacePage.module.css \
  /root/anxun/console/frontend/src/pages/ArchivePage.module.css \
  /root/anxun/console/frontend/src/components/SidebarNav.tsx
rtk git commit -m "style: rebuild console page rhythm and readability"
```

## Self-Review

- Spec coverage:
  - Three true pages: covered by Tasks 1, 3, and 4.
  - Default overview landing page: covered by Task 1 and Task 3.
  - Non-sticky page header: covered by Task 2.
  - CPA-inspired spacing and section rhythm: covered by Task 5.
  - Preserve existing workspace/archive capabilities: covered by Task 4 and full frontend test runs.
- Placeholder scan:
  - No `TODO`, `TBD`, or “similar to above” placeholders remain.
  - Each code-changing step contains concrete code blocks.
- Type consistency:
  - Uses `overview`, `workspace`, `archive` consistently with the existing `AppSection` union.
  - New `PageHeader`, `OverviewPage`, `WorkspacePage`, and `ArchivePage` are referenced consistently across tasks.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-04-18-console-cpa-inspired-mid-redesign-plan.md`. Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**
