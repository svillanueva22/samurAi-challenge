const bar = { height: 56, borderRadius: 12, background: 'var(--window-row)' } as const

/** Esqueleto de una ventana mientras llegan los datos. */
export function LoadingState({ label = 'Cargando' }: { label?: string }) {
  return (
    <section
      className="sa-window"
      aria-busy="true"
      style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: 28 }}
    >
      <span className="visually-hidden">{label}</span>
      <div
        style={{ width: '40%', height: 28, borderRadius: 6, background: 'var(--window-neutral)' }}
      />
      <div style={bar} />
      <div style={bar} />
      <div style={bar} />
    </section>
  )
}
