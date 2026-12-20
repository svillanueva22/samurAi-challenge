import type { ReactNode } from 'react'

interface CalloutProps {
  badge: string
  title: string
  children: ReactNode
}

/** Aviso sobre la noche, con una etiqueta violeta. */
export function Callout({ badge, title, children }: CalloutProps) {
  return (
    <div className="sa-callout">
      <span className="sa-pill sa-pill--violet">
        <span>{badge}</span>
      </span>
      <p>
        <b>{title}</b> {children}
      </p>
    </div>
  )
}
