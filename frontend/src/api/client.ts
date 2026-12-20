// The only place that calls fetch. Views use the hooks in this folder.

const API_PREFIX = '/api'
export const PAGE_SIZE = 100 // the service's maximum

/** El servicio respondió con un error. El mensaje es su `detail`. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
  }
}

/** No se pudo llegar al servicio. */
export class NetworkError extends Error {
  constructor() {
    super('No se pudo conectar con el servicio')
    this.name = 'NetworkError'
  }
}

export interface Page<T> {
  items: T[]
  total: number // X-Total-Count
  nextPath: string | null // the Link rel="next" path, ready for getPage
}

type Params = Record<string, string | number | null | undefined>

export function buildPath(path: string, params: Params = {}): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `${path}?${query}` : path
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  // Absolute URL: Node's fetch (tests) does not resolve relative ones.
  const url = new URL(API_PREFIX + path, window.location.origin)
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new NetworkError()
  }
  if (!response.ok) throw new ApiError(response.status, await readDetail(response))
  return response
}

async function readDetail(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json()
    if (typeof body === 'object' && body !== null && 'detail' in body) {
      const { detail } = body
      if (typeof detail === 'string') return detail
    }
  } catch {
    // Not JSON: fall back to the status text.
  }
  return response.statusText || `Error ${response.status}`
}

export async function getPage<T>(path: string): Promise<Page<T>> {
  const response = await request(path)
  const items = (await response.json()) as T[]
  return {
    items,
    total: Number(response.headers.get('X-Total-Count') ?? items.length),
    nextPath: nextLink(response.headers.get('Link')),
  }
}

/** Sigue `Link rel="next"` hasta la última página. Para listas que la vista muestra enteras. */
export async function getAllPages<T>(path: string, params: Params = {}): Promise<Page<T>> {
  let page = await getPage<T>(buildPath(path, { ...params, page_size: PAGE_SIZE }))
  const items = [...page.items]
  while (page.nextPath) {
    page = await getPage<T>(page.nextPath)
    items.push(...page.items)
  }
  return { items, total: page.total, nextPath: null }
}

export async function getOne<T>(path: string): Promise<T> {
  const response = await request(path)
  return (await response.json()) as T
}

export async function post(path: string): Promise<void> {
  await request(path, { method: 'POST' })
}

export async function del(path: string): Promise<void> {
  await request(path, { method: 'DELETE' })
}

// Link: </orders?page=2&page_size=50>; rel="next", ... -> /orders?page=2&page_size=50
function nextLink(header: string | null): string | null {
  const match = header?.match(/<([^>]+)>;\s*rel="next"/)
  return match ? match[1] : null
}
