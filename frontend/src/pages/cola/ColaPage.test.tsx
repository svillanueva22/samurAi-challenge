import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http } from 'msw'
import { expect, it } from 'vitest'

import { makeItem, makeQueuedOrder } from '../../test/data'
import { renderApp } from '../../test/renderApp'
import { API, errorResponse, pageResponse, server } from '../../test/server'

const overdue = makeQueuedOrder({
  id: 101,
  due_status: 'overdue',
  required_dispatch_date: '2026-10-19',
  items: [makeItem({ title: 'Mochila urbana gris', sku: 'MOC-URB-GRI' })],
})
const today = makeQueuedOrder({ id: 102, due_status: 'today' })
const tomorrow = makeQueuedOrder({
  id: 103,
  due_status: 'tomorrow',
  required_dispatch_date: '2026-10-21',
  items: [makeItem({ title: 'Remera lisa', sku: null, quantity: 2 })],
})

it('shows the queue as the service ordered it, grouped by due status', async () => {
  server.use(http.get(`${API}/dispatch`, () => pageResponse([overdue, today, tomorrow])))

  renderApp('/')

  expect(
    await screen.findByRole('heading', { level: 1, name: 'Te quedan 3 órdenes por preparar' }),
  ).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent(
    'Una ya tendría que haber salido y 1 sale hoy.',
  )
  const next = screen.getByRole('region', { name: 'Próxima a preparar' })
  expect(within(next).getByRole('heading', { name: '101' })).toBeInTheDocument()
  const groups = ['Atrasadas', 'Salen hoy', 'Salen mañana'].map((name) =>
    screen.getByRole('region', { name }),
  )
  expect(screen.queryByRole('region', { name: 'Salen más adelante' })).not.toBeInTheDocument()
  expect(within(groups[0]).getByText('Tenían que salir el lunes 19 de octubre')).toBeInTheDocument()
  expect(within(groups[2]).getByRole('rowheader', { name: '103' })).toBeInTheDocument()
  // The turn runs across groups.
  expect(within(groups[2]).getAllByRole('cell')[0]).toHaveTextContent('3')
})

