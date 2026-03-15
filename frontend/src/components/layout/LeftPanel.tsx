import { ForeshadowBoard } from '../foreshadow/ForeshadowBoard'
import { ForeshadowRing } from '../foreshadow/ForeshadowRing'

export function LeftPanel() {
  return (
    <aside className="panel panel-left">
      <div className="panel-header">
        <h2>伏笔板</h2>
      </div>
      <ForeshadowRing />
      <ForeshadowBoard />
    </aside>
  )
}
