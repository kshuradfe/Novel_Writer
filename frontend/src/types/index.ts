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

export interface SceneEntry {
  opening_sensory_anchor: string
  first_line_candidates: string[]
  chapter_key_image: string
}

export interface Issue {
  type: 'character' | 'foreshadow' | 'logic' | 'style' | 'timeline'
  severity: 'minor' | 'major'
  location?: string
  description: string
  suggestion: string
}

export interface LiteraryPeak {
  exists: boolean
  quote: string
  why_it_works: string
}

export interface AgentInvocation {
  id: string
  agentName: string
  phase: AgentPhase
  status: 'running' | 'done' | 'error'
  startTime: string
  endTime?: string
  output: Record<string, unknown>
  streamingText?: string
  errorMessage?: string
}

export interface CriticReview {
  pass: boolean
  score: number
  issues: Issue[]
  resolved_foreshadows: string[]
  unresolved_expected?: string[]
  accidental_new_foreshadows?: string[]
  praise?: string
  literary_peak?: LiteraryPeak
  literary_rhythm?: boolean
  character_emergement?: string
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

export interface StoryAnalysis {
  primary_genre: string
  subgenres: string[]
  novel_form: string
  narrative_mode: string
  reader_contract: string
  information_rhythm: string
  structural_promises: string[]
  craft_focus: string[]
  risks: string[]
  search_queries: string[]
}

export interface ResearchSource {
  title: string
  url: string
  insight: string
}

export interface CraftResearch {
  summary: string
  must_haves: string[]
  pitfalls: string[]
  architect_focus: string[]
  writer_focus: string[]
  critic_focus: string[]
  sources: ResearchSource[]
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
  | 'analyzing'
  | 'researching'
  | 'architecting'
  | 'writing'
  | 'critiquing'
  | 'rewriting'
  | 'done'

export type TaskStatus = 'pending' | 'running' | 'done' | 'error' | 'interrupted'

export type ConnectionState = 'disconnected' | 'connecting' | 'connected' | 'reconnecting'

export type SSEEvent =
  | { type: 'analysis_start' }
  | { type: 'analysis_done'; data: { story_analysis: StoryAnalysis } }
  | { type: 'research_start' }
  | {
      type: 'research_done'
      data: {
        story_analysis: StoryAnalysis
        craft_research: CraftResearch
        research_notes_path: string
      }
    }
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
        story_analysis?: StoryAnalysis
        craft_research?: CraftResearch
      }
    }
  | { type: 'writing_start'; data: { chapter: number; total: number; attempt?: number } }
  | { type: 'scene_entry_done'; data: { chapter: number; scene_entry: SceneEntry } }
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
        story_analysis?: StoryAnalysis
        craft_research?: CraftResearch
      }
    }
  | {
      type: 'novel_complete'
      data: {
        stats: NovelStats
        export_url: string
        story_analysis?: StoryAnalysis
        craft_research?: CraftResearch
      }
    }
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
  story_analysis?: StoryAnalysis | null
  craft_research?: CraftResearch | null
  research_notes_path?: string | null
  stats: NovelStats
  latest_review: CriticReview | null
  status_message?: string
  activity_log?: ActivityLogEntry[]
  error: string | null
  created_at?: string
  updated_at?: string
  export_url?: string
}
