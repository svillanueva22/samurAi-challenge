import type { DueStatus, QueuedOrder } from '../../api/types'
import { capitalize, formatLongDate } from '../../lib/format'
import type { Tone } from '../../ui/StatusPill'

interface GroupInfo {
  status: DueStatus
  name: string
  tone: Tone
  pill: string
}

// The service already sorted the queue by due date, so groups are only labels.
export const GROUPS: GroupInfo[] = [
  { status: 'overdue', name: 'Atrasadas', tone: 'danger', pill: 'Atrasada' },
  { status: 'today', name: 'Salen hoy', tone: 'warning', pill: 'Sale hoy' },
  { status: 'tomorrow', name: 'Salen mañana', tone: 'neutral', pill: 'Sale mañana' },
  { status: 'later', name: 'Salen más adelante', tone: 'neutral', pill: 'Sale más adelante' },
]

/** The line under a group's name. `orders` is never empty. */
export function groupSubtitle(status: DueStatus, orders: QueuedOrder[]): string | null {
  const first = orders[0].required_dispatch_date
  switch (status) {
    case 'overdue':
      return orders.every((order) => order.required_dispatch_date === first)
        ? `Tenían que salir el ${formatLongDate(first)}`
        : 'Tenían que salir antes de hoy'
    case 'today':
    case 'tomorrow':
      return capitalize(formatLongDate(first))
    case 'later':
      return null
  }
}
