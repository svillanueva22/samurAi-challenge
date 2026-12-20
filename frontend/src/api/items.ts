import { useQuery } from '@tanstack/react-query'

import { getAllPages } from './client'
import { queryKeys } from './queryKeys'
import type { Publication } from './types'

/** Todas las publicaciones con sus variaciones, incluidas las que no tienen SKU. */
export function useItems() {
  return useQuery({
    queryKey: queryKeys.items,
    queryFn: () => getAllPages<Publication>('/items'),
  })
}
