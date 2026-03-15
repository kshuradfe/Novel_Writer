import { motion } from 'framer-motion'

import { AgentStatusDot } from '../common/AgentStatusDot'
import { useNovelStore } from '../../hooks/useNovelStore'

type TopBarProps = {
  onNewStory: () => void
  onToggleSidebar: () => void
}

export function TopBar({ onNewStory, onToggleSidebar }: TopBarProps) {
  const title = useNovelStore((state) => state.title)
  const phase = useNovelStore((state) => state.phase)
  const currentAgent = useNovelStore((state) => state.currentAgent)
  const stats = useNovelStore((state) => state.stats)
  const totalChapters = useNovelStore((state) => state.totalChapters)

  const progressMax = totalChapters || 1
  const progressValue = stats.completed_chapters
  const percent = Math.min(100, (progressValue / progressMax) * 100)

  return (
    <header className="topbar">
      <div className="topbar-brand">
        <button type="button" className="menu-btn" onClick={onToggleSidebar} aria-label="Toggle sidebar">
          <span />
          <span />
          <span />
        </button>
        <span className="topbar-logo">NA</span>
        <span className="topbar-title">{title || 'Novel Agent'}</span>
      </div>

      {phase !== 'idle' && (
        <div className="topbar-progress">
          <div className="progress-bar">
            <motion.div className="progress-fill" animate={{ width: `${percent}%` }} transition={{ duration: 0.35 }} />
          </div>
          <span className="progress-text">
            {stats.completed_chapters} / {totalChapters} 章
          </span>
        </div>
      )}

      <div className="topbar-status">
        <AgentStatusDot phase={phase} agent={currentAgent} />
        <button type="button" className="topbar-btn" onClick={onNewStory}>
          新建
        </button>
      </div>
    </header>
  )
}
