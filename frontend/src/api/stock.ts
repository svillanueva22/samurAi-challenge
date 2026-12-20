import { useQuery } from '@tanstack/react-query'

import { getAllPages, getOne } from './client'
import { queryKeys } from './queryKeys'
import type { SkuStock, StockEntry } from './types'

/** Todos los SKU con su stock y dónde se venden. Los que están en 0 vienen primero. */
export function useStock() {
  return useQuery({
    queryKey: queryKeys.stock,
    queryFn: () => getAllPages<StockEntry>('/stock'),
  })
}

/** `GET /stock/{sku}` */
export function useSkuStock(sku: string) {
  return useQuery({
    queryKey: queryKeys.sku(sku),
    queryFn: () => getOne<SkuStock>(`/stock/${encodeURIComponent(sku)}`),
  })
}