it('dispatching removes the row and updates the next order', async () => {
  let dispatched = false
  server.use(
    http.get(`${API}/dispatch`, () => pageResponse(dispatched ? [today] : [overdue, today])),
    http.post(`${API}/dispatch/101/done`, () => {
      dispatched = true
      return new Response(null, { status: 200 })
    }),
  )
  const user = userEvent.setup()
  renderApp('/')
  const row = (await screen.findByRole('rowheader', { name: '101' })).closest('tr')!

  await user.click(within(row).getByRole('button', { name: 'Despachada' }))

  expect(await screen.findByText(/Orden 101 despachada\./)).toBeInTheDocument()
  expect(screen.queryByRole('rowheader', { name: '101' })).not.toBeInTheDocument()
  const next = screen.getByRole('region', { name: 'Próxima a preparar' })
  expect(within(next).getByRole('heading', { name: '102' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Despachada' })).toHaveFocus()
})

it('removing asks for confirmation and keeping the order does not call the service', async () => {
  let deletes = 0
  server.use(
    http.get(`${API}/dispatch`, () => pageResponse([overdue, today])),
    http.delete(`${API}/dispatch/101`, () => {
      deletes += 1
      return new Response(null, { status: 204 })
    }),
  )
  const user = userEvent.setup()
  renderApp('/')

  await user.click(await screen.findByRole('button', { name: 'Sacar la orden 101 de la cola' }))

  expect(screen.getByRole('button', { name: 'Dejarla' })).toHaveFocus()

  await user.click(screen.getByRole('button', { name: 'Dejarla' }))

  expect(screen.getByRole('button', { name: 'Sacar la orden 101 de la cola' })).toHaveFocus()
  expect(deletes).toBe(0)
})

it('confirming removal takes the order out of the queue', async () => {
  let removed = false
  server.use(
    http.get(`${API}/dispatch`, () => pageResponse(removed ? [today] : [overdue, today])),
    http.delete(`${API}/dispatch/101`, () => {
      removed = true
      return new Response(null, { status: 204 })
    }),
  )
  const user = userEvent.setup()
  renderApp('/')

  await user.click(await screen.findByRole('button', { name: 'Sacar la orden 101 de la cola' }))
  await user.click(screen.getByRole('button', { name: 'Sí, sacar' }))

  expect(await screen.findByText(/Orden 101 fuera de la cola\./)).toBeInTheDocument()
  expect(screen.queryByRole('rowheader', { name: '101' })).not.toBeInTheDocument()
})

it('the next order window asks before removing and keeping it returns the focus', async () => {
  let deletes = 0
  server.use(
    http.get(`${API}/dispatch`, () => pageResponse([overdue, today])),
    http.delete(`${API}/dispatch/101`, () => {
      deletes += 1
      return new Response(null, { status: 204 })
    }),
  )
  const user = userEvent.setup()
  renderApp('/')
  const next = await screen.findByRole('region', { name: 'Próxima a preparar' })

  await user.click(within(next).getByRole('button', { name: 'Sacar de la cola' }))

  expect(within(next).getByText('¿La sacás de la cola?')).toBeInTheDocument()
  expect(within(next).getByRole('button', { name: 'Dejarla' })).toHaveFocus()
  // The row of the same order keeps its own actions.
  const row = screen.getByRole('rowheader', { name: '101' }).closest('tr')!
  expect(within(row).getByRole('button', { name: 'Despachada' })).toBeInTheDocument()

  await user.click(within(next).getByRole('button', { name: 'Dejarla' }))

  expect(within(next).getByRole('button', { name: 'Sacar de la cola' })).toHaveFocus()
  expect(deletes).toBe(0)
})

it('removing from the next order window takes it out and shows the following one', async () => {
  let removed = false
  server.use(
    http.get(`${API}/dispatch`, () => pageResponse(removed ? [today] : [overdue, today])),
    http.delete(`${API}/dispatch/101`, () => {
      removed = true
      return new Response(null, { status: 204 })
    }),
  )
  const user = userEvent.setup()
  renderApp('/')
  const next = await screen.findByRole('region', { name: 'Próxima a preparar' })

  await user.click(within(next).getByRole('button', { name: 'Sacar de la cola' }))
  await user.click(within(next).getByRole('button', { name: 'Sí, sacar' }))

  expect(await screen.findByText(/Orden 101 fuera de la cola\./)).toBeInTheDocument()
  expect(screen.queryByRole('rowheader', { name: '101' })).not.toBeInTheDocument()
  expect(within(next).getByRole('heading', { name: '102' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Despachada' })).toHaveFocus()
})

it('keeps the order in the list and says so when dispatching fails', async () => {
  server.use(
    http.get(`${API}/dispatch`, () => pageResponse([overdue])),
    http.post(`${API}/dispatch/101/done`, () => errorResponse(500)),
  )
  const user = userEvent.setup()
  renderApp('/')
  const row = (await screen.findByRole('rowheader', { name: '101' })).closest('tr')!

  await user.click(within(row).getByRole('button', { name: 'Despachada' }))

  expect(
    await screen.findByText(/No pudimos actualizar la orden 101\. Probá otra vez\./),
  ).toBeInTheDocument()
  expect(screen.getByRole('rowheader', { name: '101' })).toBeInTheDocument()
  expect(within(row).getByRole('button', { name: 'Despachada' })).toBeEnabled()
})

it('shows an error with a retry when the queue cannot be loaded', async () => {
  server.use(http.get(`${API}/dispatch`, () => errorResponse(500)))

  renderApp('/')

  expect(await screen.findByText('No pudimos traer tu cola')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
})
