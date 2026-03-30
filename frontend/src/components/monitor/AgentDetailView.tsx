import { motion, AnimatePresence } from 'framer-motion'
import { useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

interface AgentDetailViewProps {
  agentName: string
  onBack: () => void
}

export function AgentDetailView({ agentName, onBack }: AgentDetailViewProps) {
  const logs = useNovelStore((state) => state.agentLogs[agentName] ?? [])
  const [expanded, setExpanded] = useState<string | null>(null)
  const reversed = [...logs].reverse()

  return (
    <>
      <div className="monitor-header">
        <button type="button" className="monitor-back" onClick={onBack}>
          ← 返回
        </button>
        <span className="monitor-title">{agentName} 调用历史</span>
        <button type="button" className="monitor-close" onClick={onBack} aria-label="关闭">
          ×
        </button>
      </div>
      <div className="monitor-detail-body">
        {reversed.length === 0 && (
          <div className="monitor-empty">暂无调用记录</div>
        )}
        {reversed.map((invocation, i) => {
          const isOpen = expanded === invocation.id
          const duration =
            invocation.endTime && invocation.startTime
              ? `${((new Date(invocation.endTime).getTime() - new Date(invocation.startTime).getTime()) / 1000).toFixed(1)}s`
              : invocation.status === 'running'
                ? '进行中'
                : '—'

          return (
            <div key={invocation.id} className="monitor-invocation-item">
              <button
                type="button"
                className="monitor-invocation-header"
                onClick={() => setExpanded(isOpen ? null : invocation.id)}
              >
                <span className="monitor-invocation-index">#{logs.length - i}</span>
                <span className={`monitor-status-badge ${invocation.status}`}>
                  {invocation.status === 'running'
                    ? '运行中'
                    : invocation.status === 'done'
                      ? '完成'
                      : '错误'}
                </span>
                <span className="monitor-invocation-time">
                  {new Date(invocation.startTime).toLocaleTimeString()}
                </span>
                <span className="monitor-invocation-duration">{duration}</span>
                <span className="monitor-expand-icon">{isOpen ? '▼' : '▶'}</span>
              </button>

              <AnimatePresence initial={false}>
                {isOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.2 }}
                    className="monitor-invocation-content"
                  >
                    {invocation.errorMessage && (
                      <div className="monitor-error-msg">{invocation.errorMessage}</div>
                    )}
                    {invocation.streamingText ? (
                      <pre className="monitor-output-text">{invocation.streamingText}</pre>
                    ) : (
                      Object.keys(invocation.output).length > 0 && (
                        <pre className="monitor-output-json">
                          {JSON.stringify(invocation.output, null, 2)}
                        </pre>
                      )
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          )
        })}
      </div>
    </>
  )
}
