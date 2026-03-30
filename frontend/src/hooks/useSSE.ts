import { useEffect } from 'react'

import type { SSEEvent, TaskStatusSnapshot } from '../types'
import { useNovelStore } from './useNovelStore'

const MAX_RETRIES = 5
const RETRY_DELAY_MS = 1000

class HttpError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function fetchStatus(taskId: string): Promise<TaskStatusSnapshot> {
  const response = await fetch(`/api/status/${taskId}`)
  if (!response.ok) {
    throw new HttpError(response.status, `Failed to fetch task status: ${response.status}`)
  }
  return response.json()
}

export function useSSE(taskId: string | null) {
  const hydrateFromStatus = useNovelStore((state) => state.hydrateFromStatus)
  const handleSSEEvent = useNovelStore((state) => state.handleSSEEvent)
  const setConnectionState = useNovelStore((state) => state.setConnectionState)
  const setTaskMissing = useNovelStore((state) => state.setTaskMissing)

  useEffect(() => {
    if (!taskId) {
      setConnectionState('disconnected')
      return
    }

    let disposed = false
    let source: EventSource | null = null
    let retryCount = 0

    const openStream = async (isReconnect: boolean) => {
      try {
        setConnectionState(isReconnect ? 'reconnecting' : 'connecting')

        const snapshot = await fetchStatus(taskId)

        if (disposed) {
          return
        }

        const currentTaskId = useNovelStore.getState().taskId
        if (currentTaskId !== taskId) {
          return
        }

        hydrateFromStatus(snapshot)

        if (snapshot.status === 'done' || snapshot.status === 'error' || snapshot.status === 'interrupted') {
          setConnectionState('disconnected')
          return
        }

        source = new EventSource(`/api/stream/${taskId}`)

        const bind = <T extends SSEEvent['type']>(type: T) => {
          source?.addEventListener(type, (message) => {
            if (useNovelStore.getState().taskId !== taskId) {
              return
            }

            const payload = (message as MessageEvent).data
            if (typeof payload !== 'string' || payload.length === 0) {
              return
            }

            try {
              const data = JSON.parse(payload)
              handleSSEEvent({ type, data } as SSEEvent)
            } catch {
              // Ignore malformed payloads and let the next status sync recover.
            }
          })
        }

        bind('analysis_done')
        bind('research_done')
        bind('architect_done')
        bind('writing_start')
        bind('scene_entry_done')
        bind('writing_token')
        bind('critic_start')
        bind('critic_done')
        bind('rewriting')
        bind('chapter_done')
        bind('novel_complete')
        bind('error')

        source.addEventListener('analysis_start', () => {
          if (useNovelStore.getState().taskId !== taskId) {
            return
          }
          handleSSEEvent({ type: 'analysis_start' })
        })

        source.addEventListener('research_start', () => {
          if (useNovelStore.getState().taskId !== taskId) {
            return
          }
          handleSSEEvent({ type: 'research_start' })
        })

        source.addEventListener('architect_start', () => {
          if (useNovelStore.getState().taskId !== taskId) {
            return
          }
          handleSSEEvent({ type: 'architect_start' })
        })

        source.onopen = () => {
          if (useNovelStore.getState().taskId !== taskId) {
            source?.close()
            return
          }
          retryCount = 0
          setConnectionState('connected')
        }

        source.onerror = () => {
          source?.close()
          if (disposed) {
            return
          }
          if (useNovelStore.getState().taskId !== taskId) {
            return
          }
          if (retryCount >= MAX_RETRIES) {
            setConnectionState('disconnected')
            return
          }
          retryCount += 1
          setConnectionState('reconnecting')
          window.setTimeout(() => {
            void openStream(true)
          }, RETRY_DELAY_MS)
        }
      } catch (error) {
        if (disposed) {
          return
        }
        if (useNovelStore.getState().taskId !== taskId) {
          return
        }

        if (error instanceof HttpError && error.status === 404) {
          setConnectionState('disconnected')
          setTaskMissing('未找到之前保存的任务，可能已被清理。请新建故事，或从最近任务中重新打开。')
          return
        }

        if (retryCount >= MAX_RETRIES) {
          setConnectionState('disconnected')
          return
        }

        retryCount += 1
        window.setTimeout(() => {
          void openStream(true)
        }, RETRY_DELAY_MS)
      }
    }

    void openStream(false)

    return () => {
      disposed = true
      source?.close()
      setConnectionState('disconnected')
    }
  }, [taskId, hydrateFromStatus, handleSSEEvent, setConnectionState, setTaskMissing])
}
