import { AnimatePresence, motion } from 'framer-motion'
import { useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

export function ChapterList() {
  const taskId = useNovelStore((state) => state.taskId)
  const completedChapters = useNovelStore((state) => state.completedChapters)
  const setChapterText = useNovelStore((state) => state.setChapterText)
  const [expanded, setExpanded] = useState<number | null>(null)
  const [loading, setLoading] = useState<number | null>(null)

  const onToggle = async (chapterNum: number, hasText: boolean) => {
    setExpanded((current) => (current === chapterNum ? null : chapterNum))
    if (!taskId || hasText) {
      return
    }
    setLoading(chapterNum)
    try {
      const response = await fetch(`/api/chapter/${taskId}/${chapterNum}`)
      if (!response.ok) {
        throw new Error('Failed to fetch chapter')
      }
      const payload = await response.json()
      setChapterText(chapterNum, payload.text)
    } finally {
      setLoading(null)
    }
  }

  return (
    <section className="history-timeline">
      <div className="history-title">Chapter Archive</div>
      {completedChapters.length === 0 ? (
        <div className="history-empty">章节完成后会在这里归档，点击条目即可展开查看整章正文。</div>
      ) : (
        <motion.div
          className="timeline-list"
          initial="hidden"
          animate="visible"
          variants={{ visible: { transition: { staggerChildren: 0.05 } } }}
        >
          {completedChapters.map((chapter) => {
            const isOpen = expanded === chapter.chapter_num
            return (
              <motion.div
                key={chapter.chapter_num}
                variants={{ hidden: { opacity: 0, x: -8 }, visible: { opacity: 1, x: 0 } }}
              >
                <button
                  type="button"
                  className="timeline-item"
                  onClick={() => void onToggle(chapter.chapter_num, Boolean(chapter.text))}
                >
                  <span className="timeline-num">#{chapter.chapter_num.toString().padStart(2, '0')}</span>
                  <div className="timeline-info">
                    <div className="timeline-chapter-title">{chapter.title}</div>
                    <div className="timeline-meta">
                      <span className="timeline-score">{chapter.score.toFixed(1)}</span>
                      <span className="timeline-mood">{chapter.mood}</span>
                    </div>
                  </div>
                </button>
                <AnimatePresence initial={false}>
                  {isOpen && (
                    <motion.div
                      className="timeline-expanded"
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                    >
                      <div className="timeline-expanded-text">
                        {loading === chapter.chapter_num ? '正在加载章节正文...' : chapter.text || '暂无正文。'}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>
            )
          })}
        </motion.div>
      )}
    </section>
  )
}
