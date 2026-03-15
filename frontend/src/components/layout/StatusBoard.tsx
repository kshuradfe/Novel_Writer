import { useMemo } from 'react'

import { useNovelStore } from '../../hooks/useNovelStore'

function phaseMeta(phase: string) {
  switch (phase) {
    case 'architecting':
      return {
        title: 'Architect 正在规划全书',
        detail: '当前会生成章节大纲、人物弧线与伏笔回收路径。这一步通常比正文输出更安静，但系统仍在工作。',
      }
    case 'writing':
      return {
        title: 'Writer 正在写作',
        detail: '如果流式正文还没出现，通常表示模型刚开始生成段落，几秒后会逐字推送到正文窗口。',
      }
    case 'critiquing':
      return {
        title: 'Critic 正在审稿',
        detail: '正在检查人物一致性、逻辑矛盾、伏笔回收与文风偏差。',
      }
    case 'rewriting':
      return {
        title: 'Writer 正在重写',
        detail: 'Critic 给出了问题清单，系统正在按建议重写当前章节。',
      }
    case 'done':
      return {
        title: '小说生成完成',
        detail: '你现在可以展开历史章节查看正文，或使用导出接口下载 Markdown 文件。',
      }
    default:
      return {
        title: '等待任务启动',
        detail: '填写故事设定、章节数和风格提示后，点击开始创作即可启动整套多智能体流程。',
      }
  }
}

function formatShortTime(value: string | null) {
  if (!value) {
    return '--'
  }
  return new Date(value).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function StatusBoard() {
  const phase = useNovelStore((state) => state.phase)
  const currentAgent = useNovelStore((state) => state.currentAgent)
  const taskId = useNovelStore((state) => state.taskId)
  const currentChapter = useNovelStore((state) => state.currentChapter)
  const totalChapters = useNovelStore((state) => state.totalChapters)
  const statusMessage = useNovelStore((state) => state.statusMessage)
  const activityLog = useNovelStore((state) => state.activityLog)
  const errorMessage = useNovelStore((state) => state.errorMessage)
  const updatedAt = useNovelStore((state) => state.updatedAt)

  const meta = useMemo(() => phaseMeta(phase), [phase])

  return (
    <section className="status-board">
      <div className="status-summary">
        <div>
          <div className="eyebrow">系统状态</div>
          <h2>{meta.title}</h2>
          <p>{statusMessage || meta.detail}</p>
        </div>
        <div className="status-grid">
          <div className="status-tile">
            <span>当前 Agent</span>
            <strong>{currentAgent || 'Standby'}</strong>
          </div>
          <div className="status-tile">
            <span>当前章节</span>
            <strong>
              {currentChapter || 0} / {totalChapters || 0}
            </strong>
          </div>
          <div className="status-tile">
            <span>任务 ID</span>
            <strong className="mono">{taskId ? taskId.slice(0, 8) : '--'}</strong>
          </div>
          <div className="status-tile">
            <span>最近更新</span>
            <strong>{formatShortTime(updatedAt)}</strong>
          </div>
        </div>
      </div>

      {errorMessage && (
        <div className="error-banner">
          <strong>任务报错</strong>
          <p>{errorMessage}</p>
        </div>
      )}

      <div className="status-activity">
        <div className="eyebrow">运行轨迹</div>
        {activityLog.length === 0 ? (
          <div className="empty-card">启动后，这里会持续记录每个 Agent 的动作与阶段切换。</div>
        ) : (
          <div className="activity-list">
            {activityLog
              .slice()
              .reverse()
              .map((entry, index) => (
                <div key={`${entry.time}-${index}`} className="activity-item">
                  <span className="activity-dot" />
                  <div>
                    <strong>{entry.message}</strong>
                    <span className="activity-time">{formatShortTime(entry.time)}</span>
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>
    </section>
  )
}
