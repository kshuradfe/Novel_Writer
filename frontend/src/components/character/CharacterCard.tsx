import { AnimatePresence, motion } from 'framer-motion'

import type { Character } from '../../types'

const stateCrossfade = {
  exit: { opacity: 0, transition: { duration: 0.15 } },
  enter: { opacity: 1, transition: { duration: 0.25 } },
}

export function CharacterCard({ character }: { character: Character }) {
  return (
    <article className="character-item">
      <div className="character-name">{character.name}</div>
      <div className="trait-tags">
        {character.traits.map((trait) => (
          <span key={trait} className="trait-tag">
            {trait}
          </span>
        ))}
      </div>
      <AnimatePresence mode="wait">
        <motion.p
          key={character.current_state}
          className="character-state"
          variants={stateCrossfade}
          initial="exit"
          animate="enter"
          exit="exit"
        >
          {character.current_state}
        </motion.p>
      </AnimatePresence>
    </article>
  )
}
