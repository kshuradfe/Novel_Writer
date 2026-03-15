import type { PropsWithChildren } from 'react'

export function RightPanel({ children }: PropsWithChildren) {
  return (
    <aside className="panel panel-right">
      <div className="panel-header">
        <h2>人物档案</h2>
      </div>
      {children}
    </aside>
  )
}
