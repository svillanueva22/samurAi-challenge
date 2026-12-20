import type { ReactNode } from 'react'

export interface FilterOption<T extends string> {
  value: T
  label: ReactNode
}

interface FilterGroupProps<T extends string> {
  /** Nombre accesible del grupo. */
  label: string
  /** Muestra `label` como rótulo arriba de los botones. */
  showLabel?: boolean
  options: FilterOption<T>[]
  value: T
  onChange: (value: T) => void
}

/** Botones excluyentes con `aria-pressed` dentro de un `role="group"`. */
export function FilterGroup<T extends string>({
  label,
  showLabel = false,
  options,
  value,
  onChange,
}: FilterGroupProps<T>) {
  const buttons = options.map((option) => (
    <button
      key={option.value}
      type="button"
      className="sa-tab"
      aria-pressed={option.value === value}
      onClick={() => onChange(option.value)}
    >
      {option.label}
    </button>
  ))

  if (!showLabel) {
    return (
      <div role="group" aria-label={label} style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {buttons}
      </div>
    )
  }
  return (
    <div
      role="group"
      aria-label={label}
      style={{ display: 'flex', flexDirection: 'column', gap: 8 }}
    >
      <span
        aria-hidden="true"
        style={{ fontSize: 14, lineHeight: '20px', fontWeight: 600, color: 'var(--text-muted)' }}
      >
        {label}
      </span>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>{buttons}</div>
    </div>
  )
}
