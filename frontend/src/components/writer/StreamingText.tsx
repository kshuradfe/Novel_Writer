import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'
import { CriticOverlay } from './CriticOverlay'

const textVariants = {
  exit: { opacity: 0, y: -6, transition: { duration: 0.2 } },
  enter: { opacity: 1, y: 0, transition: { duration: 0.3, delay: 0.1 } },
}

export function StreamingText() {
  const streamingText = useNovelStore((state) => state.streamingText)
  const phase = useNovelStore((state) => state.phase)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const streamSessionId = useNovelStore((state) => state.streamSessionId)
  const statusMessage = useNovelStore((state) => state.statusMessage)
  const containerRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [streamingText])

  return (
    <section className="stream-card">
      <div className="stream-header">
        <div>
          <h2>当前章节</h2>
          <p className="stream-subtitle">{statusMessage}</p>
        </div>
        <span className="mono">CH {currentChapter || '--'}</span>
      </div>
      <div ref={containerRef} className={`stream-body ${phase === 'critiquing' ? 'is-dimmed' : ''}`}>
        <AnimatePresence mode="wait">
          <motion.div
            key={streamSessionId}
            variants={textVariants}
            initial="exit"
            animate="enter"
            exit="exit"
            className="stream-content"
          >
            {streamingText ||
              (phase === 'architecting'
                ? 'Architect 正在规划蓝图，正文会在蓝图完成后自动开始流式输出。'
                : 'Writer 正在准备落笔...')}
            {phase === 'writing' && <span className="cursor" />}
          </motion.div>
        </AnimatePresence>
        <AnimatePresence>
          {(phase === 'critiquing' || phase === 'rewriting') && <CriticOverlay />}
        </AnimatePresence>
      </div>
    </section>
  )
}
