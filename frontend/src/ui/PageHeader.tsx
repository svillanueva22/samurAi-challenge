import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  /** La bajada, debajo del título. */
  description?: ReactNode
  /** Si la bajada anuncia el resultado de una acción, va con `role="status"`. */
  live?: boolean
}

export function PageHeader({ title, description, live = false }: PageHeaderProps) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: '24px 0 8px' }}>
      <h1>{title}</h1>
      {(description !== undefined || live) && (
        <p role={live ? 'status' : undefined} style={{ fontSize: 18, lineHeight: '28px' }}>
          {description}
        </p>
      )}
    </div>
  )
}
