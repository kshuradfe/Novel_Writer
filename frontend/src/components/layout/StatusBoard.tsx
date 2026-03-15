import { useMemo } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

function phaseMeta(phase: string) {
  switch (phase) {
    case 'architecting':
      return {
        title: 'Architect 正在规划全书',
        detail: '当前会生成章节大纲、人物弧线和伏笔结构。这一步通常比较安静，但系统仍在稳定工作。',
      }
    case 'writing':
      return {
        title: 'Writer 正在创作正文',
        detail: '如果正文还没有开始流式输出，通常是模型刚进入生成阶段，稍后就会逐字出现。',
      }
    case 'critiquing':
      return {
        title: 'Critic 正在审稿',
        detail: '系统正在检查人物一致性、伏笔回收、逻辑闭环与文风稳定性。',
      }
    case 'rewriting':
      return {
        title: 'Writer 正在重写当前章节',
        detail: 'Critic 已提出问题，系统正在按修订意见重写本章。',
      }
    case 'done':
      return {
        title: '本次生成已完成',
        detail: '你可以继续查看历史章节，也可以开启一个新故事。',
      }
    default:
      return {
        title: '选择一个任务开始工作',
        detail: '在左侧可以新建故事，也可以从最近任务中重新打开或继续之前的生成。',
      }
  }
}

function formatShortTime(value: string | null) {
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
  const taskId = useNovelStore((state) => state.taskId)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const totalChapters = useNovelStore((state) => state.totalChapters)
  const statusMessage = useNovelStore((state) => state.statusMessage)
  const activityLog = useNovelStore((state) => state.activityLog)
  const errorMessage = useNovelStore((state) => state.errorMessage)
  const updatedAt = useNovelStore((state) => state.updatedAt)
  const premise = useNovelStore((state) => state.premise)

  const meta = useMemo(() => phaseMeta(phase), [phase])

  return (
    <section className="status-board">
      <div className="status-summary">
        <div>
          <div className="eyebrow">System Status</div>
          <h2>{meta.title}</h2>
          <p>{statusMessage || meta.detail}</p>
          <p className="status-premise">{premise || '尚未选择任务。创建新故事后，这里会显示当前故事设定。'}</p>
        </div>
        <div className="status-grid">
          <div className="status-tile">
            <span>当前 Agent</span>
            <strong>{currentAgent || 'Standby'}</strong>
          </div>
          <div className="status-tile">
            <span>当前章节</span>
            <strong>
              {currentChapter || 0} / {totalChapters || 0}
            </strong>
          </div>
          <div className="status-tile">
            <span>任务 ID</span>
            <strong className="mono">{taskId ? taskId.slice(0, 8) : '--'}</strong>
          </div>
          <div className="status-tile">
            <span>最近更新</span>
            <strong>{formatShortTime(updatedAt)}</strong>
          </div>
        </div>
      </div>

      {errorMessage && (
        <div className="error-banner">
          <strong>任务报错</strong>
          <p>{errorMessage}</p>
        </div>
      )}

      <div className="status-activity">
        <div className="eyebrow">Activity</div>
        {activityLog.length === 0 ? (
          <div className="empty-card">任务启动后，这里会持续记录各个 Agent 的阶段变化与关键动作。</div>
        ) : (
          <div className="activity-list">
            {activityLog
              .slice()
              .reverse()
              .map((entry, index) => (
                <div key={`${entry.time}-${index}`} className="activity-item">
                  <span className="activity-dot" />
                  <div>
                    <strong>{entry.message}</strong>
                    <span className="activity-time">{formatShortTime(entry.time)}</span>
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>
    </section>
  )
}
