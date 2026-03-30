import { create } from 'zustand'

import type {
  ActivityLogEntry,
  AgentInvocation,
  AgentPhase,
  Character,
  CompletedChapter,
  ConnectionState,
  CraftResearch,
  CriticReview,
  ForeshadowItem,
  NovelStats,
  SceneEntry,
  SSEEvent,
  StoryAnalysis,
  TaskStatus,
  TaskStatusSnapshot,
} from '../types'

interface NovelStore {
  taskId: string | null
  taskStatus: TaskStatus
  phase: AgentPhase
  currentAgent: string
  statusMessage: string
  premise: string
  styleHint: string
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
  storyAnalysis: StoryAnalysis | null
  craftResearch: CraftResearch | null
  researchNotesPath: string | null
  stats: NovelStats
  latestReview: CriticReview | null
  latestSceneEntry: SceneEntry | null
  agentLogs: Record<string, AgentInvocation[]>
  isMonitorOpen: boolean
  errorMessage: string | null
  connectionState: ConnectionState
  activityLog: ActivityLogEntry[]
  createdAt: string | null
  updatedAt: string | null
  setTaskId: (taskId: string | null) => void
  setConnectionState: (connectionState: ConnectionState) => void
  setChapterText: (chapterNum: number, text: string) => void
  setMonitorOpen: (open: boolean) => void
  setTaskMissing: (message: string) => void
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
  statusMessage: '在左侧打开已有任务，或新建一个故事开始创作。',
  premise: '',
  styleHint: '',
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
  storyAnalysis: null as StoryAnalysis | null,
  craftResearch: null as CraftResearch | null,
  researchNotesPath: null as string | null,
  stats: emptyStats,
  latestReview: null as CriticReview | null,
  latestSceneEntry: null as SceneEntry | null,
  agentLogs: {} as Record<string, AgentInvocation[]>,
  isMonitorOpen: false,
  errorMessage: null as string | null,
  connectionState: 'disconnected' as ConnectionState,
  activityLog: [] as ActivityLogEntry[],
  createdAt: null as string | null,
  updatedAt: null as string | null,
}

function appendActivity(
  current: ActivityLogEntry[],
  message: string,
  type: string,
  time = new Date().toISOString(),
): ActivityLogEntry[] {
  return [...current, { message, type, time }].slice(-12)
}

const AGENT_NAMES: Record<string, string> = {
  analysis_start: 'Analyzer',
  analysis_done: 'Analyzer',
  research_start: 'Researcher',
  research_done: 'Researcher',
  architect_start: 'Architect',
  architect_done: 'Architect',
  writing_start: 'Writer',
  scene_entry_done: 'Writer',
  critic_start: 'Critic',
  critic_done: 'Critic',
  rewriting: 'Writer',
  chapter_done: 'Writer',
  novel_complete: 'Completed',
  error: 'Error',
}

function trackAgentInvocation(
  logs: Record<string, AgentInvocation[]>,
  eventType: string,
  eventData: Record<string, unknown> | undefined,
  streamingToken?: string,
): Record<string, AgentInvocation[]> {
  const agentName = AGENT_NAMES[eventType]
  if (!agentName) return logs

  const now = new Date().toISOString()
  const updated = { ...logs }
  const current = updated[agentName] ? [...updated[agentName]] : []

  switch (eventType) {
    case 'analysis_start':
    case 'research_start':
    case 'architect_start':
    case 'writing_start':
    case 'rewriting':
    case 'critic_start': {
      const invocation: AgentInvocation = {
        id: crypto.randomUUID(),
        agentName,
        phase: (eventData as { phase?: AgentPhase } | undefined)?.phase ?? 'idle',
        status: 'running',
        startTime: now,
        output: {},
      }
      current.push(invocation)
      updated[agentName] = current
      break
    }
    case 'scene_entry_done':
    case 'analysis_done':
    case 'research_done':
    case 'architect_done':
    case 'critic_done':
    case 'chapter_done':
    case 'novel_complete': {
      if (current.length > 0) {
        const last = { ...current[current.length - 1] }
        last.status = 'done'
        last.endTime = now
        last.output = (eventData as Record<string, unknown>) ?? {}
        current[current.length - 1] = last
        updated[agentName] = current
      }
      break
    }
    case 'writing_token': {
      if (streamingToken && current.length > 0) {
        const last = { ...current[current.length - 1] }
        last.streamingText = (last.streamingText ?? '') + streamingToken
        current[current.length - 1] = last
        updated[agentName] = current
      }
      break
    }
    case 'error': {
      if (current.length > 0) {
        const last = { ...current[current.length - 1] }
        last.status = 'error'
        last.endTime = now
        last.errorMessage = (eventData as { message?: string })?.message
        current[current.length - 1] = last
        updated[agentName] = current
      }
      break
    }
  }
  return updated
}

