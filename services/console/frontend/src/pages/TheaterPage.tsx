import { useCallback, useEffect, useState } from 'react'
import {
  getActiveTasks,
  getEdges,
  getObservabilitySummary,
  sendChatMessage,
} from '../api/client'
import { TheaterChatPanel } from '../components/theater/TheaterChatPanel'
import { TheaterStatusBar } from '../components/theater/TheaterStatusBar'
import { TheaterTimeline } from '../components/theater/TheaterTimeline'
import { TheaterTopology } from '../components/theater/TheaterTopology'
import type {
  ActiveTaskSummary,
  ChatMessage,
  EdgeSummary,
  ObservabilitySummary,
} from '../types/api'
import styles from './TheaterPage.module.css'

function sumThreats(edges: EdgeSummary[]): number {
  return edges.reduce((total, edge) => total + edge.threat_count, 0)
}

function nowMessageId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`
}

export function TheaterPage() {
  const [edges, setEdges] = useState<EdgeSummary[]>([])
  const [activeTasks, setActiveTasks] = useState<ActiveTaskSummary[]>([])
  const [observability, setObservability] = useState<ObservabilitySummary | null>(null)
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      message_id: 'welcome',
      role: 'assistant',
      content: '协同态势已接入。可以询问全网风险、单个 edge 异常或下一步处置建议。',
      timestamp: new Date().toISOString(),
    },
  ])
  const [chatBusy, setChatBusy] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [timestamp, setTimestamp] = useState(new Date().toLocaleString())

  useEffect(() => {
    let cancelled = false

    const load = async () => {
      const [edgeResult, taskResult, observabilityResult] = await Promise.allSettled([
        getEdges(),
        getActiveTasks(),
        getObservabilitySummary(),
      ])
      if (cancelled) return

      if (edgeResult.status === 'fulfilled') setEdges(edgeResult.value)
      if (taskResult.status === 'fulfilled') setActiveTasks(taskResult.value)
      if (observabilityResult.status === 'fulfilled') setObservability(observabilityResult.value)
      setTimestamp(new Date().toLocaleString())
    }

    void load()
    const timer = window.setInterval(() => {
      void load()
    }, 2000)

    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [])

  const handleSendMessage = useCallback(async (message: string) => {
    const userMessage: ChatMessage = {
      message_id: nowMessageId('user'),
      role: 'user',
      content: message,
      timestamp: new Date().toISOString(),
    }
    setChatMessages((current) => [...current, userMessage])
    setChatBusy(true)
    setChatError(null)

    try {
      const response = await sendChatMessage({ message, scope: 'network' })
      if (response.degraded) {
        setChatError('中心研判服务处于降级模式')
      }
      setChatMessages((current) => [
        ...current,
        {
          message_id: response.message_id,
          role: 'assistant',
          content: response.reply,
          timestamp: response.timestamp,
        },
      ])
    } catch (error) {
      setChatError(error instanceof Error ? error.message : 'Chat request failed')
    } finally {
      setChatBusy(false)
    }
  }, [])

  return (
    <div className={styles.page}>
      <TheaterStatusBar
        onlineEdges={edges.filter((edge) => edge.status !== 'offline').length}
        activeTasks={activeTasks.length}
        totalThreats={sumThreats(edges)}
        timestamp={timestamp}
      />

      <div className={styles.layout}>
        <div className={styles.stage}>
          <TheaterTopology edges={edges} activeTasks={activeTasks} />
          <TheaterTimeline activeTasks={activeTasks} observability={observability} />
        </div>

        <TheaterChatPanel
          messages={chatMessages}
          isBusy={chatBusy}
          error={chatError}
          onSendMessage={handleSendMessage}
        />
      </div>
    </div>
  )
}
