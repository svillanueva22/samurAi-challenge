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
    logistic_type TEXT                  -- NULL if the order has no shipment
);
CREATE INDEX idx_orders_listing       ON orders (date_created DESC, id DESC);
CREATE INDEX idx_orders_status        ON orders (status);
CREATE INDEX idx_orders_logistic_type ON orders (logistic_type);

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
