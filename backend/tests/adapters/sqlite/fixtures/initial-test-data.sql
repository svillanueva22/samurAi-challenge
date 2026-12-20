-- Fixed dataset for the SQLite adapter tests.
-- Loaded after schema.sql into a fresh database for each test.
-- Tests don't insert data in Arrange: if a scenario needs a row, add it here.

-- ---------------------------------------------------------------------------
-- orders + order_items
--
-- By date_created DESC: 113, 112, 111, 110, 109, 108, 107, 106, 105, 104, 103, 102, 101.
--   status = paid                                  -> 113, 112, 111, 110, 109, 108, 107, 106, 104, 102, 101
--   logistic_type = self_service                   -> 112, 109, 107, 104, 103, 101
--   status = paid AND logistic_type = self_service -> 112, 109, 107, 104, 101
--   status = pending_cancel                        -> none
--
-- stock_status (ours; the other tables below don't have to be consistent with it):
--   101 deducted: base for "an upsert of an existing order keeps its stock_status".
--   102 insufficient: base for set_sync_effects (no date yet: it receives one).
--   103 returned, 104 untracked, 106 fulfillment: so the listing returns different values.
--   105, 107, 108 keep the default (none).
--   109-113 deducted.
--
-- Dispatch queue (ours; dates are arbitrary: they don't have to match the dispatch rule).
-- Queue = status 'paid' AND required_dispatch_date IS NOT NULL AND dispatched_at IS NULL
-- AND dispatch_removed_at IS NULL. Expected order of the queue, first to last:
--   110  2026-10-21, closed 20:01 \ same date and same date_closed: the id breaks the tie
--   111  2026-10-21, closed 20:01 /  (111 is inserted before 110: insertion order is irrelevant).
--   109  2026-10-21, closed 21:30: same date as 110 but paid later. It has a lower id, so it
--        would be first if the queue skipped date_closed ("a igual fecha, la de pago más antigua").
--   101  2026-10-22, closed 10:05 \ a later date, although both were paid before 110:
--   104  2026-10-22, closed 13:01 /  the date comes before date_closed.
-- Not in the queue (each of them would be first if the condition let it in: date 2026-10-19 or NULL):
--   112  paid, dispatched (dispatched_at set), date 2026-10-19.
--   113  paid, removed by the seller (dispatch_removed_at set), date 2026-10-19.
--   103  cancelled with a date 2026-10-19: left through the marketplace.
--   102  paid without a date (insufficient: it never entered).
--   105, 106, 107, 108: no date.
-- 109 (in the queue, not first) is also the order for mark_dispatched / remove_from_dispatch
-- (no other test touches it in the same database: each test gets a fresh one).
-- ---------------------------------------------------------------------------
INSERT INTO orders (id, status, date_created, date_closed, last_updated, total_amount, currency_id, shipping_id, logistic_type, stock_status, required_dispatch_date, dispatched_at, dispatch_removed_at) VALUES
    (101, 'paid',      '2026-10-20T10:00:00.000000Z', '2026-10-20T10:05:00.000000Z', '2026-10-20T10:05:00.000000Z', '37000',    'ARS', 5001, 'self_service', 'deducted', '2026-10-22', NULL, NULL),
    (102, 'paid',      '2026-10-20T11:00:00.000000Z', '2026-10-20T11:02:00.000000Z', '2026-10-20T11:02:00.000000Z', '40400',    'ARS', 5002, 'cross_docking', 'insufficient', NULL, NULL, NULL),
    -- 103: paid and later cancelled; last_updated after payment (base for the older / equal upsert tests).
    -- It keeps the date it had when it was in the queue.
    (103, 'cancelled', '2026-10-20T12:00:00.000000Z', '2026-10-20T12:01:00.000000Z', '2026-10-20T12:40:00.000000Z', '19600',    'ARS', 5003, 'self_service', 'returned', '2026-10-19', NULL, NULL),
    (104, 'paid',      '2026-10-20T13:00:00.000000Z', '2026-10-20T13:01:00.000000Z', '2026-10-20T13:01:00.000000Z', '3000',     'ARS', 5004, 'self_service', 'untracked', '2026-10-22', NULL, NULL),
    -- 105: pending payment (no date_closed); base for the newer upsert test.
    (105, 'confirmed', '2026-10-20T14:00:00.000000Z', NULL,                          '2026-10-20T14:00:00.000000Z', '29400',    'ARS', 5005, 'drop_off', 'none', NULL, NULL, NULL),
    (106, 'paid',      '2026-10-20T15:00:00.000000Z', '2026-10-20T15:01:00.000000Z', '2026-10-20T15:01:00.000000Z', '129800',   'ARS', 5006, 'fulfillment', 'fulfillment', NULL, NULL, NULL),
    -- 107: amounts with cents, to check the Decimal comes back exact.
    (107, 'paid',      '2026-10-20T16:00:00.000000Z', '2026-10-20T16:01:00.000000Z', '2026-10-20T16:01:00.000000Z', '18500.50', 'ARS', 5007, 'self_service', 'none', NULL, NULL, NULL),
    -- 108: no shipment (shipping_id and logistic_type NULL).
    (108, 'paid',      '2026-10-20T17:00:00.000000Z', '2026-10-20T17:01:00.000000Z', '2026-10-20T17:01:00.000000Z', '9800',     'ARS', NULL, NULL, 'none', NULL, NULL, NULL),
    -- 109-113: the dispatch queue scenarios (see above).
    (109, 'paid',      '2026-10-20T18:00:00.000000Z', '2026-10-20T21:30:00.000000Z', '2026-10-20T21:30:00.000000Z', '9800',     'ARS', 5009, 'self_service', 'deducted', '2026-10-21', NULL, NULL),
    -- 111 before 110 on purpose.
    (111, 'paid',      '2026-10-20T20:00:00.000000Z', '2026-10-20T20:01:00.000000Z', '2026-10-20T20:01:00.000000Z', '9800',     'ARS', 5011, 'drop_off', 'deducted', '2026-10-21', NULL, NULL),
    (110, 'paid',      '2026-10-20T19:00:00.000000Z', '2026-10-20T20:01:00.000000Z', '2026-10-20T20:01:00.000000Z', '9800',     'ARS', 5010, 'cross_docking', 'deducted', '2026-10-21', NULL, NULL),
    (112, 'paid',      '2026-10-20T21:00:00.000000Z', '2026-10-20T21:01:00.000000Z', '2026-10-20T21:01:00.000000Z', '9800',     'ARS', 5012, 'self_service', 'deducted', '2026-10-19', '2026-10-21T09:00:00.000000Z', NULL),
    (113, 'paid',      '2026-10-20T22:00:00.000000Z', '2026-10-20T22:01:00.000000Z', '2026-10-20T22:01:00.000000Z', '9800',     'ARS', 5013, 'cross_docking', 'deducted', '2026-10-19', NULL, '2026-10-21T09:30:00.000000Z');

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
    (108, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800'),
    (109, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800'),
    (110, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800'),
    (111, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800'),
    (112, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800'),
    (113, 0, 'MLA1100000004', NULL,   'GOR-001',   '[GORRA]',               1, '9800');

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
-- REM-NEG-M 5, REM-NEG-L 4, GOR-001 24, ZAP-42 0 (out of stock), ZAP-43 2, BOT-500 3,
-- ACC-001 0 (no publications; it ties with ZAP-42 and goes first by SKU despite its higher id).
-- list_products (stock, then SKU): ACC-001, ZAP-42, ZAP-43, BOT-500, REM-NEG-L, REM-NEG-M, GOR-001.
-- counted_at differs between products so a wrong mapping shows up.
-- Every product used by variations and stock_movements exists here (foreign keys are ON).
--
-- product id -> SKU (stock_movements and variations reference products by id):
--   1 BOT-500 | 2 GOR-001 | 3 REM-NEG-L | 4 REM-NEG-M | 5 ZAP-42 | 6 ZAP-43 | 7 ACC-001
-- ---------------------------------------------------------------------------
INSERT INTO products (id, sku, stock, counted_at) VALUES
    (1, 'BOT-500',   3,  '2026-10-20T09:00:00.000000Z'),
    (2, 'GOR-001',   24, '2026-10-20T09:00:00.000000Z'),
    (3, 'REM-NEG-L', 4,  '2026-10-20T09:00:00.000000Z'),
    (4, 'REM-NEG-M', 5,  '2026-10-20T09:00:00.000000Z'),
    (5, 'ZAP-42',    0,  '2026-10-20T09:00:00.000000Z'),
    (6, 'ZAP-43',    2,  '2026-10-20T09:30:00.000000Z'),
    (7, 'ACC-001',   0,  '2026-10-20T09:00:00.000000Z');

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

-- Real variations (01 and 05) carry a label; synthetic ones don't.
INSERT INTO variations (publication_id, marketplace_variation_id, product_id, label, status, paused_reason) VALUES
    ('MLA1100000001', 111001, 4,    '[NEGRO / M]',   'active', NULL),
    ('MLA1100000001', 111002, 3,    '[NEGRO / L]',   'active', NULL),
    ('MLA1100000002', NULL,   4,    NULL,            'active', NULL),
    ('MLA1100000004', NULL,   2,    NULL,            'active', NULL),
    ('MLA1100000005', 555001, 5,    '[BLANCO / 42]', 'paused', 'out_of_stock'),
    ('MLA1100000005', 555002, 6,    '[BLANCO / 43]', 'active', NULL),
    ('MLA1100000006', NULL,   5,    NULL,            'paused', 'out_of_stock'),
    ('MLA1100000007', NULL,   1,    NULL,            'active', NULL),
    ('MLA1100000008', NULL,   NULL, NULL,            'active', NULL);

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
