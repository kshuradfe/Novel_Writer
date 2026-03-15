import { useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

export function TaskComposer() {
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
        throw new Error(`启动失败：${response.status}`)
      }

      const payload = await response.json()
      reset()
      setTaskId(payload.task_id)
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : '启动失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="workspace-card" id="task-composer">
      <div className="workspace-header">
        <div>
          <div className="eyebrow">New Story</div>
          <h3>开始新故事</h3>
        </div>
        <span className="section-tip">创建后会立即进入实时生成流程</span>
      </div>

      <label className="field-group">
        <span>故事设定</span>
        <textarea
          value={premise}
          onChange={(event) => setPremise(event.target.value)}
          placeholder="例如：一位失踪案记者回到多年未归的故乡，在暴雨中翻出一场旧火灾背后的连环谎言。"
        />
      </label>

      <label className="field-group">
        <span>章节数</span>
        <div className="range-row">
          <input
            type="range"
            min="3"
            max="30"
            value={numChapters}
            onChange={(event) => setNumChapters(Number(event.target.value))}
          />
          <strong className="range-value">{numChapters}</strong>
        </div>
      </label>

      <label className="field-group">
        <span>风格提示</span>
        <input
          value={styleHint}
          onChange={(event) => setStyleHint(event.target.value)}
          placeholder="例如：对话更克制，环境压迫感更强，每章结尾都留下钩子。"
        />
      </label>

      {error && <p className="error-text">{error}</p>}

      <button type="button" className="primary-button" onClick={() => void startTask()} disabled={submitting}>
        {submitting ? '正在启动任务...' : '开始创作'}
      </button>
    </section>
  )
}
