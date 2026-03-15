import { AnimatePresence, motion } from 'framer-motion'

import type { Character } from '../../types'

const stateCrossfade = {
  exit: { opacity: 0, transition: { duration: 0.15 } },
  enter: { opacity: 1, transition: { duration: 0.25 } },
}

export function CharacterCard({ character }: { character: Character }) {
  return (
    <article className="character-card">
      <div className="character-header">
        <h3>{character.name}</h3>
        <span className="mono">角色</span>
      </div>
      <div className="trait-list">
        {character.traits.map((trait) => (
          <span key={trait} className="trait-pill">
            {trait}
          </span>
        ))}
      </div>
      <p className="character-copy">{character.background}</p>
      <p className="character-copy">{character.arc}</p>
      <div className="state-block">
        <small>Current State</small>
        <AnimatePresence mode="wait">
          <motion.p
            key={character.current_state}
            variants={stateCrossfade}
            initial="exit"
            animate="enter"
            exit="exit"
          >
            {character.current_state}
          </motion.p>
        </AnimatePresence>
      </div>
    </article>
  )
}
