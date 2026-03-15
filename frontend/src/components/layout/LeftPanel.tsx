import { ForeshadowBoard } from '../foreshadow/ForeshadowBoard'
import { ForeshadowRing } from '../foreshadow/ForeshadowRing'
import { TaskComposer } from '../tasks/TaskComposer'
import { TaskListPanel } from '../tasks/TaskListPanel'

export function LeftPanel() {
  return (
    <aside className="panel panel-left">
      <div className="panel-stack">
        <TaskComposer />
        <TaskListPanel />

        <section className="workspace-card">
          <div className="workspace-header">
            <div>
              <div className="eyebrow">Foreshadow</div>
              <h3>伏笔概览</h3>
            </div>
          </div>
          <ForeshadowRing />
          <ForeshadowBoard />
        </section>
      </div>
    </aside>
  )
}
