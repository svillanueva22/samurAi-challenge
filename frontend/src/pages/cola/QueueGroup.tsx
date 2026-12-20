import type { QueuedOrder } from '../../api/types'
import { plural } from '../../lib/format'
import { StatusPill } from '../../ui/StatusPill'
import { groupSubtitle, GROUPS } from './groups'
import { QueueRow } from './QueueRow'

export interface QueueEntry {
  order: QueuedOrder
  turn: number
}

interface QueueGroupProps {
  status: QueuedOrder['due_status']
  entries: QueueEntry[]
  confirmingId: number | null
  busyIds: number[]
  onDispatch: (order: QueuedOrder) => void
  onAskRemove: (order: QueuedOrder) => void
  onKeep: (order: QueuedOrder) => void
  onRemove: (order: QueuedOrder) => void
}

export function QueueGroup({
  status,
  entries,
  confirmingId,
  busyIds,
  onDispatch,
  onAskRemove,
  onKeep,
  onRemove,
}: QueueGroupProps) {
  const group = GROUPS.find((g) => g.status === status)
  if (!group) return null
  const subtitle = groupSubtitle(
    status,
    entries.map((entry) => entry.order),
  )
  return (
    <section className="sa-window" aria-label={group.name}>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          gap: '4px 12px',
          padding: '20px 28px 12px',
        }}
      >
        <h2>{group.name}</h2>
        <span style={{ flex: '1 1 auto', color: 'var(--window-ink-muted)' }}>{subtitle}</span>
        <StatusPill tone={group.tone}>{plural(entries.length, 'orden', 'órdenes')}</StatusPill>
      </div>
      <div className="scroll">
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: '7%' }}>
                Turno
              </th>
              <th scope="col" style={{ width: '18%' }}>
                Orden
              </th>
              <th scope="col" style={{ width: '28%' }}>
                Qué preparar
              </th>
              <th scope="col" style={{ width: '13%' }}>
                Envío
              </th>
              <th scope="col" style={{ width: '11%' }}>
                Pagada
              </th>
              <th scope="col" style={{ width: '23%' }}>
                Acciones
              </th>
            </tr>
          </thead>
          <tbody>
            {entries.map(({ order, turn }) => (
              <QueueRow
                key={order.id}
                order={order}
                turn={turn}
                confirming={confirmingId === order.id}
                busy={busyIds.includes(order.id)}
                onDispatch={() => onDispatch(order)}
                onAskRemove={() => onAskRemove(order)}
                onKeep={() => onKeep(order)}
                onRemove={() => onRemove(order)}
              />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
