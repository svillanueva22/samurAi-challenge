import { useSearchParams } from 'react-router'

import { useOrders } from '../../api/orders'
import type { LogisticType, OrderStatus } from '../../api/types'
import { logisticLabel, plural } from '../../lib/format'
import { Button } from '../../ui/Button'
import { EmptyState } from '../../ui/EmptyState'
import { ErrorState } from '../../ui/ErrorState'
import { FilterGroup, type FilterOption } from '../../ui/FilterGroup'
import { LoadingState } from '../../ui/LoadingState'
import { PageHeader } from '../../ui/PageHeader'
import { OrdersTable } from './OrdersTable'

type StatusFilter = Extract<OrderStatus, 'paid' | 'confirmed' | 'cancelled'>

const STATUS_OPTIONS: FilterOption<StatusFilter | ''>[] = [
  { value: '', label: 'Todas' },
  { value: 'paid', label: 'Pagadas' },
  { value: 'confirmed', label: 'Confirmadas' },
  { value: 'cancelled', label: 'Canceladas' },
]

const LOGISTIC_TYPES: LogisticType[] = ['self_service', 'cross_docking', 'drop_off', 'fulfillment']

const LOGISTIC_OPTIONS: FilterOption<LogisticType | ''>[] = [
  { value: '', label: 'Todos' },
  ...LOGISTIC_TYPES.map((value) => ({ value, label: logisticLabel(value) })),
]

// A value from the URL that is not an option counts as "all": the service never gets garbage.
function validValue<T extends string>(options: FilterOption<T | ''>[], raw: string | null): T | '' {
  const match = options.find((option) => option.value === raw)
  return match ? match.value : ''
}

export function OrdenesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const status = validValue(STATUS_OPTIONS, searchParams.get('status'))
  const logisticType = validValue(LOGISTIC_OPTIONS, searchParams.get('logistic_type'))

  const orders = useOrders({
    status: status || null,
    logistic_type: logisticType || null,
  })

  function setFilter(key: 'status' | 'logistic_type', value: string) {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    setSearchParams(next)
  }

  const hasFilters = status !== '' || logisticType !== ''
  const { data } = orders
  const rows = data?.pages.flatMap((page) => page.items) ?? []

  let content
  if (data) {
    content =
      rows.length > 0 ? (
        <>
          <OrdersTable orders={rows} busy={orders.isPlaceholderData} />
          {orders.hasNextPage && (
            <div>
              <Button
                variant="secondary"
                size="sm"
                disabled={orders.isFetchingNextPage}
                onClick={() => void orders.fetchNextPage()}
              >
                Ver más órdenes
              </Button>
            </div>
          )}
        </>
      ) : hasFilters ? (
        <EmptyState
          title="No hay órdenes con esos filtros"
          action={
            <Button variant="deep" size="sm" onClick={() => setSearchParams({})}>
              Ver todas
            </Button>
          }
        />
      ) : (
        <EmptyState title="Todavía no tenés órdenes" />
      )
  } else if (orders.isError) {
    content = (
      <ErrorState
        error={orders.error}
        message="No pudimos traer tus órdenes."
        onRetry={() => void orders.refetch()}
      />
    )
  } else {
    content = <LoadingState label="Cargando órdenes" />
  }

  return (
    <>
      <PageHeader title="Tus órdenes" />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '20px 40px' }}>
        <FilterGroup
          label="Estado"
          showLabel
          options={STATUS_OPTIONS}
          value={status}
          onChange={(value) => setFilter('status', value)}
        />
        <FilterGroup
          label="Envío"
          showLabel
          options={LOGISTIC_OPTIONS}
          value={logisticType}
          onChange={(value) => setFilter('logistic_type', value)}
        />
      </div>
      {data && (
        <p
          role="status"
          style={{ fontSize: 14, lineHeight: '20px', color: 'var(--text-muted)' }}
        >
          {plural(data.pages[0].total, 'orden', 'órdenes')}
        </p>
      )}
      {content}
    </>
  )
}
