import { motion } from 'framer-motion'

import { useNovelStore } from '../../hooks/useNovelStore'

export function ForeshadowRing() {
  const stats = useNovelStore((state) => state.stats)
  const total = stats.total_foreshadows || 0
  const resolved = stats.resolved_foreshadows || 0
  const percent = total === 0 ? 0 : Math.min(100, (resolved / total) * 100)

  return (
    <div className="foreshadow-progress">
      <div className="foreshadow-header">
        <div className="foreshadow-progress-text">
          <strong>{resolved}</strong> / {total || 0}
        </div>
      </div>
      <div className="foreshadow-bar">
        <motion.div className="foreshadow-bar-fill" animate={{ width: `${percent}%` }} transition={{ duration: 0.4 }} />
      </div>
    </div>
  )
}
