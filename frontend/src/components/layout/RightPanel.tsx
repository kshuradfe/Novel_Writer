import { useNovelStore } from '../../hooks/useNovelStore'
import { CharacterPanel } from '../character/CharacterPanel'
import { ForeshadowBoard } from '../foreshadow/ForeshadowBoard'
import { ForeshadowRing } from '../foreshadow/ForeshadowRing'
import { StatusBoard } from './StatusBoard'

function ResearchPanel() {
  const storyAnalysis = useNovelStore((state) => state.storyAnalysis)
  const craftResearch = useNovelStore((state) => state.craftResearch)
  const researchNotesPath = useNovelStore((state) => state.researchNotesPath)

  if (!storyAnalysis && !craftResearch) {
    return (
      <section className="info-section">
        <div className="info-label">Craft Research</div>
        <div className="info-empty">分析阶段完成后，这里会显示小说形式判断、写作契约和外部技巧研究。</div>
      </section>
    )
  }

  return (
    <section className="info-section scrollable">
      <div className="info-label">Craft Research</div>
      {storyAnalysis && (
        <div className="research-block">
          <div className="research-title">{storyAnalysis.primary_genre || '未分类'}</div>
          <div className="research-copy">{storyAnalysis.novel_form}</div>
          <div className="research-copy">{storyAnalysis.reader_contract}</div>
          {storyAnalysis.structural_promises.length > 0 && (
            <div className="research-list">
              {storyAnalysis.structural_promises.map((item) => (
                <div key={item} className="research-item">
                  {item}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {craftResearch && (
        <div className="research-block">
          <div className="research-title">写作要点</div>
          <div className="research-copy">{craftResearch.summary}</div>

          {craftResearch.must_haves.length > 0 && (
            <>
              <div className="research-subtitle">必须做到</div>
              <div className="research-list">
                {craftResearch.must_haves.map((item) => (
                  <div key={item} className="research-item">
                    {item}
                  </div>
                ))}
              </div>
            </>
          )}

          {craftResearch.pitfalls.length > 0 && (
            <>
              <div className="research-subtitle">重点避坑</div>
              <div className="research-list">
                {craftResearch.pitfalls.map((item) => (
                  <div key={item} className="research-item">
                    {item}
                  </div>
                ))}
              </div>
            </>
          )}

          {craftResearch.sources.length > 0 && (
            <>
              <div className="research-subtitle">资料来源</div>
              <div className="research-list">
                {craftResearch.sources.map((source) => (
                  <a
                    key={`${source.url}-${source.title}`}
                    className="research-source"
                    href={source.url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <span>{source.title}</span>
                    <small>{source.insight}</small>
                  </a>
                ))}
              </div>
            </>
          )}

          {researchNotesPath && <div className="research-path">已保存：{researchNotesPath}</div>}
        </div>
      )}
    </section>
  )
}

export function RightPanel() {
  return (
    <aside className="info-column">
      <StatusBoard />
      <ResearchPanel />
      <section className="info-section scrollable">
        <div className="info-label">Foreshadow</div>
        <ForeshadowRing />
        <ForeshadowBoard />
      </section>
      <section className="info-section scrollable">
        <div className="info-label">Characters</div>
        <CharacterPanel />
      </section>
    </aside>
  )
}
