import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'

import { buildPath, getPage } from './client'
import { queryKeys } from './queryKeys'
import type { ListedOrder, OrderFilters } from './types'

export const ORDERS_PAGE_SIZE = 50

/** Órdenes filtradas por el servicio, de a páginas. `fetchNextPage` trae la siguiente. */
export function useOrders(filters: OrderFilters) {
  return useInfiniteQuery({
    queryKey: queryKeys.ordersFiltered(filters),
    queryFn: ({ pageParam }) => getPage<ListedOrder>(pageParam),
    initialPageParam: buildPath('/orders', { ...filters, page_size: ORDERS_PAGE_SIZE }),
    getNextPageParam: (lastPage) => lastPage.nextPath,
    // Keeps the previous table on screen while the new filter loads.
    placeholderData: keepPreviousData,
  })
}
