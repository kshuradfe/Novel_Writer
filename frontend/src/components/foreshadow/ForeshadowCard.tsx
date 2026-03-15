import { motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'

import type { ForeshadowItem } from '../../types'

const stampVariants = {
  hidden: { scale: 1.5, rotate: -10, opacity: 0 },
  visible: {
    scale: 1,
    rotate: 3,
    opacity: 1,
    transition: { type: 'spring', stiffness: 300, damping: 20 },
  },
}

export function ForeshadowCard({ item }: { item: ForeshadowItem }) {
  const prevResolved = useRef(item.resolved)
  const [animateStamp, setAnimateStamp] = useState(false)

  useEffect(() => {
    if (!prevResolved.current && item.resolved) {
      setAnimateStamp(true)
    }
    prevResolved.current = item.resolved
  }, [item.resolved])

  return (
    <motion.div
      className={`foreshadow-card ${item.resolved ? 'resolved' : ''}`}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: item.resolved ? 0.55 : 1, y: 0 }}
      transition={{ duration: 0.25 }}
    >
      <span className={`foreshadow-accent ${item.resolved ? 'done' : ''}`} />
      <div className="foreshadow-card-body">
        <div className="mono">{item.id}</div>
        <p>{item.content}</p>
        <small>
          埋设：第 {item.planted_chapter} 章 | 回收：第 {item.resolve_chapter} 章
        </small>
      </div>
      {item.resolved && (
        <motion.span
          className="stamp"
          variants={stampVariants}
          initial={animateStamp ? 'hidden' : false}
          animate="visible"
        >
          ✓
        </motion.span>
      )}
    </motion.div>
  )
}
