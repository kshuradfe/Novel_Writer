import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'
import { CriticOverlay } from './CriticOverlay'
import { SceneEntryCard } from './SceneEntryCard'

const textVariants = {
  exit: { opacity: 0, y: -10, transition: { duration: 0.18 } },
  enter: { opacity: 1, y: 0, transition: { duration: 0.24, delay: 0.05 } },
}

function placeholderText(phase: string) {
  if (phase === 'analyzing') {
    return 'Analyzer 正在判断这部作品应该写成什么形式，并提炼它对读者做出的核心承诺。'
  }
  if (phase === 'researching') {
    return 'Researcher 正在联网检索该类型小说的写作技巧、常见失误和类型契约。'
  }
  if (phase === 'architecting') {
    return 'Architect 正在规划蓝图，章节正文会在蓝图完成后自动进入流式写作。'
  }
  if (phase === 'rewriting') {
    return 'Writer 正在根据审稿意见重写本章。'
  }
  if (phase === 'critiquing') {
    return 'Critic 正在审阅当前章节。'
  }
  return '选择一个任务或开始新故事后，正文会在这里逐字展开。'
}

export function StreamingText() {
  const streamingText = useNovelStore((state) => state.streamingText)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const phase = useNovelStore((state) => state.phase)
  const statusMessage = useNovelStore((state) => state.statusMessage)
  const errorMessage = useNovelStore((state) => state.errorMessage)
  const streamSessionId = useNovelStore((state) => state.streamSessionId)
  const containerRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [streamingText])

  return (
    <section className="stream-zone">
      <div className="stream-topline">
        <div className="stream-meta">
          <span className="stream-label">Current Chapter</span>
          <strong className="stream-status">{statusMessage}</strong>
        </div>
        <span className="stream-chapter-index">CH {currentChapter || '--'}</span>
      </div>

      {errorMessage && <div className="stream-error-banner">{errorMessage}</div>}

      <SceneEntryCard />

      <div className={`paper-card ${phase === 'critiquing' || phase === 'rewriting' ? 'is-reviewing' : ''}`}>
        <div className="chapter-heading">Chapter {currentChapter || '--'}</div>
        <div ref={containerRef} className="paper-scroll">
          <AnimatePresence mode="wait">
            <motion.div
              key={streamSessionId}
              variants={textVariants}
              initial="exit"
              animate="enter"
              exit="exit"
              className="stream-text"
            >
              {streamingText || placeholderText(phase)}
              {phase === 'writing' && <span className="cursor" />}
            </motion.div>
          </AnimatePresence>
        </div>
        <AnimatePresence>
          {(phase === 'critiquing' || phase === 'rewriting') && <CriticOverlay />}
        </AnimatePresence>
      </div>
    </section>
  )
}
