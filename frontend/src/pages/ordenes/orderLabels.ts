import type { Tone } from '../../ui/StatusPill'
import type { FulfillmentStatus, OrderStatus } from '../../api/types'

const STATUS: Record<OrderStatus, { label: string; tone: Tone }> = {
  paid: { label: 'Pagada', tone: 'success' },
  confirmed: { label: 'Confirmada', tone: 'neutral' },
  cancelled: { label: 'Cancelada', tone: 'danger' },
  payment_required: { label: 'Pago pendiente', tone: 'neutral' },
  payment_in_process: { label: 'Pago en proceso', tone: 'neutral' },
  partially_paid: { label: 'Pago parcial', tone: 'neutral' },
  partially_refunded: { label: 'Reintegro parcial', tone: 'neutral' },
  pending_cancel: { label: 'Cancelación pendiente', tone: 'neutral' },
  invalid: { label: 'Inválida', tone: 'neutral' },
}

/** The service may return statuses the type does not list: show them readable, never throw. */
export function statusDisplay(status: string): { label: string; tone: Tone } {
  const known = (STATUS as Record<string, { label: string; tone: Tone }>)[status]
  if (known) return known
  const text = status.replaceAll('_', ' ')
  return { label: text.charAt(0).toUpperCase() + text.slice(1), tone: 'neutral' }
}

const FULFILLMENT: Record<FulfillmentStatus, string> = {
  queued: 'En la cola',
  dispatched: 'Despachada',
  removed: 'Sacada de la cola',
  insufficient_stock: 'Falta stock',
  fulfillment: 'La despacha Full',
  awaiting_payment: 'Espera el pago',
  stock_returned: 'Stock devuelto',
  cancelled: '',
  none: '',
}

export function fulfillmentLabel(status: string): string {
  return (FULFILLMENT as Record<string, string>)[status] ?? ''
}
