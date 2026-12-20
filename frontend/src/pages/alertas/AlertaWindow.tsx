import type { UnfulfillableOrder } from '../../api/types'
import { formatDateTime, formatLongDate, logisticLabel } from '../../lib/format'
import { StatusPill } from '../../ui/StatusPill'
import { AlertaLine } from './AlertaLine'

function dueText(order: UnfulfillableOrder): string | null {
  const day = order.required_dispatch_date
  switch (order.due_status) {
    case 'overdue':
      return day === null ? null : `Tenía que salir el ${formatLongDate(day)}`
    case 'today':
      return 'Tiene que salir hoy'
    case 'tomorrow':
      return 'Tiene que salir mañana'
    case 'later':
      return day === null ? null : `Tiene que salir el ${formatLongDate(day)}`
    default:
      return null
  }
}

export function AlertaWindow({ order }: { order: UnfulfillableOrder }) {
  const missing = order.lines.reduce((total, line) => total + line.missing, 0)
  const shipping = logisticLabel(order.logistic_type)
  const due = dueText(order)
  return (
    <article className="sa-window">
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          gap: '8px 12px',
          padding: '24px 28px 16px',
        }}
      >
        <h2 style={{ fontVariantNumeric: 'tabular-nums' }}>{order.order_id}</h2>
        <StatusPill tone="danger">{missing === 1 ? 'Falta 1' : `Faltan ${missing}`}</StatusPill>
        <span
          style={{
            flex: '1 1 auto',
            fontSize: 14,
            lineHeight: '20px',
            color: 'var(--window-ink-muted)',
          }}
        >
          {order.date_closed === null
            ? shipping
            : `${shipping}, pagada el ${formatDateTime(order.date_closed)}`}
        </span>
        {due !== null && <b style={{ fontWeight: 600, color: 'var(--danger-ink)' }}>{due}</b>}
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12, margin: '0 28px 28px' }}>
        {order.lines.map((line) => (
          <AlertaLine key={line.sku} line={line} />
        ))}
      </div>
    </article>
  )
}
