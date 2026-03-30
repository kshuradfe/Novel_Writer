import { useEffect, useState } from 'react'

import { CenterPanel } from './components/layout/CenterPanel'
import { AgentMonitorModal } from './components/monitor/AgentMonitorModal'
import { RightPanel } from './components/layout/RightPanel'
import { Sidebar } from './components/layout/Sidebar'
import { TopBar } from './components/layout/TopBar'
import { useSSE } from './hooks/useSSE'
import { useNovelStore } from './hooks/useNovelStore'

const STORAGE_KEY = 'novel-agent-task-id'

export default function App() {
  const taskId = useNovelStore((state) => state.taskId)
  const phase = useNovelStore((state) => state.phase)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const reset = useNovelStore((state) => state.reset)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [showSetup, setShowSetup] = useState(() => !window.localStorage.getItem(STORAGE_KEY))

  useEffect(() => {
    const savedTaskId = window.localStorage.getItem(STORAGE_KEY)
    if (!savedTaskId) {
      return
    }

    let cancelled = false

    void fetch(`/api/status/${savedTaskId}`)
      .then((response) => {
        if (cancelled) {
          return
        }
        if (response.ok) {
          setTaskId(savedTaskId)
          setShowSetup(false)
        } else {
          window.localStorage.removeItem(STORAGE_KEY)
          setShowSetup(true)
        }
      })
      .catch(() => {
        if (cancelled) {
          return
        }
        window.localStorage.removeItem(STORAGE_KEY)
        setShowSetup(true)
      })

    return () => {
      cancelled = true
    }
  }, [setTaskId])

  useEffect(() => {
    if (taskId) {
      window.localStorage.setItem(STORAGE_KEY, taskId)
    } else {
      window.localStorage.removeItem(STORAGE_KEY)
    }
  }, [taskId])

  useEffect(() => {
    if (taskId && phase !== 'idle') {
      setShowSetup(false)
    }
  }, [taskId, phase])

  useSSE(taskId)

  const handleNewStory = () => {
    window.localStorage.removeItem(STORAGE_KEY)
    reset()
    setShowSetup(true)
    setSidebarOpen(false)
  }

  const handleTaskOpened = () => {
    setShowSetup(false)
    setSidebarOpen(false)
  }

  const handleTaskStarted = () => {
    setShowSetup(false)
    setSidebarOpen(false)
  }

  return (
    <>
      <div className="app-shell">
        <TopBar
          onNewStory={handleNewStory}
          onToggleSidebar={() => setSidebarOpen((current) => !current)}
        />
        <Sidebar
          open={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          onNewStory={handleNewStory}
          onTaskOpened={handleTaskOpened}
        />
        <div className="main-area">
          <CenterPanel showSetup={showSetup} onStart={handleTaskStarted} />
          <RightPanel />
        </div>
      </div>
      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close sidebar"
        />
      )}
      <AgentMonitorModal />
    </>
  )
}
