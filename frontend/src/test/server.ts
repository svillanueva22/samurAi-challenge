import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

/** Prefijo de las rutas del servicio en los handlers: `${API}/dispatch`. */
export const API = '*/api'

/** Respuesta de un listado de una sola página, como la devuelve el servicio. */
export function pageResponse<T>(items: T[]) {
  return HttpResponse.json(items as never, {
    headers: { 'X-Total-Count': String(items.length) },
  })
}

/** Respuesta de error con el `detail` del servicio. */
export function errorResponse(status: number, detail = '[ERROR]') {
  return HttpResponse.json({ detail }, { status })
}

// Every list is empty by default; each test overrides what it needs with server.use(...).
export const handlers = [
  http.get(`${API}/dispatch`, () => pageResponse([])),
  http.get(`${API}/orders`, () => pageResponse([])),
  http.get(`${API}/orders/unfulfillable`, () => pageResponse([])),
  http.get(`${API}/stock`, () => pageResponse([])),
  http.get(`${API}/items`, () => pageResponse([])),
]

export const server = setupServer(...handlers)
