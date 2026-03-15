import { motion } from 'framer-motion'

import { useNovelStore } from '../../hooks/useNovelStore'

export function TopBar() {
  const title = useNovelStore((state) => state.title)
  const genre = useNovelStore((state) => state.genre)
  const currentAgent = useNovelStore((state) => state.currentAgent)
  const stats = useNovelStore((state) => state.stats)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const totalChapters = useNovelStore((state) => state.totalChapters)
  const connectionState = useNovelStore((state) => state.connectionState)

  const progressMax = totalChapters || 1
  const progressValue = stats.completed_chapters || currentChapter
  const percent = Math.min(100, (progressValue / progressMax) * 100)

  return (
    <header className="topbar">
      <div>
        <h1>{title}</h1>
        <p>{genre || '多智能体长篇小说生成系统'}</p>
      </div>
      <div className="progress-wrap">
        <div className="progress-track">
          <motion.div
            className="progress-fill"
            animate={{ width: `${percent}%` }}
            transition={{ duration: 0.35 }}
          />
        </div>
        <span className="progress-label">
          第 {Math.min(currentChapter || progressValue || 0, progressMax)} 章 / 共 {progressMax} 章
        </span>
      </div>
      <div className="agent-status">
        <motion.span
          className="agent-pill"
          animate={{ opacity: [1, 0.3, 1] }}
          transition={{ repeat: Infinity, duration: 1.4 }}
        >
          {currentAgent || 'Standby'}
        </motion.span>
        <span className={`connection-pill connection-${connectionState}`}>{connectionState}</span>
      </div>
    </header>
  )
}
