import { describe, expect, it } from 'vitest'

import { formatAmount, formatDateTime, formatLongDate, logisticLabel, plural } from './format'

describe('format', () => {
  it('shows date and time in Argentine time whatever the offset', () => {
    expect(formatDateTime('2026-10-20T13:05:00-04:00')).toBe('20/10, 14:05')
  })

  it('shows a calendar day without shifting it', () => {
    expect(formatLongDate('2026-10-20')).toBe('martes 20 de octubre')
  })

  it('formats amounts with thousands separator and cents only when there are', () => {
    expect(formatAmount('28400')).toBe('$ 28.400')
    expect(formatAmount('18500.50')).toBe('$ 18.500,50')
  })

  it('names each shipment as Mercado Libre does', () => {
    expect(logisticLabel('drop_off')).toBe('Punto de despacho')
    expect(logisticLabel(null)).toBe('Sin envío')
  })

  it('uses the singular only for one', () => {
    expect(plural(1, 'orden', 'órdenes')).toBe('1 orden')
    expect(plural(0, 'orden', 'órdenes')).toBe('0 órdenes')
  })
})
