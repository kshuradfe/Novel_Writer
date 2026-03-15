import { useNovelStore } from '../../hooks/useNovelStore'
import { CharacterCard } from './CharacterCard'

export function CharacterPanel() {
  const characters = useNovelStore((state) => state.characters)

  if (characters.length === 0) {
    return <div className="info-empty">Architect 完成人物设计后，这里会持续更新人物档案。</div>
  }

  return (
    <div className="character-list">
      {characters.map((character) => (
        <CharacterCard key={character.name} character={character} />
      ))}
    </div>
  )
}
