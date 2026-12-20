import type { QueuedOrder } from '../../api/types'

/** Title of the page for a non-empty or empty queue. */
export function queueTitle(count: number): string {
  if (count === 0) return 'Estás al día'
  return count === 1 ? 'Te queda 1 orden por preparar' : `Te quedan ${count} órdenes por preparar`
}

/** The summary line under the title. Counts come from the service's due_status. */
export function queueSummary(items: QueuedOrder[]): string {
  if (items.length === 0) return 'Despachaste todo lo pendiente.'
  const overdue = items.filter((order) => order.due_status === 'overdue').length
  const today = items.filter((order) => order.due_status === 'today').length
  const leavesToday = `${today} ${today === 1 ? 'sale' : 'salen'} hoy.`
  if (overdue > 0) {
    const late =
      overdue === 1 ? 'Una ya tendría que haber salido' : `${overdue} ya tendrían que haber salido`
    return today > 0 ? `${late} y ${leavesToday}` : `${late}.`
  }
  return today > 0 ? leavesToday : 'Hoy no te queda nada por despachar.'
}
