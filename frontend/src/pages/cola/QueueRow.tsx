import type { QueuedOrder } from '../../api/types'
import { formatDateTime, logisticLabel } from '../../lib/format'
import { Button } from '../../ui/Button'
import { IconButton } from '../../ui/IconButton'
import { dispatchButtonId, keepButtonId, removeButtonId } from './focusIds'

interface QueueRowProps {
  order: QueuedOrder
  turn: number
  confirming: boolean
  busy: boolean
  onDispatch: () => void
  onAskRemove: () => void
  onKeep: () => void
  onRemove: () => void
}

export function QueueRow({
  order,
  turn,
  confirming,
  busy,
  onDispatch,
  onAskRemove,
  onKeep,
  onRemove,
}: QueueRowProps) {
  return (
    <tr>
      <td>{turn}</td>
      <th scope="row">{order.id}</th>
      <td>
        {order.items.map((item, index) => (
          <div key={index}>
            {item.quantity} × {item.title}
            {item.sku !== null && <small>{item.sku}</small>}
          </div>
        ))}
      </td>
      <td>{logisticLabel(order.logistic_type)}</td>
      <td>{order.date_closed !== null && formatDateTime(order.date_closed)}</td>
      <td>
        <div style={{ display: 'flex', gap: 8 }}>
          {confirming ? (
            <>
              <Button variant="deep" size="sm" disabled={busy} onClick={onRemove}>
                Sí, sacar
              </Button>
              <Button
                id={keepButtonId(order.id)}
                variant="line"
                size="sm"
                disabled={busy}
                onClick={onKeep}
              >
                Dejarla
              </Button>
            </>
          ) : (
            <>
              <Button
                id={dispatchButtonId(order.id)}
                variant="line"
                size="sm"
                disabled={busy}
                onClick={onDispatch}
              >
                Despachada
              </Button>
              <IconButton
                id={removeButtonId(order.id)}
                icon="x"
                shape="square"
                label={`Sacar la orden ${order.id} de la cola`}
                title="Sacar de la cola"
                disabled={busy}
                onClick={onAskRemove}
              />
            </>
          )}
        </div>
      </td>
    </tr>
  )
}
