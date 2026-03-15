import { useNovelStore } from '../../hooks/useNovelStore'
import { ForeshadowCard } from './ForeshadowCard'

export function ForeshadowBoard() {
  const foreshadows = useNovelStore((state) => state.foreshadows)

  if (foreshadows.length === 0) {
    return <div className="info-empty">蓝图完成后，这里会列出伏笔的埋设与回收进度。</div>
  }

  return (
    <div className="foreshadow-list">
      {foreshadows.map((item) => (
        <ForeshadowCard key={item.id} item={item} />
      ))}
    </div>
  )
}
