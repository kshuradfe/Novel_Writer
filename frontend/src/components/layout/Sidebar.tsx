import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'
import type { TaskSummary } from '../../types'

type SidebarProps = {
  open: boolean
  onClose: () => void
  onNewStory: () => void
  onTaskOpened: () => void
}

function formatTime(value?: string) {
  if (!value) {
    return '--'
  }
  return new Date(value).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function statusLabel(status: TaskSummary['status']) {
  switch (status) {
    case 'running':
      return '进行中'
    case 'done':
      return '已完成'
    case 'error':
      return '失败'
    case 'interrupted':
      return '中断'
    default:
      return '待启动'
  }
}

export function Sidebar({ open, onClose, onNewStory, onTaskOpened }: SidebarProps) {
  const currentTaskId = useNovelStore((state) => state.taskId)
  const currentTaskStatus = useNovelStore((state) => state.taskStatus)
  const foreshadows = useNovelStore((state) => state.foreshadows)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const reset = useNovelStore((state) => state.reset)
  const [tasks, setTasks] = useState<TaskSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [retryingId, setRetryingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [tasksOpen, setTasksOpen] = useState(true)
  const [foreshadowsOpen, setForeshadowsOpen] = useState(true)

  const loadTasks = async () => {
    try {
      const response = await fetch('/api/tasks')
      if (!response.ok) {
        throw new Error(`获取任务列表失败：${response.status}`)
      }
      const payload = await response.json()
      setTasks(payload.tasks ?? [])
      setError(null)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '获取任务列表失败。')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadTasks()
    const timer = window.setInterval(() => {
      void loadTasks()
    }, 15000)
    return () => window.clearInterval(timer)
  }, [])

  const openTask = (taskId: string) => {
    window.localStorage.removeItem('novel-agent-task-id')
    reset()
    setTaskId(taskId)
    onTaskOpened()
    onClose()
  }

  const retryTask = async (taskId: string) => {
    setRetryingId(taskId)
    try {
      const response = await fetch(`/api/retry/${taskId}`, { method: 'POST' })
      if (!response.ok) {
        throw new Error(`继续任务失败：${response.status}`)
      }
      openTask(taskId)
      await loadTasks()
    } catch (retryError) {
      setError(retryError instanceof Error ? retryError.message : '继续任务失败。')
    } finally {
      setRetryingId(null)
    }
  }

  const deleteTask = async (taskId: string) => {
    setDeletingId(taskId)
    try {
      const response = await fetch(`/api/tasks/${taskId}`, { method: 'DELETE' })
      if (!response.ok) {
        throw new Error(`删除任务失败：${response.status}`)
      }

      if (taskId === currentTaskId) {
        window.localStorage.removeItem('novel-agent-task-id')
        reset()
        onNewStory()
      }

      await loadTasks()
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : '删除任务失败。')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <aside className={`sidebar ${open ? 'open' : ''}`}>
      <div className="sidebar-section">
        <button type="button" className="new-story-btn" onClick={onNewStory}>
          新建故事
        </button>
      </div>

      <div className="sidebar-section">
        <div className="sidebar-section-header" onClick={() => setTasksOpen((current) => !current)}>
          <span className="sidebar-section-title">Recent Tasks</span>
          <button type="button" className="sidebar-toggle" aria-label="Toggle recent tasks">
            {tasksOpen ? '−' : '+'}
          </button>
        </div>
        <AnimatePresence initial={false}>
          {tasksOpen && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="sidebar-section-body"
            >
              <div className="sidebar-actions">
                <button type="button" className="sidebar-mini-btn" onClick={() => void loadTasks()}>
                  刷新
                </button>
              </div>
              {error && <p className="sidebar-error">{error}</p>}
              {loading ? (
                <div className="sidebar-empty">正在加载任务列表...</div>
              ) : tasks.length === 0 ? (
                <div className="sidebar-empty">暂无历史任务。</div>
              ) : (
                <div className="sidebar-task-list">
                  {tasks.map((task) => {
                    const isCurrent = task.task_id === currentTaskId
                    const canRetry = task.status === 'error' || task.status === 'interrupted'
                    return (
                      <article key={task.task_id} className={`task-item ${isCurrent ? 'active' : ''}`}>
                        <button type="button" className="task-open-btn" onClick={() => openTask(task.task_id)}>
                          <div className="task-title">{task.title}</div>
                          <div className="task-preview">{task.premise_preview || '暂无故事设定预览。'}</div>
                          <div className="task-footer">
                            <span className={`task-status-badge ${task.status}`}>{statusLabel(task.status)}</span>
                            <span className="task-time">{formatTime(task.updated_at)}</span>
                          </div>
                        </button>
                        <div className="task-controls">
                          {canRetry && (
                            <button
                              type="button"
                              className="sidebar-mini-btn"
                              onClick={() => void retryTask(task.task_id)}
                              disabled={retryingId === task.task_id || deletingId === task.task_id}
                            >
                              {retryingId === task.task_id ? '继续中...' : '继续'}
                            </button>
                          )}
                          <button
                            type="button"
                            className="sidebar-mini-btn danger"
                            onClick={() => void deleteTask(task.task_id)}
                            disabled={task.status === 'running' || deletingId === task.task_id}
                          >
                            {deletingId === task.task_id ? '删除中...' : '删除'}
                          </button>
                        </div>
                      </article>
                    )
                  })}
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {(foreshadows.length > 0 || currentTaskId || currentTaskStatus === 'running') && (
        <div className="sidebar-section">
          <div className="sidebar-section-header" onClick={() => setForeshadowsOpen((current) => !current)}>
            <span className="sidebar-section-title">Foreshadow</span>
            <button type="button" className="sidebar-toggle" aria-label="Toggle foreshadow list">
              {foreshadowsOpen ? '−' : '+'}
            </button>
          </div>
          <AnimatePresence initial={false}>
            {foreshadowsOpen && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                className="sidebar-section-body"
              >
                {foreshadows.length === 0 ? (
                  <div className="sidebar-empty">蓝图完成后，这里会出现伏笔追踪。</div>
                ) : (
                  <div className="sidebar-foreshadow-list">
                    {foreshadows.map((item) => (
                      <div key={item.id} className="sidebar-foreshadow-item">
                        <span className={`sidebar-foreshadow-dot ${item.resolved ? 'resolved' : ''}`} />
                        <div className="sidebar-foreshadow-copy">
                          <div className="sidebar-foreshadow-id">{item.id}</div>
                          <div className="sidebar-foreshadow-text">{item.content}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}
    </aside>
  )
}
