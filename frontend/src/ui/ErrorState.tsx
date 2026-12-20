import { NetworkError } from '../api/client'
import { Button } from './Button'
import { stateStyle } from './stateStyle'
import { StatusPill } from './StatusPill'

interface ErrorStateProps {
  error: unknown
  /** Qué no se pudo traer, por ejemplo "No pudimos traer la cola." */
  message: string
  onRetry: () => void
}

export function ErrorState({ error, message, onRetry }: ErrorStateProps) {
  const offline = error instanceof NetworkError
  return (
    <section className="sa-window" style={stateStyle}>
      <StatusPill tone="danger">{offline ? 'Sin conexión' : 'Error del servicio'}</StatusPill>
      <h2>{offline ? 'El servicio no responde' : 'El servicio respondió con un error'}</h2>
      <p style={{ maxWidth: 560, color: 'var(--window-ink-soft)' }}>
        {message}{' '}
        {offline
          ? 'Fijate que el servicio esté levantado y probá otra vez.'
          : 'Probá otra vez en un rato.'}
      </p>
      <Button variant="deep" size="sm" onClick={onRetry}>
        Reintentar
      </Button>
    </section>
  )
}
