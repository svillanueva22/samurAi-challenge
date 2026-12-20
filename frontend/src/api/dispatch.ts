import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { del, getAllPages, post } from './client'
import { queryKeys } from './queryKeys'
import type { QueuedOrder } from './types'

/** La cola de despacho completa, en el orden en que hay que preparar. */
export function useDispatchQueue() {
  return useQuery({
    queryKey: queryKeys.dispatch,
    queryFn: () => getAllPages<QueuedOrder>('/dispatch'),
  })
}

// Leaving the queue changes the queue and the order's fulfillment_status. It does not
// move stock or alerts, so those queries stay as they are.
function useLeaveQueue(leave: (orderId: number) => Promise<void>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: leave,
    // On error too: a 409 means the order already left the queue somewhere else.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.dispatch }),
        queryClient.invalidateQueries({ queryKey: queryKeys.orders }),
      ]),
  })
}

/** `POST /dispatch/{order_id}/done` */
export function useMarkDispatched() {
  return useLeaveQueue((orderId) => post(`/dispatch/${orderId}/done`))
}

/** `DELETE /dispatch/{order_id}` */
export function useRemoveFromDispatch() {
  return useLeaveQueue((orderId) => del(`/dispatch/${orderId}`))
}
