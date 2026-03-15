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
    <section className="history-card">
      <div className="stream-header">
        <h2>历史章节</h2>
        <span className="mono">{completedChapters.length}</span>
      </div>
      <div className="chapter-list">
        {completedChapters.length === 0 && (
          <div className="empty-card">章节完成后会在这里归档，点击条目即可展开查看整章正文。</div>
        )}
        {completedChapters.map((chapter) => {
          const isOpen = expanded === chapter.chapter_num
          return (
            <motion.article className="chapter-item" key={chapter.chapter_num} layout>
              <button
                className="chapter-summary"
                onClick={() => void onToggle(chapter.chapter_num, Boolean(chapter.text))}
              >
                <span className="mono">#{chapter.chapter_num.toString().padStart(2, '0')}</span>
                <strong>{chapter.title}</strong>
                <span className="badge">评分 {chapter.score.toFixed(1)}</span>
                <span className="badge">回收 {chapter.resolved_foreshadows.length}</span>
              </button>
              <AnimatePresence initial={false}>
                {isOpen && (
                  <motion.div
                    className="chapter-detail"
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                  >
                    <p className="chapter-mood">本章基调：{chapter.mood}</p>
                    <div className="chapter-text">
                      {loading === chapter.chapter_num ? '正在加载章节正文...' : chapter.text || '暂无内容'}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.article>
          )
        })}
      </div>
    </section>
  )
}
