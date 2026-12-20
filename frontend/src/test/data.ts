// Test data builders. Only tests use them: production code never carries sample data.

import type {
  Listing,
  ListedOrder,
  Order,
  OrderItem,
  Publication,
  QueuedOrder,
  StockEntry,
  UnfulfillableLine,
  UnfulfillableOrder,
  Variation,
} from '../api/types'

export function makeItem(overrides: Partial<OrderItem> = {}): OrderItem {
  return {
    item_id: 'MLA1402233103',
    variation_id: null,
    sku: 'BOT-ACE-750',
    title: 'Botella térmica 750 ml',
    quantity: 1,
    unit_price: '28900',
    ...overrides,
  }
}

function makeOrder(overrides: Partial<Order> = {}): Order {
  return {
    id: 2000006523481,
    status: 'paid',
    date_created: '2026-10-20T13:00:00Z',
    date_closed: '2026-10-20T13:02:00Z', // 10:02 in Argentina
    last_updated: '2026-10-20T13:02:00Z',
    total_amount: '28900',
    currency_id: 'ARS',
    shipping_id: 44001,
    logistic_type: 'self_service',
    items: [makeItem()],
    stock_status: 'deducted',
    required_dispatch_date: '2026-10-20',
    dispatched_at: null,
    dispatch_removed_at: null,
    ...overrides,
  }
}

export function makeQueuedOrder(overrides: Partial<QueuedOrder> = {}): QueuedOrder {
  return { ...makeOrder(), required_dispatch_date: '2026-10-20', due_status: 'today', ...overrides }
}

export function makeListedOrder(overrides: Partial<ListedOrder> = {}): ListedOrder {
  return { ...makeOrder(), fulfillment_status: 'queued', ...overrides }
}

export function makeListing(overrides: Partial<Listing> = {}): Listing {
  return {
    publication_id: 'MLA1402233103',
    variation_id: null,
    title: 'Botella térmica 750 ml',
    variation_label: null,
    status: 'active',
    ...overrides,
  }
}

export function makeStockEntry(overrides: Partial<StockEntry> = {}): StockEntry {
  return {
    sku: 'BOT-ACE-750',
    stock: 9,
    counted_at: '2026-10-20T09:00:00Z',
    listings: [makeListing()],
    ...overrides,
  }
}

export function makeVariation(overrides: Partial<Variation> = {}): Variation {
  return {
    marketplace_variation_id: null,
    sku: 'BOT-ACE-750',
    label: null,
    status: 'active',
    paused_reason: null,
    ...overrides,
  }
}

export function makePublication(overrides: Partial<Publication> = {}): Publication {
  return {
    id: 'MLA1402233103',
    title: 'Botella térmica 750 ml',
    status: 'active',
    paused_reason: null,
    variations: [makeVariation()],
    ...overrides,
  }
}

export function makeUnfulfillableLine(
  overrides: Partial<UnfulfillableLine> = {},
): UnfulfillableLine {
  return {
    sku: 'AUR-BT-01',
    title: 'Auriculares Bluetooth',
    requested: 2,
    available: 0,
    missing: 2,
    ...overrides,
  }
}

export function makeUnfulfillableOrder(
  overrides: Partial<UnfulfillableOrder> = {},
): UnfulfillableOrder {
  return {
    order_id: 2000006523491,
    alert_id: 1,
    alerted_at: '2026-10-20T16:05:01Z',
    logistic_type: 'cross_docking',
    date_closed: '2026-10-20T16:05:00Z', // 13:05 in Argentina
    required_dispatch_date: '2026-10-21',
    due_status: 'tomorrow',
    lines: [makeUnfulfillableLine()],
    ...overrides,
  }
}
