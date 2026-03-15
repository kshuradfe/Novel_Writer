import { useNovelStore } from '../../hooks/useNovelStore'
import { CharacterCard } from './CharacterCard'

export function CharacterPanel() {
  const characters = useNovelStore((state) => state.characters)

  return (
    <div className="character-panel">
      {characters.length === 0 ? (
        <div className="empty-card">Architect 完成后，人物档案会出现在这里。</div>
      ) : (
        characters.map((character) => <CharacterCard key={character.name} character={character} />)
      )}
    </div>
  )
}
