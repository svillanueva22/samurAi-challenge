import type { ReactNode } from 'react'

export type Tone = 'neutral' | 'success' | 'warning' | 'danger'

/** Estado con palabra y color. El color nunca va solo. */
export function StatusPill({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`sa-status sa-status--${tone}`}>{children}</span>
}
