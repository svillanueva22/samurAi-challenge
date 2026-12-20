import { screen } from '@testing-library/react'
import { http } from 'msw'
import { expect, it } from 'vitest'

import { makeQueuedOrder, makeUnfulfillableOrder } from '../test/data'
import { renderApp } from '../test/renderApp'
import { API, pageResponse, server } from '../test/server'

it('shows the real queue and alert counts and marks the current route', async () => {
  server.use(
    http.get(`${API}/dispatch`, () =>
      pageResponse([makeQueuedOrder({ id: 1 }), makeQueuedOrder({ id: 2 })]),
    ),
    http.get(`${API}/orders/unfulfillable`, () => pageResponse([makeUnfulfillableOrder()])),
  )

  renderApp('/stock')

  const nav = screen.getByRole('navigation', { name: 'Secciones' })
  expect(await screen.findByRole('link', { name: 'Cola 2' })).toBeInTheDocument()
  expect(await screen.findByRole('link', { name: 'Alertas 1' })).toBeInTheDocument()
  expect(nav.querySelector('[aria-current="page"]')).toHaveTextContent('Stock')
})
