-- Full database schema. It runs on every startup against an empty database
-- (see reset_database), so there are no migrations: each stage adds its tables here.
--
-- Conventions:
--   - Dates: UTC TEXT in a fixed format (%Y-%m-%dT%H:%M:%S.%fZ), comparable as text.
--   - Amounts: TEXT holding the exact Decimal.

-- Seller orders, as the marketplace last returned them.
CREATE TABLE orders (
    id            INTEGER PRIMARY KEY,  -- order id in the marketplace
    status        TEXT    NOT NULL,
    date_created  TEXT    NOT NULL,
    date_closed   TEXT,                 -- payment date; NULL if not paid
    last_updated  TEXT    NOT NULL,     -- order version: an upsert only overwrites if it's newer
    total_amount  TEXT    NOT NULL,
    currency_id   TEXT    NOT NULL,
    shipping_id   INTEGER,
    logistic_type TEXT,                 -- NULL if the order has no shipment
    stock_status  TEXT    NOT NULL DEFAULT 'none'  -- ours: effect of the order on stock; upserts never write it
        CHECK (stock_status IN ('none', 'deducted', 'returned', 'insufficient',
                                'fulfillment', 'untracked', 'counted_in_snapshot')),
    required_dispatch_date TEXT,        -- ours; YYYY-MM-DD, Argentine calendar day; NULL if it never entered the queue; upserts never write it
    dispatched_at          TEXT,        -- ours; UTC; the seller marked it as dispatched; upserts never write it
    dispatch_removed_at    TEXT         -- ours; UTC; the seller took it out of the queue; upserts never write it
);
CREATE INDEX idx_orders_listing       ON orders (date_created DESC, id DESC);
CREATE INDEX idx_orders_status        ON orders (status);
CREATE INDEX idx_orders_logistic_type ON orders (logistic_type);

-- The dispatch queue: orders pending preparation, already in dispatch order.
-- SQLite only uses a partial index if the query's WHERE contains the same terms:
-- the adapter repeats this WHERE verbatim (_DISPATCH_QUEUE_CONDITION).
CREATE INDEX idx_orders_dispatch_queue
    ON orders (required_dispatch_date, date_closed, id)
    WHERE status = 'paid' AND required_dispatch_date IS NOT NULL
      AND dispatched_at IS NULL AND dispatch_removed_at IS NULL;

-- Order lines. Replaced entirely on every upsert.
CREATE TABLE order_items (
    order_id     INTEGER NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    position     INTEGER NOT NULL,      -- position within the order; item_id isn't assumed unique
    item_id      TEXT    NOT NULL,
    variation_id INTEGER,
    sku          TEXT,
    title        TEXT    NOT NULL,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   TEXT    NOT NULL,
    PRIMARY KEY (order_id, position)
);

-- Marketplace notification queue. The webhook enqueues and a worker processes.
CREATE TABLE notifications (
    id                   TEXT    PRIMARY KEY,  -- notification _id; deduplicates retries
    topic                TEXT    NOT NULL,
    resource             TEXT    NOT NULL,
    user_id              INTEGER NOT NULL,
    application_id       INTEGER NOT NULL,
    marketplace_attempts INTEGER NOT NULL,     -- marketplace delivery attempts
    sent                 TEXT    NOT NULL,
    received             TEXT    NOT NULL,
    status               TEXT    NOT NULL
        CHECK (status IN ('pending', 'processing', 'done', 'discarded', 'failed')),
    attempts             INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),  -- our attempts
    next_attempt_at      TEXT    NOT NULL,
    locked_until         TEXT,                 -- lease while in processing
    last_error           TEXT,
    enqueued_at          TEXT    NOT NULL,
    processed_at         TEXT                  -- when it reached a terminal state
);
CREATE INDEX idx_notifications_ready ON notifications (status, next_attempt_at);

-- Warehouse products: one row per SKU with its current stock.
CREATE TABLE products (
    id         INTEGER PRIMARY KEY,                      -- ours; never leaves the adapter
    sku        TEXT    NOT NULL UNIQUE,
    stock      INTEGER NOT NULL CHECK (stock >= 0),  -- integrity backstop: the service validates first
    counted_at TEXT    NOT NULL                      -- as_of of the warehouse count
);

-- Stock ledger: what each order deducted (sale) and gave back (return) per product.
CREATE TABLE stock_movements (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders (id),
    product_id INTEGER NOT NULL REFERENCES products (id),
    kind       TEXT    NOT NULL CHECK (kind IN ('sale', 'return')),
    quantity   INTEGER NOT NULL CHECK (quantity > 0),  -- the sign comes from kind
    created_at TEXT    NOT NULL,
    UNIQUE (order_id, product_id, kind)                -- makes each movement idempotent
);

-- Seller publications (a Meli "item").
CREATE TABLE publications (
    id            TEXT PRIMARY KEY,     -- marketplace id (MLA...)
    title         TEXT NOT NULL,
    status        TEXT NOT NULL
        CHECK (status IN ('active', 'paused', 'closed', 'under_review', 'inactive')),
    paused_reason TEXT CHECK (paused_reason IN ('out_of_stock'))  -- only set when we paused it
);

-- Publication variations. An item without variations has one synthetic variation
-- (marketplace_variation_id NULL), so pause logic always works on variations.
CREATE TABLE variations (
    id                       INTEGER PRIMARY KEY,  -- ours; never leaves the adapter
    publication_id           TEXT    NOT NULL REFERENCES publications (id),
    marketplace_variation_id INTEGER,              -- NULL in the synthetic variation
    product_id               INTEGER REFERENCES products (id),  -- NULL = not tracked in stock
    label                    TEXT,                 -- e.g. "Negro / M"; NULL in the synthetic variation
    status                   TEXT    NOT NULL CHECK (status IN ('active', 'paused')),
    paused_reason            TEXT    CHECK (paused_reason IN ('out_of_stock'))
);
-- IFNULL: in a UNIQUE index two NULLs don't collide, and a publication has a single synthetic variation.
CREATE UNIQUE INDEX ux_variations_marketplace_id
    ON variations (publication_id, IFNULL(marketplace_variation_id, -1));
CREATE INDEX idx_variations_product ON variations (product_id);

-- Alerts that need the seller's attention. One per (order, type): reprocessing doesn't duplicate it.
CREATE TABLE alerts (
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders (id),
    type        TEXT    NOT NULL CHECK (type IN ('insufficient_stock')),
    info        TEXT    NOT NULL,           -- JSON: [{"sku", "requested", "available"}]
    created_at  TEXT    NOT NULL,
    resolved_at TEXT,                       -- NULL while open
    UNIQUE (order_id, type)
);
CREATE INDEX idx_alerts_listing ON alerts (created_at DESC, id DESC);
