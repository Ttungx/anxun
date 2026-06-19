import { useState } from 'react'
import type { ChatMessage } from '../../types/api'
import styles from './TheaterChatPanel.module.css'

type TheaterChatPanelProps = {
  messages: ChatMessage[]
  isBusy: boolean
  error: string | null
  onSendMessage: (message: string) => Promise<void>
}

export function TheaterChatPanel({
  messages,
  isBusy,
  error,
  onSendMessage,
}: TheaterChatPanelProps) {
  const [draft, setDraft] = useState('')

  const submit = async () => {
    const message = draft.trim()
    if (!message || isBusy) return
    setDraft('')
    await onSendMessage(message)
  }

  return (
    <aside className={styles.panel} aria-labelledby="theater-chat-title">
      <div className={styles.header}>
        <span>Analysis Query</span>
        <h2 id="theater-chat-title">中心研判问答</h2>
      </div>
      <div className={styles.messages} aria-live="polite">
        {messages.map((message) => (
          <article key={message.message_id} className={`${styles.message} ${styles[message.role]}`}>
            <strong>{message.role === 'user' ? '操作员' : '中心研判'}</strong>
            <p>{message.content}</p>
            <time>{new Date(message.timestamp).toLocaleTimeString()}</time>
          </article>
        ))}
      </div>
      {error && (
        <p className={styles.error} role="status" aria-live="polite">
          {error}
        </p>
      )}
      <div className={styles.composer}>
        <label className={styles.inputLabel} htmlFor="theater-chat-input">
          研判问题
        </label>
        <textarea
          id="theater-chat-input"
          value={draft}
          disabled={isBusy}
          aria-label="研判问题"
          placeholder="询问全网风险、下一步处置或某个 edge 的异常..."
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
              void submit()
            }
          }}
        />
        <button type="button" disabled={isBusy || !draft.trim()} onClick={() => void submit()}>
          提交问题
        </button>
      </div>
    </aside>
  )
}
