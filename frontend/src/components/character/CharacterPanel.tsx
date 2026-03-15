import { useNovelStore } from '../../hooks/useNovelStore'
import { CharacterCard } from './CharacterCard'

export function CharacterPanel() {
  const characters = useNovelStore((state) => state.characters)

  return (
    <div className="character-panel">
      {characters.length === 0 ? (
        <div className="empty-card">Architect 完成人物设计后，这里会持续更新人物档案和角色当前状态。</div>
      ) : (
        characters.map((character) => <CharacterCard key={character.name} character={character} />)
      )}
    </div>
  )
}
