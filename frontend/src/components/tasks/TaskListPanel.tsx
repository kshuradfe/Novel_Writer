import { useEffect, useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'
import type { TaskSummary } from '../../types'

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
      return '已中断'
    default:
      return '待启动'
  }
}

export function TaskListPanel() {
  const currentTaskId = useNovelStore((state) => state.taskId)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const reset = useNovelStore((state) => state.reset)
  const [tasks, setTasks] = useState<TaskSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [retryingId, setRetryingId] = useState<string | null>(null)

  const loadTasks = async () => {
    try {
      const response = await fetch('/api/tasks')
      if (!response.ok) {
        throw new Error(`获取任务失败：${response.status}`)
      }
      const payload = await response.json()
      setTasks(payload.tasks ?? [])
      setError(null)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '获取任务失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadTasks()
    const timer = window.setInterval(() => {
      void loadTasks()
    }, 8000)
    return () => window.clearInterval(timer)
  }, [])

  const openTask = (taskId: string) => {
    reset()
    setTaskId(taskId)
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
      setError(retryError instanceof Error ? retryError.message : '继续任务失败')
    } finally {
      setRetryingId(null)
    }
  }

  return (
    <section className="workspace-card" id="task-list">
      <div className="workspace-header">
        <div>
          <div className="eyebrow">Recent Tasks</div>
          <h3>最近任务</h3>
        </div>
        <button type="button" className="ghost-button" onClick={() => void loadTasks()}>
          刷新
        </button>
      </div>

      {error && <p className="error-text">{error}</p>}

      {loading ? (
        <div className="empty-card">正在加载任务列表...</div>
      ) : tasks.length === 0 ? (
        <div className="empty-card">还没有历史任务。创建第一个故事后，这里会自动显示最近任务。</div>
      ) : (
        <div className="task-list">
          {tasks.map((task) => {
            const isCurrent = task.task_id === currentTaskId
            const canRetry = task.status === 'error' || task.status === 'interrupted'
            return (
              <article key={task.task_id} className={`task-item ${isCurrent ? 'is-active' : ''}`}>
                <div className="task-item-head">
                  <strong>{task.title}</strong>
                  <span className={`task-status task-status-${task.status}`}>{statusLabel(task.status)}</span>
                </div>
                <p>{task.premise_preview || '暂无设定预览。'}</p>
                <div className="task-meta">
                  <span>章节 {task.current_chapter} / {task.total_chapters}</span>
                  <span>{formatTime(task.updated_at)}</span>
                </div>
                <div className="task-actions">
                  <button type="button" className="ghost-button" onClick={() => openTask(task.task_id)}>
                    {isCurrent ? '当前任务' : '打开任务'}
                  </button>
                  {canRetry && (
                    <button
                      type="button"
                      className="ghost-button"
                      onClick={() => void retryTask(task.task_id)}
                      disabled={retryingId === task.task_id}
                    >
                      {retryingId === task.task_id ? '继续中...' : '继续生成'}
                    </button>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}
