-- ============================================================================
-- Zippto Night Owl | 01_cleaning_and_schema.sql
-- Reproducible SQLite ETL: Raw Orders -> Cleaned & Enriched Analytical Tables
-- ============================================================================
-- Notes:
--   1. Raw source tables loaded into SQLite by src/pipeline.py:
--        raw_orders (340,249 rows), customers (42,000), stores (28),
--        riders (240), experiment_assignment (42,000), cost_rider_by_hour (24).
--   2. Every cleaning rule below fixes a verified data-quality issue:
--        (a) Mixed UTC/IST timestamps: legacy_pos (102,224 raw rows) ends in 'Z'
--            and must be shifted +5 hours 30 minutes to IST.
--        (b) City spelling variants: 9 non-canonical strings (incl. trailing spaces)
--            mapped to {Bengaluru, Mumbai, Gurugram, Hyderabad}.
--        (c) Duplicate order_id rows: 3,702 duplicate rows (1,133 exact raw +
--            2,569 differing in city spelling and/or source_system/UTC timestamp).
--            Keep 1 canonical row per order_id, preferring source_system='app'
--            and canonical city spelling.
--        (d) Test/QA orders: is_test = 1 (917 raw rows; 900 unique order_ids;
--            customer_id='C_TEST_QA', gmv=1.0, incl. 171 rows where discount > gmv).
--        (e) Refunds as separate negative rows: status='REFUNDED' with '-R' suffix
--            on order_id and timestamp shifted +6.0h. Must be linked to parent
--            DELIVERED order_id via REPLACE(order_id, '-R', '').
--        (f) Cancelled orders: excluded from delivered-order KPIs; retained in
--            clean_cancelled_orders for cancellation-rate diagnostics.
-- ============================================================================

-- Step 1: Normalize timestamps (UTC -> IST) and canonical city spellings
DROP VIEW IF EXISTS v_orders_normalized;
CREATE VIEW v_orders_normalized AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
        ELSE NULL
    END AS city,
    source_system,
    created_at AS created_at_raw,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN datetime(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', ''), '+5 hours', '+30 minutes')
        ELSE datetime(REPLACE(created_at, 'T', ' '))
    END AS created_at_ist,
    CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END AS is_utc_raw,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM raw_orders;

-- Step 2: Deduplicate on order_id (prefer 'app' IST & canonical city spelling)
DROP VIEW IF EXISTS v_orders_dedup;
CREATE VIEW v_orders_dedup AS
WITH ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY
                CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                CASE WHEN city_raw = city THEN 0 ELSE 1 END
        ) AS rn
    FROM v_orders_normalized
)
SELECT *
FROM ranked
WHERE rn = 1;

-- Step 3: Filter out test/QA orders
DROP VIEW IF EXISTS v_orders_real;
CREATE VIEW v_orders_real AS
SELECT *
FROM v_orders_dedup
WHERE is_test = 0;

-- Step 4: Link refunds (-R suffix) back to parent delivered order_id
DROP VIEW IF EXISTS v_refunds_by_parent;
CREATE VIEW v_refunds_by_parent AS
SELECT
    REPLACE(order_id, '-R', '') AS parent_order_id,
    ROUND(-SUM(gmv), 2)         AS refund_amount,
    COUNT(*)                    AS refund_count
FROM v_orders_real
WHERE status = 'REFUNDED'
GROUP BY REPLACE(order_id, '-R', '');

-- Step 5: Store-night fixed-cost calendar (all 16 night-enabled stores x 56 nights)
DROP VIEW IF EXISTS v_store_nights_sql;
CREATE VIEW v_store_nights_sql AS
WITH RECURSIVE dates(order_date) AS (
    SELECT DATE('2026-09-28')
    UNION ALL
    SELECT DATE(order_date, '+1 day')
    FROM dates
    WHERE order_date < DATE('2026-11-22')
),
night_stores AS (
    SELECT store_id, city
    FROM stores
    WHERE night_enabled = 1
),
grid AS (
    SELECT d.order_date, ns.store_id, ns.city
    FROM dates d
    CROSS JOIN night_stores ns
),
sn_orders AS (
    SELECT
        DATE(created_at_ist) AS order_date,
        store_id,
        COUNT(*) AS store_night_orders
    FROM v_orders_real
    WHERE status = 'DELIVERED'
      AND created_at_ist >= '2026-09-28 00:00:00'
      AND CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3
    GROUP BY DATE(created_at_ist), store_id
)
SELECT
    g.order_date,
    g.store_id,
    g.city,
    COALESCE(o.store_night_orders, 0) AS store_night_orders,
    2300.0 AS night_store_cost_total
FROM grid g
LEFT JOIN sn_orders o
  ON g.order_date = o.order_date
 AND g.store_id   = o.store_id;
