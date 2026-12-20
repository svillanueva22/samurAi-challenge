import type { ListedOrder } from '../../api/types'
import { formatAmount, formatDateTime, logisticLabel } from '../../lib/format'
import { StatusPill } from '../../ui/StatusPill'
import { fulfillmentLabel, statusDisplay } from './orderLabels'

export function OrdersTable({ orders, busy }: { orders: ListedOrder[]; busy: boolean }) {
  return (
    <section className="sa-window" aria-label="Listado de órdenes" aria-busy={busy}>
      <div className="scroll">
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: '18%' }}>
                Orden
              </th>
              <th scope="col" style={{ width: '12%' }}>
                Pagada
              </th>
              <th scope="col" style={{ width: '26%' }}>
                Ítems
              </th>
              <th scope="col" style={{ width: '13%' }}>
                Envío
              </th>
              <th scope="col" style={{ width: '11%', textAlign: 'right' }}>
                Total
              </th>
              <th scope="col" style={{ width: '20%' }}>
                Estado
              </th>
            </tr>
          </thead>
          <tbody>
            {orders.map((order) => {
              const status = statusDisplay(order.status)
              const detail = fulfillmentLabel(order.fulfillment_status)
              return (
                <tr key={order.id}>
                  <th scope="row">{order.id}</th>
                  <td>{order.date_closed ? formatDateTime(order.date_closed) : 'Sin pagar'}</td>
                  <td>
                    {order.items.map((item) => `${item.quantity} × ${item.title}`).join(', ')}
                  </td>
                  <td>{logisticLabel(order.logistic_type)}</td>
                  <td style={{ textAlign: 'right' }}>{formatAmount(order.total_amount)}</td>
                  <td>
                    <div
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'flex-start',
                        gap: 4,
                      }}
                    >
                      <StatusPill tone={status.tone}>{status.label}</StatusPill>
                      {detail && (
                        <small
                          style={
                            order.fulfillment_status === 'insufficient_stock'
                              ? { color: 'var(--danger-ink)', fontWeight: 600 }
                              : undefined
                          }
                        >
                          {detail}
                        </small>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
