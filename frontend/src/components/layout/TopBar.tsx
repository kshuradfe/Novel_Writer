import { motion } from 'framer-motion'

import { useNovelStore } from '../../hooks/useNovelStore'

function phaseLabel(phase: string) {
  switch (phase) {
    case 'architecting':
      return '蓝图规划'
    case 'writing':
      return '正文创作'
    case 'critiquing':
      return '质量审稿'
    case 'rewriting':
      return '章节重写'
    case 'done':
      return '生成完成'
    default:
      return '待命中'
  }
}

function formatUpdateTime(value: string | null) {
  if (!value) {
    return '暂无更新'
  }
  return new Date(value).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

type TopBarProps = {
  onCreateNew: () => void
  onBrowseTasks: () => void
}

export function TopBar({ onCreateNew, onBrowseTasks }: TopBarProps) {
  const title = useNovelStore((state) => state.title)
  const genre = useNovelStore((state) => state.genre)
  const currentAgent = useNovelStore((state) => state.currentAgent)
  const statusMessage = useNovelStore((state) => state.statusMessage)
  const stats = useNovelStore((state) => state.stats)
  const phase = useNovelStore((state) => state.phase)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const totalChapters = useNovelStore((state) => state.totalChapters)
  const connectionState = useNovelStore((state) => state.connectionState)
  const updatedAt = useNovelStore((state) => state.updatedAt)

  const progressMax = totalChapters || 1
  const progressValue = stats.completed_chapters
  const percent = Math.min(100, (progressValue / progressMax) * 100)

  return (
    <header className="topbar">
      <div className="brand-block">
        <h1>{title}</h1>
        <p>{genre || '多智能体长篇小说生成工作台'}</p>
      </div>

      <div className="progress-wrap">
        <div className="progress-head">
          <strong>{phaseLabel(phase)}</strong>
          <span className="progress-label">
            第 {currentChapter || 0} 章 / 共 {totalChapters || 0} 章
          </span>
        </div>
        <div className="progress-track">
          <motion.div
            className="progress-fill"
            animate={{ width: `${percent}%` }}
            transition={{ duration: 0.35 }}
          />
        </div>
        <span className="status-inline">{statusMessage}</span>
      </div>

      <div className="agent-status">
        <button type="button" className="ghost-button" onClick={onCreateNew}>
          新建故事
        </button>
        <button type="button" className="ghost-button" onClick={onBrowseTasks}>
          最近任务
        </button>
        <motion.span
          className="agent-pill"
          animate={{ opacity: [1, 0.45, 1] }}
          transition={{ repeat: Infinity, duration: 1.4 }}
        >
          {currentAgent || 'Standby'}
        </motion.span>
        <span className={`connection-pill connection-${connectionState}`}>{connectionState}</span>
        <span className="status-time">最近更新 {formatUpdateTime(updatedAt)}</span>
      </div>
    </header>
  )
}
