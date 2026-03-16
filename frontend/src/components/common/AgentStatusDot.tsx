import { motion } from 'framer-motion'

import type { AgentPhase } from '../../types'

interface Props {
  phase: AgentPhase
  agent: string
}

const phaseConfig: Record<AgentPhase, { color: string; label: string; pulse: boolean }> = {
  idle: { color: '#4a4640', label: '待命', pulse: false },
  analyzing: { color: '#c9a55a', label: 'Analyzer 分析中', pulse: true },
  researching: { color: '#c9a55a', label: 'Researcher 检索中', pulse: true },
  architecting: { color: '#c9a55a', label: 'Architect 规划中', pulse: true },
  writing: { color: '#4a7c59', label: 'Writer 创作中', pulse: true },
  critiquing: { color: '#7c6a3a', label: 'Critic 审稿中', pulse: true },
  rewriting: { color: '#7c6a3a', label: 'Writer 重写中', pulse: true },
  done: { color: '#4a7c59', label: '已完成', pulse: false },
}

export function AgentStatusDot({ phase, agent }: Props) {
  const config = phaseConfig[phase] ?? phaseConfig.idle
  const label = phase === 'idle' && agent === 'Error' ? '错误' : config.label

  return (
    <div className="agent-status-dot">
      <motion.div
        className="dot"
        style={{ background: config.color }}
        animate={config.pulse ? { scale: [1, 1.3, 1], opacity: [1, 0.6, 1] } : { scale: 1, opacity: 1 }}
        transition={{ repeat: config.pulse ? Infinity : 0, duration: 2, ease: 'easeInOut' }}
      />
      <span className="dot-label">{label}</span>
    </div>
  )
}
