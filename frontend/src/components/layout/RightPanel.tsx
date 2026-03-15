import { CharacterPanel } from '../character/CharacterPanel'
import { ForeshadowBoard } from '../foreshadow/ForeshadowBoard'
import { ForeshadowRing } from '../foreshadow/ForeshadowRing'
import { StatusBoard } from './StatusBoard'

export function RightPanel() {
  return (
    <aside className="info-column">
      <StatusBoard />
      <section className="info-section scrollable">
        <div className="info-label">Foreshadow</div>
        <ForeshadowRing />
        <ForeshadowBoard />
      </section>
      <section className="info-section scrollable">
        <div className="info-label">Characters</div>
        <CharacterPanel />
      </section>
    </aside>
  )
}
