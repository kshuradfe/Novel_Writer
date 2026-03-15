import { create } from 'zustand'

import type {
  AgentPhase,
  Character,
  CompletedChapter,
  ConnectionState,
  CriticReview,
  ForeshadowItem,
  NovelStats,
  SSEEvent,
  TaskStatus,
  TaskStatusSnapshot,
} from '../types'

interface NovelStore {
  taskId: string | null
  taskStatus: TaskStatus
  phase: AgentPhase
  currentAgent: string
  title: string
  genre: string
  totalChapters: number
  currentChapter: number
  streamingText: string
  isStreaming: boolean
  streamSessionId: number
  foreshadows: ForeshadowItem[]
  characters: Character[]
  completedChapters: CompletedChapter[]
  stats: NovelStats
  latestReview: CriticReview | null
  errorMessage: string | null
  connectionState: ConnectionState
  setTaskId: (taskId: string | null) => void
  setConnectionState: (connectionState: ConnectionState) => void
  setChapterText: (chapterNum: number, text: string) => void
  hydrateFromStatus: (snapshot: TaskStatusSnapshot) => void
  handleSSEEvent: (event: SSEEvent) => void
  reset: () => void
}

const emptyStats: NovelStats = {
  total_chapters: 0,
  completed_chapters: 0,
  total_foreshadows: 0,
  resolved_foreshadows: 0,
  pending_foreshadows: 0,
  characters: 0,
}

const initialState = {
  taskId: null,
  taskStatus: 'pending' as TaskStatus,
  phase: 'idle' as AgentPhase,
  currentAgent: '',
  title: 'Novel Agent',
  genre: '',
  totalChapters: 0,
  currentChapter: 0,
  streamingText: '',
  isStreaming: false,
  streamSessionId: 0,
  foreshadows: [] as ForeshadowItem[],
  characters: [] as Character[],
  completedChapters: [] as CompletedChapter[],
  stats: emptyStats,
  latestReview: null as CriticReview | null,
  errorMessage: null as string | null,
  connectionState: 'disconnected' as ConnectionState,
}

export const useNovelStore = create<NovelStore>((set) => ({
  ...initialState,
  setTaskId: (taskId) => set({ taskId }),
  setConnectionState: (connectionState) => set({ connectionState }),
  setChapterText: (chapterNum, text) =>
    set((state) => ({
      completedChapters: state.completedChapters.map((chapter) =>
        chapter.chapter_num === chapterNum ? { ...chapter, text } : chapter,
      ),
    })),
  hydrateFromStatus: (snapshot) =>
    set((state) => ({
      taskId: snapshot.task_id,
      taskStatus: snapshot.status,
      phase: snapshot.phase,
      currentAgent: snapshot.current_agent,
      title: snapshot.title || state.title,
      genre: snapshot.genre,
      totalChapters: snapshot.total_chapters || snapshot.num_chapters,
      currentChapter: snapshot.current_chapter,
      streamingText: snapshot.streaming_text,
      isStreaming: snapshot.phase === 'writing' && snapshot.status === 'running',
      foreshadows: snapshot.foreshadows,
      characters: snapshot.characters,
      completedChapters: snapshot.completed_chapters,
      stats: snapshot.stats || emptyStats,
      latestReview: snapshot.latest_review,
      errorMessage: snapshot.error,
      streamSessionId: state.streamSessionId + 1,
    })),
  handleSSEEvent: (event) =>
    set((state) => {
      switch (event.type) {
        case 'architect_start':
          return {
            taskStatus: 'running',
            phase: 'architecting',
            currentAgent: 'Architect',
            errorMessage: null,
          }
        case 'architect_done':
          return {
            taskStatus: 'running',
            phase: 'writing',
            currentAgent: 'Writer',
            title: event.data.title,
            genre: event.data.genre,
            foreshadows: event.data.foreshadows,
            characters: event.data.characters,
            totalChapters: event.data.total_chapters,
            stats: event.data.stats,
          }
        case 'writing_start':
          return {
            taskStatus: 'running',
            phase: 'writing',
            currentAgent: 'Writer',
            currentChapter: event.data.chapter,
            totalChapters: event.data.total,
            streamingText: '',
            isStreaming: true,
            streamSessionId: state.streamSessionId + 1,
            errorMessage: null,
          }
        case 'writing_token':
          return {
            streamingText: state.streamingText + event.data.token,
            isStreaming: true,
          }
        case 'critic_start':
          return {
            phase: 'critiquing',
            currentAgent: 'Critic',
            currentChapter: event.data.chapter,
            isStreaming: false,
          }
        case 'critic_done':
          return {
            phase: 'critiquing',
            currentAgent: 'Critic',
            latestReview: event.data.review,
            isStreaming: false,
          }
        case 'rewriting':
          return {
            phase: 'rewriting',
            currentAgent: 'Writer',
            currentChapter: event.data.chapter,
            isStreaming: false,
          }
        case 'chapter_done': {
          const incoming: CompletedChapter = {
            chapter_num: event.data.chapter,
            title: event.data.title,
            score: event.data.score,
            resolved_foreshadows: event.data.resolved_foreshadows,
            mood: event.data.mood,
          }
          const completed = state.completedChapters.filter(
            (chapter) => chapter.chapter_num !== event.data.chapter,
          )
          completed.push(incoming)
          completed.sort((left, right) => left.chapter_num - right.chapter_num)
          return {
            phase: 'writing',
            currentAgent: 'Writer',
            streamingText: '',
            isStreaming: false,
            completedChapters: completed,
            foreshadows: event.data.foreshadows,
            characters: event.data.characters,
            stats: event.data.stats,
          }
        }
        case 'novel_complete':
          return {
            taskStatus: 'done',
            phase: 'done',
            currentAgent: 'Completed',
            isStreaming: false,
            stats: event.data.stats,
            streamingText: '',
          }
        case 'error':
          return {
            taskStatus: 'error',
            phase: 'idle',
            currentAgent: 'Error',
            isStreaming: false,
            errorMessage: event.data.message,
          }
        default:
          return state
      }
    }),
  reset: () => ({ ...initialState }),
}))
