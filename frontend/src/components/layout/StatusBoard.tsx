import { AgentStatusDot } from '../common/AgentStatusDot'
import { useNovelStore } from '../../hooks/useNovelStore'

function formatTimestamp(value: string | null) {
  if (!value) {
    return '--'
  }
  return new Date(value).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function StatusBoard() {
  const phase = useNovelStore((state) => state.phase)
  const currentAgent = useNovelStore((state) => state.currentAgent)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const totalChapters = useNovelStore((state) => state.totalChapters)
  const statusMessage = useNovelStore((state) => state.statusMessage)
  const errorMessage = useNovelStore((state) => state.errorMessage)
  const updatedAt = useNovelStore((state) => state.updatedAt)

  return (
    <section className="info-section">
      <div className="info-label">Session</div>
      <div className="status-panel">
        <AgentStatusDot phase={phase} agent={currentAgent} />
        <div className="status-panel-row">
          <span>章节</span>
          <strong>
            {currentChapter || 0} / {totalChapters || 0}
          </strong>
        </div>
        <p className="status-panel-copy">{statusMessage}</p>
        {errorMessage && <div className="status-panel-error">{errorMessage}</div>}
        <div className="status-panel-row muted">
          <span>最近更新</span>
          <strong>{formatTimestamp(updatedAt)}</strong>
        </div>
      </div>
    </section>
  )
}
