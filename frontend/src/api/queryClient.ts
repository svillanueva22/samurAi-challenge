import { QueryClient } from '@tanstack/react-query'

// Orders arrive by webhook: every query refreshes itself in the background.
export const REFETCH_INTERVAL_MS = 10_000

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { refetchInterval: REFETCH_INTERVAL_MS, retry: 1 },
    },
  })
}
