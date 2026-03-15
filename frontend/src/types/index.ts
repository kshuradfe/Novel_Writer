export interface ForeshadowItem {
  id: string
  content: string
  planted_chapter: number
  resolve_chapter: number
  how_to_plant?: string
  how_to_resolve?: string
  resolved: boolean
  resolve_note?: string
}

export interface Character {
  name: string
  traits: string[]
  background: string
  arc: string
  current_state: string
}

export interface CompletedChapter {
  chapter_num: number
  title: string
  text?: string
  score: number
  resolved_foreshadows: string[]
  mood: string
}

export interface Issue {
  type: 'character' | 'foreshadow' | 'logic' | 'style' | 'timeline'
  severity: 'minor' | 'major'
  location?: string
  description: string
  suggestion: string
}

export interface CriticReview {
  pass: boolean
  score: number
  issues: Issue[]
  resolved_foreshadows: string[]
  unresolved_expected?: string[]
  accidental_new_foreshadows?: string[]
  praise?: string
}

export interface NovelStats {
  total_chapters: number
  completed_chapters: number
  total_foreshadows: number
  resolved_foreshadows: number
  pending_foreshadows: number
  characters: number
}

export interface ActivityLogEntry {
  time: string
  message: string
  type: string
}

export interface TaskSummary {
  task_id: string
  title: string
  premise_preview: string
  status: TaskStatus
  phase: AgentPhase
  current_agent: string
  current_chapter: number
  total_chapters: number
  updated_at?: string
  created_at?: string
  error?: string | null
}

export type AgentPhase =
  | 'idle'
  | 'architecting'
  | 'writing'
  | 'critiquing'
  | 'rewriting'
  | 'done'

export type TaskStatus = 'pending' | 'running' | 'done' | 'error' | 'interrupted'

export type ConnectionState = 'disconnected' | 'connecting' | 'connected' | 'reconnecting'

export type SSEEvent =
  | { type: 'architect_start' }
  | {
      type: 'architect_done'
      data: {
        title: string
        genre: string
        foreshadows: ForeshadowItem[]
        characters: Character[]
        total_chapters: number
        stats: NovelStats
      }
    }
  | { type: 'writing_start'; data: { chapter: number; total: number; attempt?: number } }
  | { type: 'writing_token'; data: { token: string } }
  | { type: 'critic_start'; data: { chapter: number } }
  | { type: 'critic_done'; data: { review: CriticReview; chapter: number } }
  | { type: 'rewriting'; data: { chapter: number; attempt: number; issues: Issue[] } }
  | {
      type: 'chapter_done'
      data: {
        chapter: number
        title: string
        score: number
        resolved_foreshadows: string[]
        characters: Character[]
        foreshadows: ForeshadowItem[]
        mood: string
        stats: NovelStats
      }
    }
  | { type: 'novel_complete'; data: { stats: NovelStats; export_url: string } }
  | { type: 'error'; data: { message: string } }

export interface TaskStatusSnapshot {
  task_id: string
  status: TaskStatus
  phase: AgentPhase
  current_agent: string
  premise: string
  style_hint: string
  num_chapters: number
  current_chapter: number
  total_chapters: number
  title: string
  genre: string
  streaming_text: string
  foreshadows: ForeshadowItem[]
  characters: Character[]
  completed_chapters: CompletedChapter[]
  stats: NovelStats
  latest_review: CriticReview | null
  status_message?: string
  activity_log?: ActivityLogEntry[]
  error: string | null
  created_at?: string
  updated_at?: string
  export_url?: string
}
