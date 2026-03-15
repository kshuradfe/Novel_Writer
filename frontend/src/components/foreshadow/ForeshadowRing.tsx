import { motion } from 'framer-motion'

import { useNovelStore } from '../../hooks/useNovelStore'

const radius = 40
const circumference = 2 * Math.PI * radius

export function ForeshadowRing() {
  const stats = useNovelStore((state) => state.stats)
  const total = Math.max(stats.total_foreshadows, 1)
  const resolved = stats.resolved_foreshadows
  const progress = resolved / total
  const offset = circumference * (1 - progress)

  return (
    <div className="ring-card">
      <svg className="foreshadow-ring" viewBox="0 0 120 120" aria-label="Foreshadow progress">
        <circle cx="60" cy="60" r={radius} className="ring-bg" />
        <motion.circle
          cx="60"
          cy="60"
          r={radius}
          className="ring-progress"
          strokeDasharray={circumference}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.35 }}
        />
      </svg>
      <div className="ring-meta">
        <strong>{resolved}</strong>
        <span>/ {stats.total_foreshadows}</span>
        <p>已回收伏笔</p>
      </div>
    </div>
  )
}
