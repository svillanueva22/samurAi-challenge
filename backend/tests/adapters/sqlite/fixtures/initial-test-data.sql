-- Fixed dataset for the SQLite adapter tests.
-- Loaded after schema.sql into a fresh database for each test.
-- Tests don't insert data in Arrange: if a scenario needs a row, add it here.

-- ---------------------------------------------------------------------------
-- orders + order_items
--
-- By date_created DESC: 108, 107, 106, 105, 104, 103, 102, 101.
--   status = paid                                  -> 108, 107, 106, 104, 102, 101
--   logistic_type = self_service                   -> 107, 104, 103, 101
--   status = paid AND logistic_type = self_service -> 107, 104, 101
--   status = pending_cancel                        -> none
--
-- stock_status (ours; the other tables below don't have to be consistent with it):
--   101 deducted: base for "an upsert of an existing order keeps its stock_status".
--   102 insufficient: base for set_stock_status.
--   103 returned, 104 untracked, 106 fulfillment: so the listing returns different values.
--   105, 107, 108 keep the default (none).
-- ---------------------------------------------------------------------------
INSERT INTO orders (id, status, date_created, date_closed, last_updated, total_amount, currency_id, shipping_id, logistic_type, stock_status) VALUES
    (101, 'paid',      '2026-10-20T10:00:00.000000Z', '2026-10-20T10:05:00.000000Z', '2026-10-20T10:05:00.000000Z', '37000',    'ARS', 5001, 'self_service', 'deducted'),
    (102, 'paid',      '2026-10-20T11:00:00.000000Z', '2026-10-20T11:02:00.000000Z', '2026-10-20T11:02:00.000000Z', '40400',    'ARS', 5002, 'cross_docking', 'insufficient'),
    -- 103: paid and later cancelled; last_updated after payment (base for the older / equal upsert tests).
    (103, 'cancelled', '2026-10-20T12:00:00.000000Z', '2026-10-20T12:01:00.000000Z', '2026-10-20T12:40:00.000000Z', '19600',    'ARS', 5003, 'self_service', 'returned'),
    (104, 'paid',      '2026-10-20T13:00:00.000000Z', '2026-10-20T13:01:00.000000Z', '2026-10-20T13:01:00.000000Z', '3000',     'ARS', 5004, 'self_service', 'untracked'),
    -- 105: pending payment (no date_closed); base for the newer upsert test.
    (105, 'confirmed', '2026-10-20T14:00:00.000000Z', NULL,                          '2026-10-20T14:00:00.000000Z', '29400',    'ARS', 5005, 'drop_off', 'none'),
    (106, 'paid',      '2026-10-20T15:00:00.000000Z', '2026-10-20T15:01:00.000000Z', '2026-10-20T15:01:00.000000Z', '129800',   'ARS', 5006, 'fulfillment', 'fulfillment'),
    -- 107: amounts with cents, to check the Decimal comes back exact.
    (107, 'paid',      '2026-10-20T16:00:00.000000Z', '2026-10-20T16:01:00.000000Z', '2026-10-20T16:01:00.000000Z', '18500.50', 'ARS', 5007, 'self_service', 'none'),
    -- 108: no shipment (shipping_id and logistic_type NULL).
    (108, 'paid',      '2026-10-20T17:00:00.000000Z', '2026-10-20T17:01:00.000000Z', '2026-10-20T17:01:00.000000Z', '9800',     'ARS', NULL, NULL, 'none');

INSERT INTO order_items (order_id, position, item_id, variation_id, sku, title, quantity, unit_price) VALUES
    (101, 0, 'MLA1100000001', 111001, 'REM-NEG-M', '[REMERA]',              2, '18500'),
    -- 102: two different listings with the same SKU.
    (102, 0, 'MLA1100000002', NULL,   'REM-NEG-M', '[REMERA_ENVIO_GRATIS]', 1, '21900'),
    (102, 1, 'MLA1100000001', 111001, 'REM-NEG-M', '[REMERA]',              1, '18500'),
    (103, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               2, '9800'),
    -- 104: item without SKU.
    (104, 0, 'MLA1100000008', NULL,   NULL,        '[LLAVERO]',             2, '1500'),
    (105, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               3, '9800'),
    (106, 0, 'MLA1100000005', 555001, 'ZAP-42',    '[ZAPATILLA]',           2, '64900'),
    (107, 0, 'MLA1100000001', 111002, 'REM-NEG-L', '[REMERA]',              1, '18500.50'),
    (108, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800');

-- ---------------------------------------------------------------------------
-- notifications (queue)
--
-- claim_next candidates by time:
--   at 12:02 -> pending-ready (11:00) and pending-ready-newer (11:05); the oldest wins.
--               pending-retry-later was enqueued earlier (10:00), but its retry is at 13:00.
--   at 12:20 -> also processing-expired (lease expired at 12:10, enqueued at 10:30); it wins.
--   at 09:00 -> none.
-- processing-locked holds its lease until 13:00: it's never a candidate at these times.
-- ---------------------------------------------------------------------------
INSERT INTO notifications (id, topic, resource, user_id, application_id, marketplace_attempts, sent, received, status, attempts, next_attempt_at, locked_until, last_error, enqueued_at, processed_at) VALUES
    ('pending-ready',       'orders_v2', '/orders/101', 468424240, 5503910054141466, 1, '2026-10-20T11:00:00.000000Z', '2026-10-20T10:59:59.000000Z', 'pending',    0, '2026-10-20T11:00:00.000000Z', NULL,                          NULL,             '2026-10-20T11:00:00.000000Z', NULL),
    ('pending-ready-newer', 'orders_v2', '/orders/102', 468424240, 5503910054141466, 1, '2026-10-20T11:05:00.000000Z', '2026-10-20T11:04:59.000000Z', 'pending',    0, '2026-10-20T11:05:00.000000Z', NULL,                          NULL,             '2026-10-20T11:05:00.000000Z', NULL),
    ('pending-retry-later', 'orders_v2', '/orders/103', 468424240, 5503910054141466, 1, '2026-10-20T10:00:00.000000Z', '2026-10-20T09:59:59.000000Z', 'pending',    2, '2026-10-20T13:00:00.000000Z', NULL,                          '[ERROR]',        '2026-10-20T10:00:00.000000Z', NULL),
    ('processing-expired',  'orders_v2', '/orders/104', 468424240, 5503910054141466, 2, '2026-10-20T10:30:00.000000Z', '2026-10-20T10:29:59.000000Z', 'processing', 1, '2026-10-20T10:30:00.000000Z', '2026-10-20T12:10:00.000000Z', NULL,             '2026-10-20T10:30:00.000000Z', NULL),
    ('processing-locked',   'orders_v2', '/orders/105', 468424240, 5503910054141466, 1, '2026-10-20T10:15:00.000000Z', '2026-10-20T10:14:59.000000Z', 'processing', 1, '2026-10-20T10:15:00.000000Z', '2026-10-20T13:00:00.000000Z', NULL,             '2026-10-20T10:15:00.000000Z', NULL),
    ('done',                'orders_v2', '/orders/106', 468424240, 5503910054141466, 1, '2026-10-20T09:00:00.000000Z', '2026-10-20T08:59:59.000000Z', 'done',       1, '2026-10-20T09:00:00.000000Z', NULL,                          NULL,             '2026-10-20T09:00:00.000000Z', '2026-10-20T09:00:01.000000Z');

-- ---------------------------------------------------------------------------
-- products
--
-- REM-NEG-M 5, REM-NEG-L 4, GOR-001 24, ZAP-42 0 (out of stock), ZAP-43 2, BOT-500 3.
-- counted_at differs between products so a wrong mapping shows up.
-- Every product used by variations and stock_movements exists here (foreign keys are ON).
--
-- product id -> SKU (stock_movements and variations reference products by id):
--   1 BOT-500 | 2 GOR-001 | 3 REM-NEG-L | 4 REM-NEG-M | 5 ZAP-42 | 6 ZAP-43
-- ---------------------------------------------------------------------------
INSERT INTO products (id, sku, stock, counted_at) VALUES
    (1, 'BOT-500',   3,  '2026-10-20T09:00:00.000000Z'),
    (2, 'GOR-001',   24, '2026-10-20T09:00:00.000000Z'),
    (3, 'REM-NEG-L', 4,  '2026-10-20T09:00:00.000000Z'),
    (4, 'REM-NEG-M', 5,  '2026-10-20T09:00:00.000000Z'),
    (5, 'ZAP-42',    0,  '2026-10-20T09:00:00.000000Z'),
    (6, 'ZAP-43',    2,  '2026-10-20T09:30:00.000000Z');

-- ---------------------------------------------------------------------------
-- stock_movements (ledger)
--
--   order 101: one sale, no return           (REM-NEG-M x2)
--   order 103: a sale and its return         (GOR-001 x2), inserted in that order
--   orders 102, 104-108: no movements; they are the targets of the record_movements tests
--     (107 and 108 are written by the happy path and net delta tests; 101 is the duplicate).
-- ---------------------------------------------------------------------------
INSERT INTO stock_movements (order_id, product_id, kind, quantity, created_at) VALUES
    (101, 4, 'sale',   2, '2026-10-20T10:05:00.000000Z'),
    (103, 2, 'sale',   2, '2026-10-20T12:01:00.000000Z'),
    (103, 2, 'return', 2, '2026-10-20T12:40:00.000000Z');

-- ---------------------------------------------------------------------------
-- publications + variations
--
-- By id: MLA1100000001, 02, 04, 05, 06, 07, 08 (7 publications).
--   01: several variations of different SKUs (REM-NEG-M, REM-NEG-L), both active.
--   02: no variations (synthetic one, marketplace_variation_id NULL), SKU REM-NEG-M:
--       shares the SKU with 01.
--   04: synthetic variation, SKU GOR-001.
--   05: active, with a variation paused by out_of_stock (ZAP-42) and one active (ZAP-43).
--   06: paused by out_of_stock, synthetic variation ZAP-42 also paused by out_of_stock:
--       shares ZAP-42 with 05.
--   07: paused with NULL reason (not ours), its synthetic variation BOT-500 is active.
--   08: its only variation has a NULL sku (not tracked in stock).
--
-- find_by_sku: REM-NEG-M -> 01, 02 | ZAP-42 -> 05, 06 | GOR-001 -> 04 | REM-NEG-L -> 01.
-- Variations are inserted in the order listed: that's the order find_by_sku returns them.
-- ---------------------------------------------------------------------------
INSERT INTO publications (id, title, status, paused_reason) VALUES
    ('MLA1100000001', '[REMERA]',              'active', NULL),
    ('MLA1100000002', '[REMERA_ENVIO_GRATIS]', 'active', NULL),
    ('MLA1100000004', '[GORRA]',               'active', NULL),
    ('MLA1100000005', '[ZAPATILLA]',           'active', NULL),
    ('MLA1100000006', '[ZAPATILLA_TIPO_B]',    'paused', 'out_of_stock'),
    ('MLA1100000007', '[BOTIN]',               'paused', NULL),
    ('MLA1100000008', '[LLAVERO]',             'active', NULL);

INSERT INTO variations (publication_id, marketplace_variation_id, product_id, status, paused_reason) VALUES
    ('MLA1100000001', 111001, 4,    'active', NULL),
    ('MLA1100000001', 111002, 3,    'active', NULL),
    ('MLA1100000002', NULL,   4,    'active', NULL),
    ('MLA1100000004', NULL,   2,    'active', NULL),
    ('MLA1100000005', 555001, 5,    'paused', 'out_of_stock'),
    ('MLA1100000005', 555002, 6,    'active', NULL),
    ('MLA1100000006', NULL,   5,    'paused', 'out_of_stock'),
    ('MLA1100000007', NULL,   1,    'active', NULL),
    ('MLA1100000008', NULL,   NULL, 'active', NULL);

-- ---------------------------------------------------------------------------
-- alerts
--
-- By created_at DESC, id DESC: 7, 6, 5, 4, 3, 2, 1 (5 and 6 share created_at: the id breaks the tie).
--   open (resolved_at NULL):        7, 5, 4, 2
--   resolved (resolved_at not NULL): 6, 3, 1
-- Order 108 has no alert: it's where `create` inserts a new one. Order 102 has an
-- open one: `create` returns it untouched and `resolve` closes it. Alert 1 is resolved:
-- `resolve` finds no open alert.
-- ---------------------------------------------------------------------------
INSERT INTO alerts (id, order_id, type, info, created_at, resolved_at) VALUES
    (1, 101, 'insufficient_stock', '[{"sku": "REM-NEG-M", "requested": 2, "available": 1}]',                                          '2026-10-20T10:00:00.000000Z', '2026-10-20T10:30:00.000000Z'),
    (2, 102, 'insufficient_stock', '[{"sku": "REM-NEG-M", "requested": 2, "available": 1}, {"sku": "BOT-500", "requested": 1, "available": 0}]', '2026-10-20T11:00:00.000000Z', NULL),
    (3, 103, 'insufficient_stock', '[{"sku": "GOR-001", "requested": 2, "available": 0}]',                                            '2026-10-20T12:00:00.000000Z', '2026-10-20T12:40:00.000000Z'),
    (4, 104, 'insufficient_stock', '[{"sku": "ZAP-42", "requested": 1, "available": 0}]',                                             '2026-10-20T13:00:00.000000Z', NULL),
    (5, 105, 'insufficient_stock', '[{"sku": "GOR-001", "requested": 30, "available": 24}]',                                          '2026-10-20T14:00:00.000000Z', NULL),
    (6, 106, 'insufficient_stock', '[{"sku": "ZAP-42", "requested": 2, "available": 0}]',                                             '2026-10-20T14:00:00.000000Z', '2026-10-20T15:00:00.000000Z'),
    (7, 107, 'insufficient_stock', '[{"sku": "REM-NEG-L", "requested": 5, "available": 4}]',                                          '2026-10-20T15:00:00.000000Z', NULL);
