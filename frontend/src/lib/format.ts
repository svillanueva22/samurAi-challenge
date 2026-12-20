// Display helpers. They format what the service decided; they never decide anything.

import type { LogisticType } from '../api/types'

const TIME_ZONE = 'America/Argentina/Buenos_Aires'

const dateTimeFormat = new Intl.DateTimeFormat('es-AR', {
  timeZone: TIME_ZONE,
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

// A YYYY-MM-DD is a calendar day, not an instant: formatting it in UTC keeps the same day.
const longDateFormat = new Intl.DateTimeFormat('es-AR', {
  timeZone: 'UTC',
  weekday: 'long',
  day: 'numeric',
  month: 'long',
})

const amountFormat = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 2 })
const amountWithCentsFormat = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 2 })

/** `2026-10-20T16:05:00Z` → `20/10, 13:05`, en hora argentina. */
export function formatDateTime(iso: string): string {
  const parts = partsOf(dateTimeFormat, new Date(iso))
  return `${parts.day}/${parts.month}, ${parts.hour}:${parts.minute}`
}

/** `2026-10-20` → `martes 20 de octubre`. */
export function formatLongDate(day: string): string {
  const parts = partsOf(longDateFormat, new Date(`${day}T12:00:00Z`))
  return `${parts.weekday} ${parts.day} de ${parts.month}`
}

/** `28400` → `$ 28.400`; `18500.5` → `$ 18.500,50`. */
export function formatAmount(amount: string): string {
  const value = Number(amount)
  const format = Number.isInteger(value) ? amountFormat : amountWithCentsFormat
  return `$ ${format.format(value)}`
}

const LOGISTIC_LABELS: Record<LogisticType, string> = {
  self_service: 'Flex',
  cross_docking: 'Colecta',
  drop_off: 'Punto de despacho',
  fulfillment: 'Full',
}

/** El nombre de cada envío en Mercado Libre. */
export function logisticLabel(type: LogisticType | null): string {
  return type === null ? 'Sin envío' : LOGISTIC_LABELS[type]
}

/** `plural(1, 'orden', 'órdenes')` → `1 orden`; `plural(3, …)` → `3 órdenes`. */
export function plural(count: number, singular: string, pluralForm: string): string {
  return `${count} ${count === 1 ? singular : pluralForm}`
}

/** `martes 20 de octubre` → `Martes 20 de octubre`. */
export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function partsOf(format: Intl.DateTimeFormat, date: Date): Record<string, string> {
  return Object.fromEntries(format.formatToParts(date).map((part) => [part.type, part.value]))
}
