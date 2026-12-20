-- Esquema completo de la base. Se ejecuta en cada arranque sobre una base vacía
-- (ver reset_database), así que no hay migraciones: cada etapa agrega sus tablas acá.
--
-- Convenciones:
--   - Fechas: TEXT en UTC con formato fijo (%Y-%m-%dT%H:%M:%S.%fZ), comparables como texto.
--   - Montos: TEXT con el Decimal exacto.

-- Órdenes del vendedor, tal como las devolvió el marketplace la última vez.
CREATE TABLE orders (
    id            INTEGER PRIMARY KEY,  -- id de la orden en el marketplace
    status        TEXT    NOT NULL,
    date_created  TEXT    NOT NULL,
    date_closed   TEXT,                 -- fecha de pago; NULL si no está paga
    last_updated  TEXT    NOT NULL,     -- versión de la orden: un upsert solo pisa si es posterior
    total_amount  TEXT    NOT NULL,
    currency_id   TEXT    NOT NULL,
    shipping_id   INTEGER,
    logistic_type TEXT                  -- NULL si la orden no tiene envío
);
CREATE INDEX idx_orders_listing       ON orders (date_created DESC, id DESC);
CREATE INDEX idx_orders_status        ON orders (status);
CREATE INDEX idx_orders_logistic_type ON orders (logistic_type);

-- Líneas de cada orden. Se reemplazan enteras en cada upsert.
CREATE TABLE order_items (
    order_id     INTEGER NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    position     INTEGER NOT NULL,      -- orden dentro de la orden; no se asume item_id único
    item_id      TEXT    NOT NULL,
    variation_id INTEGER,
    sku          TEXT,
    title        TEXT    NOT NULL,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   TEXT    NOT NULL,
    PRIMARY KEY (order_id, position)
);

-- Cola de notificaciones del marketplace. El webhook encola y un worker procesa.
CREATE TABLE notifications (
    id                   TEXT    PRIMARY KEY,  -- _id de la notificación; deduplica reintentos
    topic                TEXT    NOT NULL,
    resource             TEXT    NOT NULL,
    user_id              INTEGER NOT NULL,
    application_id       INTEGER NOT NULL,
    marketplace_attempts INTEGER NOT NULL,     -- intentos de entrega del marketplace
    sent                 TEXT    NOT NULL,
    received             TEXT    NOT NULL,
    status               TEXT    NOT NULL
        CHECK (status IN ('pending', 'processing', 'done', 'discarded', 'failed')),
    attempts             INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),  -- nuestros intentos
    next_attempt_at      TEXT    NOT NULL,
    locked_until         TEXT,                 -- lease mientras está en processing
    last_error           TEXT,
    enqueued_at          TEXT    NOT NULL,
    processed_at         TEXT                  -- cuándo llegó a un estado terminal
);
CREATE INDEX idx_notifications_ready ON notifications (status, next_attempt_at);
