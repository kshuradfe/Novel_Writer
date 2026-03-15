import { motion } from 'framer-motion'

import { useNovelStore } from '../../hooks/useNovelStore'

export function CriticOverlay() {
  const phase = useNovelStore((state) => state.phase)
  const latestReview = useNovelStore((state) => state.latestReview)

  if (phase !== 'critiquing' && phase !== 'rewriting') {
    return null
  }

  return (
    <motion.div className="review-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className="review-badge">
        {phase === 'critiquing' ? 'Critic 审稿中' : 'Writer 重写中'}
        {latestReview?.issues?.[0] && <span className="review-hint"> · {latestReview.issues[0].type}</span>}
      </div>
    </motion.div>
  )
}
