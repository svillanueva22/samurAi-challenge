import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http } from 'msw'
import { describe, expect, it } from 'vitest'

import { makeUnfulfillableLine, makeUnfulfillableOrder } from '../../test/data'
import { API, errorResponse, pageResponse, server } from '../../test/server'
import { renderApp } from '../../test/renderApp'
import type { UnfulfillableOrder } from '../../api/types'

function serveAlerts(orders: UnfulfillableOrder[]) {
  server.use(http.get(`${API}/orders/unfulfillable`, () => pageResponse(orders)))
}

describe('AlertasPage', () => {
  it('shows an order with one missing line', async () => {
    serveAlerts([makeUnfulfillableOrder()])

    renderApp('/alertas')

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Vendiste 1 orden que no podés cumplir',
      }),
    ).toBeInTheDocument()
    const window = screen.getByRole('article')
    expect(within(window).getByRole('heading', { name: '2000006523491' })).toBeInTheDocument()
    expect(within(window).getByText('Faltan 2')).toBeInTheDocument()
    expect(within(window).getByText('Colecta, pagada el 20/10, 13:05')).toBeInTheDocument()
    expect(within(window).getByText('Tiene que salir mañana')).toBeInTheDocument()
    expect(within(window).getByText('Auriculares Bluetooth')).toBeInTheDocument()
    expect(within(window).getByText('SKU AUR-BT-01')).toBeInTheDocument()
  })

  it('sums the missing units and repeats a row per line', async () => {
    serveAlerts([
      makeUnfulfillableOrder({
        due_status: 'overdue',
        required_dispatch_date: '2026-10-19',
        lines: [
          makeUnfulfillableLine({ sku: 'AUR-BT-01', requested: 2, available: 0, missing: 2 }),
          makeUnfulfillableLine({
            sku: 'REM-BAS-NEG-M',
            title: null,
            requested: 3,
            available: 1,
            missing: 2,
          }),
        ],
      }),
      makeUnfulfillableOrder({
        order_id: 2000006523495,
        logistic_type: null,
        date_closed: null,
        due_status: null,
        required_dispatch_date: null,
      }),
    ])

    renderApp('/alertas')

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Vendiste 2 órdenes que no podés cumplir',
      }),
    ).toBeInTheDocument()
    const [first, second] = screen.getAllByRole('article')
    expect(within(first).getByText('Faltan 4')).toBeInTheDocument()
    expect(within(first).getByText('Tenía que salir el lunes 19 de octubre')).toBeInTheDocument()
    expect(within(first).getAllByRole('link')).toHaveLength(2)
    expect(within(first).getByText('SKU REM-BAS-NEG-M')).toBeInTheDocument()
    expect(within(second).getByText('Sin envío')).toBeInTheDocument()
    expect(within(second).queryByText(/Tiene que salir|Tenía que salir/)).not.toBeInTheDocument()
  })

  it('says there are no sales at risk when there are no alerts', async () => {
    renderApp('/alertas')

    expect(
      await screen.findByRole('heading', { name: 'No tenés ventas en riesgo' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
  })

  it('offers a retry when the service fails', async () => {
    server.use(http.get(`${API}/orders/unfulfillable`, () => errorResponse(500)))

    renderApp('/alertas')

    expect(await screen.findByText(/No pudimos traer las alertas/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })

  it('links each row to the stock view', async () => {
    serveAlerts([makeUnfulfillableOrder()])
    const { router } = renderApp('/alertas')

    await userEvent.click(await screen.findByRole('link', { name: 'Ver stock de AUR-BT-01' }))

    expect(router.state.location.pathname).toBe('/stock')
  })
})
