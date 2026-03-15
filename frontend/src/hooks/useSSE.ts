import { useEffect } from 'react'

import type { SSEEvent, TaskStatusSnapshot } from '../types'
import { useNovelStore } from './useNovelStore'

const MAX_RETRIES = 5
const RETRY_DELAY_MS = 1000

async function fetchStatus(taskId: string): Promise<TaskStatusSnapshot> {
  const response = await fetch(`/api/status/${taskId}`)
  if (!response.ok) {
    throw new Error(`Failed to fetch task status: ${response.status}`)
  }
  return response.json()
}

export function useSSE(taskId: string | null) {
  const hydrateFromStatus = useNovelStore((state) => state.hydrateFromStatus)
  const handleSSEEvent = useNovelStore((state) => state.handleSSEEvent)
  const setConnectionState = useNovelStore((state) => state.setConnectionState)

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
        hydrateFromStatus(snapshot)
        if (snapshot.status === 'done' || snapshot.status === 'error' || snapshot.status === 'interrupted') {
          setConnectionState('disconnected')
          return
        }

        source = new EventSource(`/api/stream/${taskId}`)

        const bind = <T extends SSEEvent['type']>(type: T) => {
          source?.addEventListener(type, (message) => {
            const payload = (message as MessageEvent).data
            if (typeof payload !== 'string' || payload.length === 0) {
              return
            }
            try {
              const data = JSON.parse(payload)
              handleSSEEvent({ type, data } as SSEEvent)
            } catch {
              // Ignore non-task EventSource errors; source.onerror handles reconnects.
            }
          })
        }

        bind('architect_done')
        bind('writing_start')
        bind('writing_token')
        bind('critic_start')
        bind('critic_done')
        bind('rewriting')
        bind('chapter_done')
        bind('novel_complete')
        bind('error')

        source.addEventListener('architect_start', () => {
          handleSSEEvent({ type: 'architect_start' })
        })

        source.onopen = () => {
          retryCount = 0
          setConnectionState('connected')
        }

        source.onerror = async () => {
          source?.close()
          if (disposed) {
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
      } catch {
        if (disposed) {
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
  }, [taskId, hydrateFromStatus, handleSSEEvent, setConnectionState])
}
