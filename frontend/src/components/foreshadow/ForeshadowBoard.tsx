import { useNovelStore } from '../../hooks/useNovelStore'
import { ForeshadowCard } from './ForeshadowCard'

export function ForeshadowBoard() {
  const foreshadows = useNovelStore((state) => state.foreshadows)

  return (
    <div className="foreshadow-board">
      {foreshadows.length === 0 ? (
        <div className="empty-card">蓝图完成后，这里会列出每条伏笔的埋设章、回收章与当前状态。</div>
      ) : (
        foreshadows.map((item) => <ForeshadowCard key={item.id} item={item} />)
      )}
    </div>
  )
}
