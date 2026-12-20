import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'

import { ApiError } from '../../api/client'
import { useDispatchQueue, useMarkDispatched, useRemoveFromDispatch } from '../../api/dispatch'
import { queryKeys } from '../../api/queryKeys'
import type { Page } from '../../api/client'
import type { QueuedOrder } from '../../api/types'
import { Button } from '../../ui/Button'
import { EmptyState } from '../../ui/EmptyState'
import { ErrorState } from '../../ui/ErrorState'
import { LoadingState } from '../../ui/LoadingState'
import { PageHeader } from '../../ui/PageHeader'
import {
  dispatchButtonId,
  EMPTY_ACTION_ID,
  keepButtonId,
  NEXT_KEEP_ID,
  NEXT_REMOVE_ID,
  removeButtonId,
} from './focusIds'
import { GROUPS } from './groups'
import { queueSummary, queueTitle } from './headline'
import { NextOrderWindow } from './NextOrderWindow'
import { QueueGroup } from './QueueGroup'

// The same order can be taken out from the "Próxima a preparar" window or from its row, so
// the confirmation remembers where it was asked and shows up only there.
interface Confirming {
  orderId: number
  place: 'window' | 'row'
}

export function ColaPage() {
  const queue = useDispatchQueue()
  const markDispatched = useMarkDispatched()
  const removeFromDispatch = useRemoveFromDispatch()
  const queryClient = useQueryClient()

  const [confirming, setConfirming] = useState<Confirming | null>(null)
  const [busyIds, setBusyIds] = useState<number[]>([])
  const [message, setMessage] = useState<string | null>(null)
  // A ref, not state: it only tells the effect below which element id to focus after a render.
  const focusTarget = useRef<string | null>(null)

  useEffect(() => {
    if (focusTarget.current === null) return
    const element = document.getElementById(focusTarget.current)
    if (element) {
      element.focus()
      focusTarget.current = null
    }
    // Runs again on every re-render the action causes, in case the target was not there yet.
  }, [queue.data, message, busyIds, confirming])

  async function leaveQueue(
    order: QueuedOrder,
    action: (orderId: number) => Promise<void>,
    successMessage: string,
  ) {
    const index = queue.data?.items.findIndex((o) => o.id === order.id) ?? 0
    setConfirming(null)
    setBusyIds((ids) => [...ids, order.id])
    let result: string
    try {
      await action(order.id)
      result = successMessage
    } catch (error) {
      const gone = error instanceof ApiError && (error.status === 404 || error.status === 409)
      result = gone
        ? `La orden ${order.id} ya no estaba en la cola.`
        : `No pudimos actualizar la orden ${order.id}. Probá otra vez.`
    }
    // The hook refreshed the cache before resolving, so this is already the new queue.
    const items = queryClient.getQueryData<Page<QueuedOrder>>(queryKeys.dispatch)?.items ?? []
    const next = items[Math.min(index, items.length - 1)]
    focusTarget.current = next ? dispatchButtonId(next.id) : EMPTY_ACTION_ID
    setMessage(result)
    setBusyIds((ids) => ids.filter((id) => id !== order.id))
  }

  function dispatchOrder(order: QueuedOrder) {
    return leaveQueue(order, markDispatched.mutateAsync, `Orden ${order.id} despachada.`)
  }

  function removeOrder(order: QueuedOrder) {
    return leaveQueue(order, removeFromDispatch.mutateAsync, `Orden ${order.id} fuera de la cola.`)
  }

  if (!queue.data) {
    if (queue.isError) {
      return (
        <>
          <PageHeader
            live
            title="No pudimos traer tu cola"
            description="Tus órdenes siguen guardadas en el servicio."
          />
          <ErrorState
            error={queue.error}
            message="No pudimos traer la cola."
            onRetry={queue.refetch}
          />
        </>
      )
    }
    return (
      <>
        <PageHeader live title="Trayendo tu cola" description="Un segundo." />
        <LoadingState label="Trayendo tu cola" />
      </>
    )
  }

  const items = queue.data.items
  const description = [message, queueSummary(items)]
    // After an action the "all done" line would repeat the announcement.
    .filter((line, i) => line !== null && !(i === 1 && items.length === 0 && message !== null))
    .join(' ')

  return (
    <>
      <PageHeader live title={queueTitle(items.length)} description={description} />
      {items.length === 0 ? (
        <EmptyState
          title="No hay nada para preparar"
          action={
            <Button id={EMPTY_ACTION_ID} variant="deep" size="sm" to="/ordenes">
              Ver todas las órdenes
            </Button>
          }
        >
          Cuando entre una orden paga con Flex, Colecta o Punto de despacho, aparece acá con su
          fecha límite.
        </EmptyState>
      ) : (
        <>
          <NextOrderWindow
            order={items[0]}
            busy={busyIds.includes(items[0].id)}
            confirming={confirming?.place === 'window' && confirming.orderId === items[0].id}
            onDispatch={() => dispatchOrder(items[0])}
            onAskRemove={() => {
              focusTarget.current = NEXT_KEEP_ID
              setConfirming({ orderId: items[0].id, place: 'window' })
            }}
            onKeep={() => {
              focusTarget.current = NEXT_REMOVE_ID
              setConfirming(null)
            }}
            onRemove={() => removeOrder(items[0])}
          />
          {GROUPS.map(({ status }) => {
            const entries = items
              .map((order, index) => ({ order, turn: index + 1 }))
              .filter(({ order }) => order.due_status === status)
            if (entries.length === 0) return null
            return (
              <QueueGroup
                key={status}
                status={status}
                entries={entries}
                confirmingId={confirming?.place === 'row' ? confirming.orderId : null}
                busyIds={busyIds}
                onDispatch={dispatchOrder}
                onAskRemove={(order) => {
                  focusTarget.current = keepButtonId(order.id)
                  setConfirming({ orderId: order.id, place: 'row' })
                }}
                onKeep={(order) => {
                  focusTarget.current = removeButtonId(order.id)
                  setConfirming(null)
                }}
                onRemove={removeOrder}
              />
            )
          })}
        </>
      )}
    </>
  )
}
