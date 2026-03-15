import { useEffect } from 'react'

import { CharacterPanel } from './components/character/CharacterPanel'
import { CenterPanel } from './components/layout/CenterPanel'
import { LeftPanel } from './components/layout/LeftPanel'
import { RightPanel } from './components/layout/RightPanel'
import { TopBar } from './components/layout/TopBar'
import { useSSE } from './hooks/useSSE'
import { useNovelStore } from './hooks/useNovelStore'

const STORAGE_KEY = 'novel-agent-task-id'

export default function App() {
  const taskId = useNovelStore((state) => state.taskId)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const reset = useNovelStore((state) => state.reset)

  useEffect(() => {
    const savedTaskId = window.localStorage.getItem(STORAGE_KEY)
    if (savedTaskId) {
      setTaskId(savedTaskId)
    }
  }, [setTaskId])

  useEffect(() => {
    if (taskId) {
      window.localStorage.setItem(STORAGE_KEY, taskId)
    } else {
      window.localStorage.removeItem(STORAGE_KEY)
    }
  }, [taskId])

  useSSE(taskId)

  const jumpTo = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  const handleCreateNew = () => {
    reset()
    jumpTo('task-composer')
  }

  return (
    <div className="app-shell">
      <TopBar onCreateNew={handleCreateNew} onBrowseTasks={() => jumpTo('task-list')} />
      <div className="workspace">
        <LeftPanel />
        <CenterPanel />
        <RightPanel>
          <CharacterPanel />
        </RightPanel>
      </div>
    </div>
  )
}
