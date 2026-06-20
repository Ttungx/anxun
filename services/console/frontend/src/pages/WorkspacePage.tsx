import { ActiveTaskRail } from '../components/ActiveTaskRail'
import { DemoSampleLibrary } from '../components/DemoSampleLibrary'
import { UploadWorkspace } from '../components/UploadWorkspace'
import { WorkflowProgressPanel, type WorkflowProgressPanelProps } from '../components/workflow-progress/WorkflowProgressPanel'
import { NetworkPostureSection } from '../sections/NetworkPostureSection'
import { WorkspaceSnapshotSection } from '../sections/WorkspaceSnapshotSection'
import type { NetworkPostureRow } from '../lib/network-posture'
import type {
  ActiveTaskSummary,
  DemoSample,
  DetectionResult,
  SampleSource,
} from '../types/api'
import styles from './WorkspacePage.module.css'

type EdgeAssignmentRow = {
  edgeId: string
  displayName: string
  selectedSampleId: string | null
  status: string
}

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
  edgeAssignment: {
    rows: EdgeAssignmentRow[]
    samples: DemoSample[]
    busyEdgeIds: string[]
    onAssignSample: (edgeId: string, sampleId: string | null) => void
    onAssignAll: (sampleId: string) => void
    onStartAll: () => void
  }
  workspaceRuntime: {
    activeTasks: ActiveTaskSummary[]
    activeTaskId: string | null
    onSelectTask: (taskId: string) => void
  }
  workflowProgress: WorkflowProgressPanelProps
  resultSnapshot: {
    result: DetectionResult | null
  }
  networkPosture: {
    rows: NetworkPostureRow[]
    loading: boolean
    error: string | null
  }
}

export function WorkspacePage({
  sampleSource,
  busy,
  sourceActions,
  upload,
  demo,
  broadcast,
  edgeAssignment,
  workspaceRuntime,
  workflowProgress,
  resultSnapshot,
  networkPosture,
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
                <section className={styles.assignmentPanel} aria-labelledby="edge-assignment-title">
                  <div className={styles.assignmentHeader}>
                    <div>
                      <span className={styles.eyebrow}>Multi-Edge Assignment</span>
                      <h3 id="edge-assignment-title">逐 edge 样本分配</h3>
                    </div>
                    <button
                      type="button"
                      className={styles.secondaryButton}
                      disabled={busy || !demo.selectedSampleId || edgeAssignment.rows.length === 0}
                      onClick={() => {
                        if (demo.selectedSampleId) {
                          edgeAssignment.onAssignAll(demo.selectedSampleId)
                        }
                      }}
                    >
                      将当前样本分配给全部 edge
                    </button>
                  </div>

                  {edgeAssignment.rows.length === 0 ? (
                    <div className={styles.emptyState}>
                      <strong>暂无可分配 edge</strong>
                      <p>等待控制面返回 edge 清单后即可按节点选择样本。</p>
                    </div>
                  ) : (
                    <div className={styles.assignmentRows}>
                      {edgeAssignment.rows.map((row) => {
                        const rowBusy = edgeAssignment.busyEdgeIds.includes(row.edgeId)
                        return (
                          <div
                            key={row.edgeId}
                            className={styles.assignmentRow}
                            data-testid={`edge-assignment-row-${row.edgeId}`}
                          >
                            <div className={styles.assignmentEdge}>
                              <strong>{row.displayName}</strong>
                              <span>{row.edgeId}</span>
                            </div>
                            <label className={styles.assignmentSelectLabel}>
                              <span className={styles.visuallyHidden}>{`${row.edgeId} 样本`}</span>
                              <select
                                aria-label={`${row.edgeId} 样本`}
                                value={row.selectedSampleId ?? ''}
                                disabled={busy || rowBusy || edgeAssignment.samples.length === 0}
                                onChange={(event) => {
                                  edgeAssignment.onAssignSample(
                                    row.edgeId,
                                    event.target.value || null,
                                  )
                                }}
                              >
                                <option value="">选择样本</option>
                                {edgeAssignment.samples.map((sample) => (
                                  <option key={sample.id} value={sample.id}>
                                    {sample.display_name}
                                  </option>
                                ))}
                              </select>
                            </label>
                            <span className={styles.assignmentStatus}>{rowBusy ? 'Starting' : row.status}</span>
                          </div>
                        )
                      })}
                    </div>
                  )}

                  <div className={styles.assignmentActions}>
                    <button
                      type="button"
                      className={styles.primaryButton}
                      disabled={
                        busy ||
                        edgeAssignment.rows.length === 0 ||
                        edgeAssignment.rows.every((row) => !row.selectedSampleId)
                      }
                      onClick={edgeAssignment.onStartAll}
                    >
                      开始检测
                    </button>
                  </div>
                </section>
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

              <ActiveTaskRail
                tasks={workspaceRuntime.activeTasks}
                activeTaskId={workspaceRuntime.activeTaskId}
                onSelectTask={workspaceRuntime.onSelectTask}
              />

              <div className={styles.workflowPanelWrap}>
                <WorkflowProgressPanel {...workflowProgress} />
              </div>
            </section>
          </div>
        </div>
      </section>

      <WorkspaceSnapshotSection result={resultSnapshot.result} />

      <NetworkPostureSection
        rows={networkPosture.rows}
        loading={networkPosture.loading}
        error={networkPosture.error}
      />
    </div>
  )
}
