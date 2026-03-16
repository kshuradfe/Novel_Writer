import { useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

type SetupScreenProps = {
  onStart: () => void
}

export function SetupScreen({ onStart }: SetupScreenProps) {
  const reset = useNovelStore((state) => state.reset)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const [premise, setPremise] = useState('')
  const [numChapters, setNumChapters] = useState(10)
  const [styleHint, setStyleHint] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const startTask = async () => {
    if (!premise.trim()) {
      setError('请先输入故事设定。')
      return
    }

    setSubmitting(true)
    setError(null)
    try {
      const response = await fetch('/api/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          premise,
          num_chapters: numChapters,
          style_hint: styleHint,
        }),
      })

      if (!response.ok) {
        throw new Error(`启动任务失败：${response.status}`)
      }

      const payload = await response.json()
      reset()
      setTaskId(payload.task_id)
      onStart()
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : '启动任务失败。')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="setup-screen">
      <div className="setup-card">
        <h1 className="setup-title">开始一个新的长篇故事</h1>
        <p className="setup-subtitle">
          输入故事设定、章节数和风格锚点。系统会先分析小说形式与类型契约，再联网检索相关写作技巧，之后才进入蓝图规划与章节创作。
        </p>

        <label className="setup-field">
          <span className="field-label">故事设定</span>
          <textarea
            className="field-textarea"
            value={premise}
            onChange={(event) => setPremise(event.target.value)}
            placeholder="例如：一位失踪案记者回到多年未归的故乡，在暴雨夜翻出一场旧火灾背后的连环谎言。"
          />
        </label>

        <label className="setup-field">
          <span className="field-label">章节数</span>
          <div className="chapters-row">
            <input
              className="chapters-slider"
              type="range"
              min="3"
              max="30"
              value={numChapters}
              onChange={(event) => setNumChapters(Number(event.target.value))}
            />
            <span className="chapters-value">{numChapters}</span>
          </div>
        </label>

        <label className="setup-field">
          <span className="field-label">风格锚点</span>
          <input
            className="field-input"
            value={styleHint}
            onChange={(event) => setStyleHint(event.target.value)}
            placeholder="例如：模仿阿加莎·克里斯蒂的叙事节奏，每章末尾留下一个小反转。"
          />
        </label>

        {error && <p className="setup-error">{error}</p>}

        <button type="button" className="start-btn" onClick={() => void startTask()} disabled={submitting}>
          {submitting ? '正在启动创作...' : '开始创作'}
        </button>
      </div>
    </section>
  )
}
