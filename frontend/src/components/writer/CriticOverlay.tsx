import { motion } from 'framer-motion'

import { useNovelStore } from '../../hooks/useNovelStore'

export function CriticOverlay() {
  const phase = useNovelStore((state) => state.phase)
  const latestReview = useNovelStore((state) => state.latestReview)

  if (phase !== 'critiquing' && phase !== 'rewriting') {
    return null
  }

  return (
    <motion.div
      className="critic-overlay"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <h3>{phase === 'critiquing' ? 'Critic 审稿中' : 'Writer 重写中'}</h3>
      {latestReview?.issues?.length ? (
        <ul>
          {latestReview.issues.slice(0, 3).map((issue, index) => (
            <li key={`${issue.type}-${index}`}>
              {issue.description}
            </li>
          ))}
        </ul>
      ) : (
        <p>正在核对人物一致性、伏笔回收与文风偏差。</p>
      )}
    </motion.div>
  )
}
