import { useNovelStore } from '../../hooks/useNovelStore'
import { CharacterCard } from './CharacterCard'

export function CharacterPanel() {
  const characters = useNovelStore((state) => state.characters)

  return (
    <div className="character-panel">
      {characters.length === 0 ? (
        <div className="empty-card">Architect 完成角色设计后，人物档案会在这里持续更新。</div>
      ) : (
        characters.map((character) => <CharacterCard key={character.name} character={character} />)
      )}
    </div>
  )
}
