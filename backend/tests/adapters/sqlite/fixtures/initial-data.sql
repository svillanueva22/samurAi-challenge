-- Dataset fijo para los tests de adapters de SQLite.
-- Se carga después de schema.sql en una base nueva para cada test.
-- Los tests no insertan datos en Arrange: si un escenario necesita una fila, se agrega acá.

-- ---------------------------------------------------------------------------
-- orders + order_items
--
-- Por date_created DESC: 108, 107, 106, 105, 104, 103, 102, 101.
--   status = paid                                  -> 108, 107, 106, 104, 102, 101
--   logistic_type = self_service                   -> 107, 104, 103, 101
--   status = paid AND logistic_type = self_service -> 107, 104, 101
--   status = pending_cancel                        -> ninguna
-- ---------------------------------------------------------------------------
INSERT INTO orders (id, status, date_created, date_closed, last_updated, total_amount, currency_id, shipping_id, logistic_type) VALUES
    (101, 'paid',      '2026-10-20T10:00:00.000000Z', '2026-10-20T10:05:00.000000Z', '2026-10-20T10:05:00.000000Z', '37000',    'ARS', 5001, 'self_service'),
    (102, 'paid',      '2026-10-20T11:00:00.000000Z', '2026-10-20T11:02:00.000000Z', '2026-10-20T11:02:00.000000Z', '40400',    'ARS', 5002, 'cross_docking'),
    -- 103: paga y después cancelada; last_updated posterior al pago (base de los tests de upsert viejo / igual).
    (103, 'cancelled', '2026-10-20T12:00:00.000000Z', '2026-10-20T12:01:00.000000Z', '2026-10-20T12:40:00.000000Z', '19600',    'ARS', 5003, 'self_service'),
    (104, 'paid',      '2026-10-20T13:00:00.000000Z', '2026-10-20T13:01:00.000000Z', '2026-10-20T13:01:00.000000Z', '3000',     'ARS', 5004, 'self_service'),
    -- 105: pendiente de pago (sin date_closed); base del test de upsert más nuevo.
    (105, 'confirmed', '2026-10-20T14:00:00.000000Z', NULL,                          '2026-10-20T14:00:00.000000Z', '29400',    'ARS', 5005, 'drop_off'),
    (106, 'paid',      '2026-10-20T15:00:00.000000Z', '2026-10-20T15:01:00.000000Z', '2026-10-20T15:01:00.000000Z', '129800',   'ARS', 5006, 'fulfillment'),
    -- 107: montos con centavos, para verificar que el Decimal vuelve exacto.
    (107, 'paid',      '2026-10-20T16:00:00.000000Z', '2026-10-20T16:01:00.000000Z', '2026-10-20T16:01:00.000000Z', '18500.50', 'ARS', 5007, 'self_service'),
    -- 108: sin envío (shipping_id y logistic_type NULL).
    (108, 'paid',      '2026-10-20T17:00:00.000000Z', '2026-10-20T17:01:00.000000Z', '2026-10-20T17:01:00.000000Z', '9800',     'ARS', NULL, NULL);

INSERT INTO order_items (order_id, position, item_id, variation_id, sku, title, quantity, unit_price) VALUES
    (101, 0, 'MLA1100000001', 111001, 'REM-NEG-M', '[REMERA]',              2, '18500'),
    -- 102: dos publicaciones distintas con el mismo SKU.
    (102, 0, 'MLA1100000002', NULL,   'REM-NEG-M', '[REMERA_ENVIO_GRATIS]', 1, '21900'),
    (102, 1, 'MLA1100000001', 111001, 'REM-NEG-M', '[REMERA]',              1, '18500'),
    (103, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               2, '9800'),
    -- 104: ítem sin SKU.
    (104, 0, 'MLA1100000008', NULL,   NULL,        '[LLAVERO]',             2, '1500'),
    (105, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               3, '9800'),
    (106, 0, 'MLA1100000005', 555001, 'ZAP-42',    '[ZAPATILLA]',           2, '64900'),
    (107, 0, 'MLA1100000001', 111002, 'REM-NEG-L', '[REMERA]',              1, '18500.50'),
    (108, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800');

-- ---------------------------------------------------------------------------
-- notifications (cola)
--
-- Candidatas a claim_next según el momento:
--   a las 12:02 -> pending-ready (11:00) y pending-ready-newer (11:05); gana la más vieja.
--                  pending-retry-later se encoló antes (10:00), pero su reintento es a las 13:00.
--   a las 12:20 -> además processing-expired (lease vencido a las 12:10, encolada 10:30); gana ella.
--   a las 09:00 -> ninguna.
-- processing-locked tiene el lease vigente hasta las 13:00: nunca es candidata en estos horarios.
-- ---------------------------------------------------------------------------
INSERT INTO notifications (id, topic, resource, user_id, application_id, marketplace_attempts, sent, received, status, attempts, next_attempt_at, locked_until, last_error, enqueued_at, processed_at) VALUES
    ('pending-ready',       'orders_v2', '/orders/101', 468424240, 5503910054141466, 1, '2026-10-20T11:00:00.000000Z', '2026-10-20T10:59:59.000000Z', 'pending',    0, '2026-10-20T11:00:00.000000Z', NULL,                          NULL,             '2026-10-20T11:00:00.000000Z', NULL),
    ('pending-ready-newer', 'orders_v2', '/orders/102', 468424240, 5503910054141466, 1, '2026-10-20T11:05:00.000000Z', '2026-10-20T11:04:59.000000Z', 'pending',    0, '2026-10-20T11:05:00.000000Z', NULL,                          NULL,             '2026-10-20T11:05:00.000000Z', NULL),
    ('pending-retry-later', 'orders_v2', '/orders/103', 468424240, 5503910054141466, 1, '2026-10-20T10:00:00.000000Z', '2026-10-20T09:59:59.000000Z', 'pending',    2, '2026-10-20T13:00:00.000000Z', NULL,                          '[ERROR]',        '2026-10-20T10:00:00.000000Z', NULL),
    ('processing-expired',  'orders_v2', '/orders/104', 468424240, 5503910054141466, 2, '2026-10-20T10:30:00.000000Z', '2026-10-20T10:29:59.000000Z', 'processing', 1, '2026-10-20T10:30:00.000000Z', '2026-10-20T12:10:00.000000Z', NULL,             '2026-10-20T10:30:00.000000Z', NULL),
    ('processing-locked',   'orders_v2', '/orders/105', 468424240, 5503910054141466, 1, '2026-10-20T10:15:00.000000Z', '2026-10-20T10:14:59.000000Z', 'processing', 1, '2026-10-20T10:15:00.000000Z', '2026-10-20T13:00:00.000000Z', NULL,             '2026-10-20T10:15:00.000000Z', NULL),
    ('done',                'orders_v2', '/orders/106', 468424240, 5503910054141466, 1, '2026-10-20T09:00:00.000000Z', '2026-10-20T08:59:59.000000Z', 'done',       1, '2026-10-20T09:00:00.000000Z', NULL,                          NULL,             '2026-10-20T09:00:00.000000Z', '2026-10-20T09:00:01.000000Z');
