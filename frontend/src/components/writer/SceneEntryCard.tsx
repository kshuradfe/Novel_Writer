import { AnimatePresence, motion } from 'framer-motion'
import { useNovelStore } from '../../hooks/useNovelStore'

export function SceneEntryCard() {
  const sceneEntry = useNovelStore((state) => state.latestSceneEntry)
  const phase = useNovelStore((state) => state.phase)
  const currentChapter = useNovelStore((state) => state.currentChapter)

  if (!sceneEntry || phase !== 'writing') {
    return null
  }

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -8 }}
        transition={{ duration: 0.22 }}
        className="scene-entry-card"
      >
        <div className="scene-entry-header">
          <span className="scene-entry-tag">场景入口</span>
          <span className="scene-entry-chapter">第{currentChapter}章</span>
        </div>

        {sceneEntry.opening_sensory_anchor && (
          <div className="scene-entry-section">
            <span className="scene-entry-label">感官锚点</span>
            <p className="scene-entry-text">{sceneEntry.opening_sensory_anchor}</p>
          </div>
        )}

        {sceneEntry.first_line_candidates && sceneEntry.first_line_candidates.length > 0 && (
          <div className="scene-entry-section">
            <span className="scene-entry-label">候选首句</span>
            <ul className="scene-entry-candidates">
              {sceneEntry.first_line_candidates.map((line, i) => (
                <li key={i} className="scene-entry-candidate">
                  {line}
                </li>
              ))}
            </ul>
          </div>
        )}

        {sceneEntry.chapter_key_image && (
          <div className="scene-entry-section">
            <span className="scene-entry-label">章节意象</span>
            <p className="scene-entry-text scene-entry-image">{sceneEntry.chapter_key_image}</p>
          </div>
        )}
      </motion.div>
    </AnimatePresence>
  )
}
