import { useNovelStore } from '../../hooks/useNovelStore'
import { ForeshadowCard } from './ForeshadowCard'

export function ForeshadowBoard() {
  const foreshadows = useNovelStore((state) => state.foreshadows)

  return (
    <div className="foreshadow-board">
      {foreshadows.length === 0 ? (
        <div className="empty-card">蓝图生成后，伏笔会在这里出现。</div>
      ) : (
        foreshadows.map((item) => <ForeshadowCard key={item.id} item={item} />)
      )}
    </div>
  )
}
