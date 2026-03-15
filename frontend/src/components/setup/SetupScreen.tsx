import { useState } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

export function SetupScreen() {
  const reset = useNovelStore((state) => state.reset)
  const setTaskId = useNovelStore((state) => state.setTaskId)
  const [premise, setPremise] = useState('')
  const [numChapters, setNumChapters] = useState(10)
  const [styleHint, setStyleHint] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const onSubmit = async () => {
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
    <div className="setup-screen">
      <div className="setup-card">
        <div className="setup-title">
          <h1>Novel Agent</h1>
          <p>让 Architect、Writer、Critic 与 Character 协作，生成可追踪伏笔的长篇小说。</p>
        </div>
        <label>
          故事设定
          <textarea
            value={premise}
            onChange={(event) => setPremise(event.target.value)}
            placeholder="例如：一名记者回到暴雨不断的江南小城，调查二十年前的工厂火灾。"
          />
        </label>
        <label>
          章节数
          <div className="range-row">
            <input
              type="range"
              min="3"
              max="30"
              value={numChapters}
              onChange={(event) => setNumChapters(Number(event.target.value))}
            />
            <span className="mono">{numChapters}</span>
          </div>
        </label>
        <label>
          风格提示（可选）
          <input
            value={styleHint}
            onChange={(event) => setStyleHint(event.target.value)}
            placeholder="例如：增加潮湿、冷色的环境意象，人物对白更克制。"
          />
        </label>
        {error && <p className="error-text">{error}</p>}
        <button type="button" onClick={() => void onSubmit()} disabled={submitting}>
          {submitting ? '正在启动...' : '开始创作'}
        </button>
      </div>
    </div>
  )
}
