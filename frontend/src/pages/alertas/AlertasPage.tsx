import { useUnfulfillableOrders } from '../../api/unfulfillable'
import { plural } from '../../lib/format'
import { ErrorState } from '../../ui/ErrorState'
import { LoadingState } from '../../ui/LoadingState'
import { PageHeader } from '../../ui/PageHeader'
import { AlertaWindow } from './AlertaWindow'

export function AlertasPage() {
  const { data, error, isError, refetch } = useUnfulfillableOrders()

  if (data !== undefined) {
    const orders = data.items
    if (orders.length === 0) {
      return (
        <PageHeader
          title="No tenés ventas en riesgo"
          description="Todas tus ventas pagas tienen stock para salir."
        />
      )
    }
    return (
      <>
        <PageHeader
          title={`Vendiste ${plural(orders.length, 'orden', 'órdenes')} que no podés cumplir`}
          description={
            <>
              Están pagas pero no hay stock, así que no entraron en la cola. Reponé o cancelá la
              venta en <span className="sa-mark-ml">Mercado Libre</span>.
            </>
          }
        />
        {orders.map((order) => (
          <AlertaWindow key={order.order_id} order={order} />
        ))}
      </>
    )
  }

  if (isError) {
    return (
      <>
        <PageHeader title="Alertas" />
        <ErrorState
          error={error}
          message="No pudimos traer las alertas."
          onRetry={() => void refetch()}
        />
      </>
    )
  }

  return (
    <>
      <PageHeader title="Trayendo tus alertas" />
      <LoadingState label="Cargando alertas" />
    </>
  )
}
