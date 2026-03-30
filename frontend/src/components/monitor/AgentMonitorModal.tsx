import { motion, AnimatePresence } from 'framer-motion'
import { useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'
import { AgentDetailView } from './AgentDetailView'

const AGENT_NAMES = ['Analyzer', 'Researcher', 'Architect', 'Writer', 'Critic'] as const

export function AgentMonitorModal() {
  const isMonitorOpen = useNovelStore((state) => state.isMonitorOpen)
  const setMonitorOpen = useNovelStore((state) => state.setMonitorOpen)
  const agentLogs = useNovelStore((state) => state.agentLogs)
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null)

  if (!isMonitorOpen) return null

  return (
    <AnimatePresence>
      <motion.div
        className="monitor-overlay"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={{ duration: 0.2 }}
        onClick={() => setMonitorOpen(false)}
      >
        <motion.div
          className="monitor-modal"
          initial={{ opacity: 0, scale: 0.95, y: -10 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.95, y: -10 }}
          transition={{ duration: 0.22, ease: 'easeOut' }}
          onClick={(e) => e.stopPropagation()}
        >
          {selectedAgent ? (
            <AgentDetailView agentName={selectedAgent} onBack={() => setSelectedAgent(null)} />
          ) : (
            <>
              <div className="monitor-header">
                <span className="monitor-title">Agent 实时监控台</span>
                <button
                  type="button"
                  className="monitor-close"
                  onClick={() => setMonitorOpen(false)}
                  aria-label="关闭"
                >
                  ×
                </button>
              </div>
              <div className="monitor-grid">
                {AGENT_NAMES.map((name) => {
                  const logs = agentLogs[name] ?? []
                  const last = logs[logs.length - 1]
                  const isRunning = last?.status === 'running'

                  return (
                    <motion.button
                      key={name}
                      type="button"
                      className={`monitor-agent-card${isRunning ? ' running' : ''}`}
                      onClick={() => setSelectedAgent(name)}
                      whileHover={{ scale: 1.02 }}
                      whileTap={{ scale: 0.98 }}
                    >
                      <div className="monitor-agent-name">{name}</div>
                      <div className="monitor-agent-meta">
                        {isRunning && <span className="monitor-running-dot" />}
                        <span className="monitor-invoke-count">
                          {logs.length} 次调用
                        </span>
                      </div>
                      {last && (
                        <div className="monitor-agent-status">
                          {last.status === 'running'
                            ? '运行中'
                            : last.status === 'done'
                              ? '已完成'
                              : '错误'}
                        </div>
                      )}
                    </motion.button>
                  )
                })}
              </div>
            </>
          )}
        </motion.div>
      </motion.div>
    </AnimatePresence>
  )
}
