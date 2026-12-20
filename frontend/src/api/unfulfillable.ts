import { useQuery } from '@tanstack/react-query'

import { getAllPages } from './client'
import { queryKeys } from './queryKeys'
import type { UnfulfillableOrder } from './types'

/** Órdenes pagas que no entraron en la cola por falta de stock (alertas abiertas). */
export function useUnfulfillableOrders() {
  return useQuery({
    queryKey: queryKeys.unfulfillable,
    queryFn: () => getAllPages<UnfulfillableOrder>('/orders/unfulfillable'),
  })
}
