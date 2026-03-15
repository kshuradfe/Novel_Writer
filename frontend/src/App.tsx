import { AnimatePresence, motion } from 'framer-motion'
import { useEffect } from 'react'

import { CharacterPanel } from './components/character/CharacterPanel'
import { LeftPanel } from './components/layout/LeftPanel'
import { RightPanel } from './components/layout/RightPanel'
import { TopBar } from './components/layout/TopBar'
import { SetupScreen } from './components/setup/SetupScreen'
import { CenterPanel } from './components/layout/CenterPanel'
import { useSSE } from './hooks/useSSE'
import { useNovelStore } from './hooks/useNovelStore'

const STORAGE_KEY = 'novel-agent-task-id'

export default function App() {
  const taskId = useNovelStore((state) => state.taskId)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const phase = useNovelStore((state) => state.phase)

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

  return (
    <>
      <div className="app-shell">
        <TopBar />
        <div className="workspace">
          <LeftPanel />
          <CenterPanel />
          <RightPanel>
            <CharacterPanel />
          </RightPanel>
        </div>
      </div>
      <AnimatePresence>
        {phase === 'idle' && !taskId && (
          <motion.div
            className="setup-overlay"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <SetupScreen />
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}
