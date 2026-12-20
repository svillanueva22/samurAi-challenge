import type { ReactNode } from 'react'

import { stateStyle } from './stateStyle'

interface EmptyStateProps {
  title: string
  children?: ReactNode
  /** Un `Button`, por ejemplo para volver a ver todo. */
  action?: ReactNode
}

export function EmptyState({ title, children, action }: EmptyStateProps) {
  return (
    <section className="sa-window" style={stateStyle}>
      <h2>{title}</h2>
      {children && <p style={{ maxWidth: 560, color: 'var(--window-ink-soft)' }}>{children}</p>}
      {action}
    </section>
  )
}
