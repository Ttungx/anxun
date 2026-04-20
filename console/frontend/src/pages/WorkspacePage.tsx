import { ActiveTaskRail } from '../components/ActiveTaskRail'
import { ProgressBoard } from '../components/ProgressBoard'
import { StageDetailBoard } from '../components/StageDetailBoard'
import { DemoSampleLibrary } from '../components/DemoSampleLibrary'
import { UploadWorkspace } from '../components/UploadWorkspace'
import { buildConsoleViewModel } from '../lib/view-models'
import { WorkspaceSnapshotSection } from '../sections/WorkspaceSnapshotSection'
import type { ActiveTaskSummary, DemoSample, DetectionResult, PipelineStage, SampleSource } from '../types/api'
import styles from './WorkspacePage.module.css'

type WorkspacePageProps = {
  sampleSource: SampleSource
  busy: boolean
  sourceActions: {
    onSelectUpload: () => void
    onSelectDemo: () => void
  }
  upload: {
    onUpload: (file: File) => Promise<boolean>
  }
  demo: {
    samples: DemoSample[]
    selectedSampleId: string | null
    isLoading: boolean
    error: string | null
    onSelect: (sampleId: string) => void
    onStart: (sampleId: string) => Promise<boolean>
  }
  broadcast: {
    enabled: boolean
    selectedEdgeId: string | null
    edgeIds: string[]
    onToggle: () => void
  }
  taskSummary: {
    stateLabel: string
    stageLabel: string
    stageDetail: string
    filename: string | null
    progress: number
    metrics: ReturnType<typeof buildConsoleViewModel>['heroMetrics']
  }
  pipeline: {
    taskStatus: string
    stage: PipelineStage
    progress: number
    stageProgress?: number
    stageCounters?: Record<string, number>
    message: string
    lastProgressAt?: string | null
  }
  workspaceRuntime: {
    activeTasks: ActiveTaskSummary[]
    activeTaskId: string | null
    onSelectTask: (taskId: string) => void
    stageItems: Array<{
      id: string
      label: string
      detail: string
      state: 'done' | 'active' | 'queued' | 'stalled' | 'failed'
    }>
  }
  resultSnapshot: {
    result: DetectionResult | null
  }
}