function eventMessage(event: SSEEvent): string | null {
  switch (event.type) {
    case 'analysis_start':
      return 'Analyzer 正在判断故事形式与读者契约。'
    case 'analysis_done':
      return '故事定位分析完成，开始研究该类型的写作技巧。'
    case 'research_start':
      return 'Researcher 正在联网检索相关写作技巧与常见失误。'
    case 'research_done':
      return '外部写作研究完成，接下来进入蓝图规划。'
    case 'architect_start':
      return 'Architect 正在规划全书蓝图。'
    case 'architect_done':
      return '蓝图已完成，Writer 即将开始正文创作。'
    case 'writing_start':
      return `Writer 正在撰写第 ${event.data.chapter} 章。`
    case 'scene_entry_done':
      return `已为第 ${event.data.chapter} 章生成创作入口。`
    case 'critic_start':
      return `Critic 正在审阅第 ${event.data.chapter} 章。`
    case 'critic_done':
      return `Critic 已完成第 ${event.data.chapter} 章审阅。`
    case 'rewriting':
      return `第 ${event.data.chapter} 章触发重写，准备第 ${event.data.attempt + 1} 次尝试。`
    case 'chapter_done':
      return `第 ${event.data.chapter} 章已完成并归档。`
    case 'novel_complete':
      return '整部小说已生成完成。'
    case 'error':
      return '任务发生错误，请查看详细错误信息。'
    default:
      return null
  }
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
  setMonitorOpen: (open) => set({ isMonitorOpen: open }),
  setTaskMissing: (message) =>
    set(() => ({
      ...initialState,
      statusMessage: message,
      errorMessage: message,
      updatedAt: new Date().toISOString(),
    })),
  hydrateFromStatus: (snapshot) =>
    set((state) => ({
      taskId: snapshot.task_id,
      taskStatus: snapshot.status,
      phase: snapshot.phase,
      currentAgent: snapshot.current_agent,
      statusMessage: snapshot.status_message || state.statusMessage,
      premise: snapshot.premise,
      styleHint: snapshot.style_hint,
      title: snapshot.title || 'Novel Agent',
      genre: snapshot.genre,
      totalChapters: snapshot.total_chapters || snapshot.num_chapters,
      currentChapter: snapshot.current_chapter,
      streamingText: snapshot.streaming_text,
      isStreaming: snapshot.phase === 'writing' && snapshot.status === 'running',
      foreshadows: snapshot.foreshadows,
      characters: snapshot.characters,
      completedChapters: snapshot.completed_chapters,
      storyAnalysis: snapshot.story_analysis || null,
      craftResearch: snapshot.craft_research || null,
      researchNotesPath: snapshot.research_notes_path || null,
      stats: snapshot.stats || emptyStats,
      latestReview: snapshot.latest_review,
      errorMessage: snapshot.error,
      activityLog: snapshot.activity_log?.length ? snapshot.activity_log : state.activityLog,
      createdAt: snapshot.created_at || state.createdAt,
      updatedAt: snapshot.updated_at || state.updatedAt,
      streamSessionId: state.streamSessionId + 1,
    })),
  handleSSEEvent: (event) =>
    set((state) => {
      const message = eventMessage(event)
      const activityLog = message
        ? appendActivity(state.activityLog, message, event.type)
        : state.activityLog
      const updatedAt = new Date().toISOString()

      switch (event.type) {
        case 'analysis_start':
          return {
            taskStatus: 'running',
            phase: 'analyzing',
            currentAgent: 'Analyzer',
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'analysis_start', {}),
            errorMessage: null,
            updatedAt,
          }
        case 'analysis_done':
          return {
            taskStatus: 'running',
            phase: 'analyzing',
            currentAgent: 'Analyzer',
            storyAnalysis: event.data.story_analysis,
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'analysis_done', event.data as Record<string, unknown>),
            updatedAt,
          }
        case 'research_start':
          return {
            taskStatus: 'running',
            phase: 'researching',
            currentAgent: 'Researcher',
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'research_start', { phase: 'researching' }),
            updatedAt,
          }
        case 'research_done':
          return {
            taskStatus: 'running',
            phase: 'researching',
            currentAgent: 'Researcher',
            storyAnalysis: event.data.story_analysis,
            craftResearch: event.data.craft_research,
            researchNotesPath: event.data.research_notes_path,
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'research_done', event.data as Record<string, unknown>),
            updatedAt,
          }
        case 'architect_start':
          return {
            taskStatus: 'running',
            phase: 'architecting',
            currentAgent: 'Architect',
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'architect_start', { phase: 'architecting' }),
            errorMessage: null,
            updatedAt,
          }
        case 'architect_done':
          return {
            taskStatus: 'running',
            phase: 'writing',
            currentAgent: 'Writer',
            statusMessage: message ?? state.statusMessage,
            title: event.data.title,
            genre: event.data.genre,
            foreshadows: event.data.foreshadows,
            characters: event.data.characters,
            totalChapters: event.data.total_chapters,
            stats: event.data.stats,
            storyAnalysis: event.data.story_analysis ?? state.storyAnalysis,
            craftResearch: event.data.craft_research ?? state.craftResearch,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'architect_done', event.data as Record<string, unknown>),
            updatedAt,
          }
        case 'writing_start':
          return {
            taskStatus: 'running',
            phase: 'writing',
            currentAgent: 'Writer',
            currentChapter: event.data.chapter,
            totalChapters: event.data.total,
            statusMessage: message ?? state.statusMessage,
            streamingText: '',
            isStreaming: true,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'writing_start', { phase: 'writing' }),
            updatedAt,
            streamSessionId: state.streamSessionId + 1,
            errorMessage: null,
          }
        case 'writing_token':
          return {
            streamingText: state.streamingText + event.data.token,
            isStreaming: true,
            agentLogs: trackAgentInvocation(state.agentLogs, 'writing_token', {}, event.data.token),
            updatedAt,
          }
        case 'scene_entry_done':
          return {
            latestSceneEntry: event.data.scene_entry,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'scene_entry_done', event.data as Record<string, unknown>),
            updatedAt,
          }
        case 'critic_start':
          return {
            phase: 'critiquing',
            currentAgent: 'Critic',
            currentChapter: event.data.chapter,
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'critic_start', { phase: 'critiquing' }),
            isStreaming: false,
            updatedAt,
          }
        case 'critic_done':
          return {
            phase: 'critiquing',
            currentAgent: 'Critic',
            statusMessage: message ?? state.statusMessage,
            latestReview: event.data.review,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'critic_done', event.data as Record<string, unknown>),
            isStreaming: false,
            updatedAt,
          }
        case 'rewriting':
          return {
            phase: 'rewriting',
            currentAgent: 'Writer',
            currentChapter: event.data.chapter,
            statusMessage: message ?? state.statusMessage,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'rewriting', { phase: 'rewriting' }),
            isStreaming: false,
            updatedAt,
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
            currentChapter: event.data.chapter,
            statusMessage: message ?? state.statusMessage,
            streamingText: '',
            isStreaming: false,
            completedChapters: completed,
            foreshadows: event.data.foreshadows,
            characters: event.data.characters,
            stats: event.data.stats,
            storyAnalysis: event.data.story_analysis ?? state.storyAnalysis,
            craftResearch: event.data.craft_research ?? state.craftResearch,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'chapter_done', event.data as Record<string, unknown>),
            updatedAt,
          }
        }
        case 'novel_complete':
          return {
            taskStatus: 'done',
            phase: 'done',
            currentAgent: 'Completed',
            statusMessage: message ?? state.statusMessage,
            isStreaming: false,
            stats: event.data.stats,
            streamingText: '',
            storyAnalysis: event.data.story_analysis ?? state.storyAnalysis,
            craftResearch: event.data.craft_research ?? state.craftResearch,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'novel_complete', event.data as Record<string, unknown>),
            updatedAt,
          }
        case 'error':
          return {
            taskStatus: 'error',
            phase: 'idle',
            currentAgent: 'Error',
            statusMessage: message ?? state.statusMessage,
            isStreaming: false,
            errorMessage: event.data.message,
            activityLog,
            agentLogs: trackAgentInvocation(state.agentLogs, 'error', event.data as Record<string, unknown>),
            updatedAt,
          }
        default:
          return state
      }
    }),
  reset: () => ({ ...initialState }),
}))
