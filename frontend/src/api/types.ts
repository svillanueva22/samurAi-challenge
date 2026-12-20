// Shapes the service returns. See frontend/CONTRATO.md.

export type LogisticType = 'self_service' | 'cross_docking' | 'drop_off' | 'fulfillment'

export type OrderStatus =
  | 'confirmed'
  | 'payment_required'
  | 'payment_in_process'
  | 'partially_paid'
  | 'paid'
  | 'partially_refunded'
  | 'pending_cancel'
  | 'cancelled'
  | 'invalid'

export type OrderStockStatus =
  | 'none'
  | 'deducted'
  | 'returned'
  | 'insufficient'
  | 'fulfillment'
  | 'untracked'
  | 'counted_in_snapshot'

/** Cuándo sale una orden respecto de hoy, en hora argentina. Lo decide el servicio. */
export type DueStatus = 'overdue' | 'today' | 'tomorrow' | 'later'

/** En qué está el despacho de una orden. Lo decide el servicio. */
export type FulfillmentStatus =
  | 'awaiting_payment'
  | 'queued'
  | 'dispatched'
  | 'removed'
  | 'insufficient_stock'
  | 'fulfillment'
  | 'stock_returned'
  | 'cancelled'
  | 'none'

export type PublicationStatus = 'active' | 'paused' | 'closed' | 'under_review' | 'inactive'

export interface OrderItem {
  item_id: string
  variation_id: number | null
  sku: string | null
  title: string
  quantity: number
  unit_price: string // exact decimal
}

export interface Order {
  id: number
  status: OrderStatus
  date_created: string // ISO with offset
  date_closed: string | null // payment date; null if unpaid
  last_updated: string
  total_amount: string // exact decimal
  currency_id: string
  shipping_id: number | null
  logistic_type: LogisticType | null // null if the order has no shipment
  items: OrderItem[]
  stock_status: OrderStockStatus
  required_dispatch_date: string | null // YYYY-MM-DD, Argentine calendar day
  dispatched_at: string | null
  dispatch_removed_at: string | null
}

/** GET /orders */
export interface ListedOrder extends Order {
  fulfillment_status: FulfillmentStatus
}

/** GET /dispatch, already in preparation order. */
export interface QueuedOrder extends Order {
  required_dispatch_date: string
  due_status: DueStatus
}

/** GET /orders/unfulfillable */
export interface UnfulfillableLine {
  sku: string
  title: string | null
  requested: number
  available: number
  missing: number
}

export interface UnfulfillableOrder {
  order_id: number
  alert_id: number
  alerted_at: string
  logistic_type: LogisticType | null
  date_closed: string | null
  required_dispatch_date: string | null // when it would have to ship; null without a shipment
  due_status: DueStatus | null
  lines: UnfulfillableLine[]
}

/** A publication, or one of its variations, that sells a SKU. */
export interface Listing {
  publication_id: string
  variation_id: number | null // null if the publication has no variations
  title: string
  variation_label: string | null // "Negro / M"
  status: PublicationStatus
}

/** GET /stock */
export interface StockEntry {
  sku: string
  stock: number
  counted_at: string
  listings: Listing[]
}

export interface Variation {
  marketplace_variation_id: number | null
  sku: string | null // null = not tracked in stock
  label: string | null
  status: 'active' | 'paused'
  paused_reason: 'out_of_stock' | null
}

/** GET /items */
export interface Publication {
  id: string
  title: string
  status: PublicationStatus
  paused_reason: 'out_of_stock' | null
  variations: Variation[]
}

/** GET /stock/{sku} */
export interface SkuStock {
  sku: string
  stock: number
  counted_at: string
  publications: Publication[]
}

export interface OrderFilters {
  status: OrderStatus | null
  logistic_type: LogisticType | null
}