export function WorkspacePage({
  sampleSource,
  busy,
  sourceActions,
  upload,
  demo,
  broadcast,
  taskSummary,
  pipeline,
  workspaceRuntime,
  resultSnapshot,
}: WorkspacePageProps) {
  const hasMultipleBroadcastTargets = broadcast.edgeIds.length > 1
  const singleEdgeId = broadcast.selectedEdgeId ?? broadcast.edgeIds[0] ?? null
  const broadcastToggleLabel = hasMultipleBroadcastTargets
    ? '广播对比模式（同时向多个 edge 发送）'
    : '单 edge 部署（当前仅有 1 个可用 edge）'
  const broadcastNote = hasMultipleBroadcastTargets
    ? `将向 ${broadcast.edgeIds.join(', ')} 发送检测请求`
    : singleEdgeId
      ? `当前部署仅有 1 个可用 edge，演示检测将只发送到 ${singleEdgeId}`
      : '当前没有可用 edge，暂时无法广播对比'

  return (
    <div className={styles.page}>
      <section
        className={styles.sectionBlock}
        data-section-block="true"
        aria-labelledby="workspace-compose-title"
      >
        <div className={styles.sectionHeader}>
          <span className={styles.eyebrow}>Task Composer</span>
          <h2 id="workspace-compose-title" className={styles.sectionTitle}>
            任务创建区
          </h2>
          <p className={styles.sectionLead}>
            在工作台页集中完成样本来源选择、上传或演示触发，不再和归档阅读内容混排。
          </p>
        </div>

        <div className={styles.layout}>
          <div className={styles.column}>
            <div className={styles.sourceSwitch}>
              <div className={styles.sourceSwitchHeader}>
                <span className={styles.eyebrow}>Sample Source</span>
                <p>选择当前工作台的数据接入方式。</p>
              </div>

              <div className={styles.sourceRail} aria-label="工作台数据源">
                <button
                  type="button"
                  className={`${styles.sourceTab} ${sampleSource === 'upload' ? styles.sourceTabActive : ''}`}
                  aria-label="本地上传"
                  aria-pressed={sampleSource === 'upload'}
                  onClick={sourceActions.onSelectUpload}
                >
                  <span className={styles.sourceTabLabel}>本地上传</span>
                  <span className={styles.sourceTabNote}>提交自有 pcap 样本，直接进入检测链路。</span>
                </button>
                <button
                  type="button"
                  className={`${styles.sourceTab} ${sampleSource === 'demo' ? styles.sourceTabActive : ''}`}
                  aria-label="演示样本"
                  aria-pressed={sampleSource === 'demo'}
                  onClick={sourceActions.onSelectDemo}
                >
                  <span className={styles.sourceTabLabel}>演示样本</span>
                  <span className={styles.sourceTabNote}>调用内置流量包，快速展示完整状态回传。</span>
                </button>
              </div>
            </div>

            {sampleSource === 'upload' ? (
              <UploadWorkspace disabled={busy} isBusy={busy} onUpload={upload.onUpload} />
            ) : (
              <>
                <div className={styles.broadcastToggle}>
                  <label>
                    <input
                      type="checkbox"
                      checked={broadcast.enabled}
                      onChange={broadcast.onToggle}
                      disabled={busy}
                    />
                    {' '}{broadcastToggleLabel}
                  </label>
                  {(broadcast.enabled || !hasMultipleBroadcastTargets) && (
                    <span className={styles.broadcastNote}>
                      {broadcastNote}
                    </span>
                  )}
                </div>
                <DemoSampleLibrary
                  samples={demo.samples}
                  selectedSampleId={demo.selectedSampleId}
                  disabled={busy}
                  isBusy={busy}
                  isLoading={demo.isLoading}
                  error={demo.error}
                  onSelect={demo.onSelect}
                  onStart={demo.onStart}
                />
              </>
            )}
          </div>

          <div className={styles.column}>
            <section
              className={styles.sectionBlock}
              data-section-block="true"
              aria-labelledby="workspace-stage-title"
            >
              <div className={styles.sectionHeader}>
                <span className={styles.eyebrow}>Stage Tracking</span>
                <h2 id="workspace-stage-title" className={styles.sectionTitle}>
                  阶段链路区
                </h2>
                <p className={styles.sectionLead}>
                  跟踪当前任务阶段、进度与执行态，保留现有 task tracking 能力。
                </p>
              </div>

              <div className={styles.snapshotGrid}>
                <article className={styles.snapshotCard}>
                  <span>任务状态</span>
                  <strong>{taskSummary.stateLabel}</strong>
                </article>
                <article className={styles.snapshotCard}>
                  <span>当前阶段</span>
                  <strong>{taskSummary.stageLabel}</strong>
                </article>
                <article className={styles.snapshotCard}>
                  <span>当前样本</span>
                  <strong>{taskSummary.filename ?? '等待任务恢复或新提交'}</strong>
                </article>
                <article className={styles.snapshotCard}>
                  <span>总体进度</span>
                  <strong>{taskSummary.progress}%</strong>
                </article>
              </div>

              <ActiveTaskRail
                tasks={workspaceRuntime.activeTasks}
                activeTaskId={workspaceRuntime.activeTaskId}
                onSelectTask={workspaceRuntime.onSelectTask}
              />

              <ProgressBoard
                overallProgress={pipeline.progress}
                stageProgress={pipeline.stageProgress ?? pipeline.progress}
                stageLabel={taskSummary.stageLabel}
                stageDetail={taskSummary.stageDetail}
                stageCounters={pipeline.stageCounters ?? {}}
                status={pipeline.taskStatus}
                message={pipeline.message}
                lastProgressAt={pipeline.lastProgressAt}
              />

              <StageDetailBoard
                stages={workspaceRuntime.stageItems}
                activeStage={pipeline.stage}
              />
            </section>
          </div>
        </div>
      </section>

      <WorkspaceSnapshotSection result={resultSnapshot.result} />
    </div>
  )
}
