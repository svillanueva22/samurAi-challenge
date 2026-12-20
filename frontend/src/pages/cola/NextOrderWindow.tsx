import type { QueuedOrder } from '../../api/types'
import { formatDateTime, logisticLabel } from '../../lib/format'
import { Button } from '../../ui/Button'
import { StatusPill } from '../../ui/StatusPill'
import { NEXT_KEEP_ID, NEXT_REMOVE_ID } from './focusIds'
import { GROUPS } from './groups'

interface NextOrderWindowProps {
  order: QueuedOrder
  busy: boolean
  confirming: boolean
  onDispatch: () => void
  onAskRemove: () => void
  onKeep: () => void
  onRemove: () => void
}

export function NextOrderWindow({
  order,
  busy,
  confirming,
  onDispatch,
  onAskRemove,
  onKeep,
  onRemove,
}: NextOrderWindowProps) {
  const group = GROUPS.find((g) => g.status === order.due_status)
  return (
    <section className="sa-window" aria-label="Próxima a preparar">
      <div className="sa-window__bar">
        <i></i>
        <i></i>
        <i></i>
        <b>Próxima a preparar</b>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 28, padding: '24px 28px 28px' }}>
        <div
          style={{
            flex: '999 1 420px',
            minWidth: 0,
            display: 'flex',
            flexDirection: 'column',
            gap: 16,
          }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px 12px' }}>
            <h2 style={{ fontVariantNumeric: 'tabular-nums' }}>{order.id}</h2>
            <StatusPill>{logisticLabel(order.logistic_type)}</StatusPill>
            {group && <StatusPill tone={group.tone}>{group.pill}</StatusPill>}
          </div>
          <ul style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {order.items.map((item, index) => (
              <li
                key={index}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 16,
                  padding: '12px 16px',
                  borderRadius: 12,
                  background: 'var(--window-row)',
                }}
              >
                <span
                  style={{
                    minWidth: 44,
                    font: '600 26px/32px var(--font-display)',
                    letterSpacing: '-0.025em',
                  }}
                >
                  {item.quantity} ×
                </span>
                <span>
                  <b style={{ display: 'block', fontWeight: 600 }}>{item.title}</b>
                  {item.sku !== null && (
                    <span
                      style={{ fontSize: 13, lineHeight: '18px', color: 'var(--window-ink-muted)' }}
                    >
                      SKU {item.sku}
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div
          style={{
            flex: '1 1 260px',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'flex-end',
            gap: 12,
          }}
        >
          {order.date_closed !== null && (
            <p style={{ fontSize: 14, lineHeight: '20px', color: 'var(--window-ink-muted)' }}>
              Pagada el {formatDateTime(order.date_closed)}
            </p>
          )}
          {confirming ? (
            <>
              <p style={{ fontWeight: 600 }}>¿La sacás de la cola?</p>
              <Button variant="deep" disabled={busy} onClick={onRemove}>
                Sí, sacar
              </Button>
              <Button id={NEXT_KEEP_ID} variant="line" disabled={busy} onClick={onKeep}>
                Dejarla
              </Button>
            </>
          ) : (
            <>
              <Button variant="deep" icon="check" disabled={busy} onClick={onDispatch}>
                Marcar como despachada
              </Button>
              <Button
                id={NEXT_REMOVE_ID}
                variant="line"
                icon="x"
                disabled={busy}
                onClick={onAskRemove}
              >
                Sacar de la cola
              </Button>
            </>
          )}
        </div>
      </div>
    </section>
  )
}
