import type { OrderFilters } from './types'

export const queryKeys = {
  dispatch: ['dispatch'] as const,
  orders: ['orders'] as const,
  ordersFiltered: (filters: OrderFilters) => ['orders', filters] as const,
  stock: ['stock'] as const,
  sku: (sku: string) => ['stock', sku] as const,
  items: ['items'] as const,
  unfulfillable: ['unfulfillable'] as const,
}
