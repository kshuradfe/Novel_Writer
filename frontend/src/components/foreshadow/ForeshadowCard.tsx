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
    <div className="foreshadow-item">
      <span className={`foreshadow-dot ${item.resolved ? 'resolved' : ''}`} />
      <span className="foreshadow-id">{item.id}</span>
      <div className="foreshadow-copy">
        <div className="foreshadow-content">{item.content}</div>
        <div className="foreshadow-meta">
          第 {item.planted_chapter} 章埋设 · 第 {item.resolve_chapter} 章回收
        </div>
      </div>
      {item.resolved && (
        <motion.span className="foreshadow-stamp" variants={stampVariants} initial={animateStamp ? 'hidden' : false} animate="visible">
          ✓
        </motion.span>
      )}
    </div>
  )
}
