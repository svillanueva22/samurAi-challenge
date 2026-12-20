import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http } from 'msw'
import { describe, expect, it } from 'vitest'

import { API, pageResponse, server } from '../../test/server'
import { makeListedOrder } from '../../test/data'
import { renderApp } from '../../test/renderApp'

// Records the query string of every GET /orders and answers with `orders`.
function mockOrders(orders = [makeListedOrder()]) {
  const requests: URLSearchParams[] = []
  server.use(
    http.get(`${API}/orders`, ({ request }) => {
      requests.push(new URL(request.url).searchParams)
      return pageResponse(orders)
    }),
  )
  return requests
}

describe('Órdenes', () => {
  it('shows the orders with their status and fulfillment situation', async () => {
    mockOrders([makeListedOrder({ fulfillment_status: 'insufficient_stock' })])

    renderApp('/ordenes')

    const row = (await screen.findByRole('rowheader', { name: '2000006523481' })).closest('tr')!
    expect(within(row).getByText('Pagada')).toBeInTheDocument()
    expect(within(row).getByText('Falta stock')).toBeInTheDocument()
    expect(within(row).getByText('1 × Botella térmica 750 ml')).toBeInTheDocument()
  })

  it.each([
    ['Pagadas', 'status', 'paid'],
    ['Confirmadas', 'status', 'confirmed'],
    ['Canceladas', 'status', 'cancelled'],
    ['Flex', 'logistic_type', 'self_service'],
    ['Colecta', 'logistic_type', 'cross_docking'],
    ['Punto de despacho', 'logistic_type', 'drop_off'],
    ['Full', 'logistic_type', 'fulfillment'],
  ])('sends %s as %s=%s', async (label, param, value) => {
    const requests = mockOrders()
    renderApp('/ordenes')
    await screen.findByRole('rowheader')

    await userEvent.click(screen.getByRole('button', { name: label }))

    await waitFor(() => expect(requests.at(-1)?.get(param)).toBe(value))
  })

  it('combines both filters and drops one when picking "Todas"', async () => {
    const requests = mockOrders()
    renderApp('/ordenes')
    await screen.findByRole('rowheader')

    await userEvent.click(screen.getByRole('button', { name: 'Pagadas' }))
    await userEvent.click(screen.getByRole('button', { name: 'Flex' }))
    await waitFor(() => {
      expect(requests.at(-1)?.get('status')).toBe('paid')
      expect(requests.at(-1)?.get('logistic_type')).toBe('self_service')
    })

    await userEvent.click(screen.getByRole('button', { name: 'Todas' }))
    await waitFor(() => {
      expect(requests.at(-1)?.has('status')).toBe(false)
      expect(requests.at(-1)?.get('logistic_type')).toBe('self_service')
    })
  })

  it('applies the filters present in the URL and ignores unknown values', async () => {
    const requests = mockOrders()

    renderApp('/ordenes?status=paid&logistic_type=bogus')

    await screen.findByRole('rowheader')
    expect(requests[0].get('status')).toBe('paid')
    expect(requests[0].has('logistic_type')).toBe(false)
    expect(screen.getByRole('button', { name: 'Pagadas' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Todos' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('offers "Ver todas" when the filters match nothing and asks again without filters', async () => {
    const requests: URLSearchParams[] = []
    server.use(
      http.get(`${API}/orders`, ({ request }) => {
        const params = new URL(request.url).searchParams
        requests.push(params)
        return pageResponse(params.has('status') ? [] : [makeListedOrder()])
      }),
    )

    renderApp('/ordenes?status=cancelled')

    expect(await screen.findByText('No hay órdenes con esos filtros')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Ver todas' }))

    expect(await screen.findByRole('rowheader', { name: '2000006523481' })).toBeInTheDocument()
    expect(requests.at(-1)?.has('status')).toBe(false)
    expect(screen.getByRole('status')).toHaveTextContent('1 orden')
  })

  it('shows an unknown status readable without breaking', async () => {
    mockOrders([makeListedOrder({ status: 'some_new_status' as never })])

    renderApp('/ordenes')

    expect(await screen.findByText('Some new status')).toBeInTheDocument()
  })
})
