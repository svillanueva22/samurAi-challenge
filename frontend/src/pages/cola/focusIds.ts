// DOM ids the queue moves the focus to after an action.

export const EMPTY_ACTION_ID = 'queue-empty-action'
export const NEXT_REMOVE_ID = 'next-order-remove'
export const NEXT_KEEP_ID = 'next-order-keep'

export function dispatchButtonId(orderId: number): string {
  return `dispatch-${orderId}`
}
