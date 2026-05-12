import type { PipelineStage } from '../types/api'
import styles from './PipelinePanel.module.css'

type PipelinePanelProps = {
  taskStatus: string
  stage: PipelineStage
  progress: number
  stageProgress?: number
  stageCounters?: Record<string, number>
  message: string
}

const STAGES: { id: PipelineStage; label: string; detail: string }[] = [
  { id: 'pending', label: '等待处理', detail: '任务进入队列，准备接管样本。' },
  { id: 'packet_intake', label: '报文接入', detail: '接收样本并推进仿真态流式回放。' },
  { id: 'flow_sketch', label: '流草图', detail: '归并轻量流统计，建立粗筛输入。' },
  { id: 'flow_reconstruction', label: '流重建', detail: '聚合报文时序与五元组上下文。' },
  { id: 'svm_prefilter', label: 'SVM 初筛', detail: '快速丢弃正常流，控制推理开销。' },
  { id: 'windowed_reassembly', label: '窗口重组', detail: '按混合窗口封装下游分析单元。' },
  { id: 'deep_analysis', label: '深度分析', detail: '对窗口候选进行语义推理与标签判定。' },
  { id: 'archive_report', label: '结果归档', detail: '汇总威胁、案件与归档输出。' },
  { id: 'completed', label: '结果归档', detail: '生成异常档案与压降汇总。' },
  { id: 'failed', label: '流程中断', detail: '本次任务未能完成，需要重新提交样本。' },
]

function formatCounters(stageCounters: Record<string, number> | undefined): string | null {
  if (!stageCounters) return null

  const completed = stageCounters.completed ?? stageCounters.processed ?? stageCounters.windows_completed
  const total = stageCounters.total ?? stageCounters.total_windows
  if (typeof completed === 'number' && typeof total === 'number' && total > 0) {
    return `${completed} / ${total}`
  }

  return null
}

export function PipelinePanel({
  taskStatus,
  stage,
  progress,
  stageProgress,
  stageCounters,
  message,
}: PipelinePanelProps) {
  const activeStage = STAGES.find((item) => item.id === stage) ?? STAGES[0]
  const statusLabel =
    taskStatus === 'failed' || stage === 'failed'
      ? '任务失败'
      : taskStatus === 'completed' || stage === 'completed'
        ? '任务完成'
        : taskStatus === 'stalled'
          ? '阶段滞留'
          : '处理中'
  const stagePercent = stageProgress ?? progress
  const counterLabel = formatCounters(stageCounters)

  return (
    <section className={styles.card}>
      <div className={styles.header}>
        <div>
          <h3>{activeStage.label}</h3>
        </div>
        <div className={styles.headerMeta}>
          <span className={styles.status}>{statusLabel}</span>
          <strong>{stagePercent}%</strong>
        </div>
      </div>

      <p className={styles.lead}>{message || activeStage.detail}</p>
      {counterLabel && <p className={styles.lead}>{counterLabel}</p>}

      <div className={styles.list}>
        {STAGES.map((item) => {
          const active = item.id === stage
          return (
            <div key={item.id} className={`${styles.item} ${active ? styles.itemActive : ''}`}>
              <span className={styles.badge}>{item.label}</span>
              <p>{item.detail}</p>
            </div>
          )
        })}
      </div>

      <div className={styles.progressTrack}>
        <div className={styles.progressFill} style={{ width: `${progress}%` }} />
      </div>
    </section>
  )
}
