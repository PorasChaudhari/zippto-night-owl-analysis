-- ============================================================================
-- Zippto Night Owl | 02_twelve_questions.sql
-- Exact SQLite queries for all 12 mandatory business questions (M3)
-- Every query runs directly against zippto_night_owl.db (raw_orders + cleaned).
-- Definitions:
--   Night        = 00:00 to 03:59:59 IST (hour_ist IN 0,1,2,3)
--   Since launch = created_at_ist >= '2026-09-28 00:00:00'
--   Costs        = gross_margin 22%, packaging Rs 7, night store Rs 2,300/store-night
-- ============================================================================

-- @Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders_all_16w
FROM clean_delivered_orders;

-- @Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv - refund_amount), 2) AS net_gmv_inr
FROM clean_delivered_orders
WHERE since_launch = 1
GROUP BY city
ORDER BY net_gmv_inr DESC;

-- @Q3: Share of orders since launch that are night orders (%).
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_post_launch_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM clean_delivered_orders
WHERE since_launch = 1;

-- @Q4: Average order value (GMV) of night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr
FROM clean_delivered_orders
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- @Q5: On-time % (delivered_minutes <= promised_minutes) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS day_part,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 1) AS avg_promised_min
FROM clean_delivered_orders
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- @Q6: Contribution margin per order for night and day orders since launch
-- (net revenue after discounts, minus rider, packaging & night store cost incl. 0-order store-nights).
WITH night_store_total AS (
    SELECT SUM(night_store_cost_total) AS total_store_cost_inr,
           COUNT(*) AS total_store_nights,
           SUM(CASE WHEN store_night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_nights
)
SELECT
    CASE WHEN o.is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS day_part,
    COUNT(*) AS orders,
    ROUND(AVG(o.gmv), 2) AS avg_gmv,
    ROUND(AVG(o.discount), 2) AS avg_discount,
    ROUND(AVG(0.22 * (o.gmv - o.discount) + o.delivery_fee), 2) AS avg_net_revenue,
    ROUND(AVG(r.rider_cost_per_order), 2) AS avg_rider_cost,
    7.00 AS packaging_cost,
    ROUND(CASE WHEN o.is_night = 1 THEN nst.total_store_cost_inr / COUNT(*) ELSE 0.0 END, 2) AS avg_night_store_cost,
    ROUND(
        AVG(0.22 * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - 7.0)
        - CASE WHEN o.is_night = 1 THEN nst.total_store_cost_inr / COUNT(*) ELSE 0.0 END,
        2
    ) AS cm_per_order_inr,
    ROUND(
        SUM(0.22 * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - 7.0)
        - CASE WHEN o.is_night = 1 THEN nst.total_store_cost_inr ELSE 0.0 END,
        2
    ) AS total_cm_inr
FROM clean_delivered_orders o
JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
CROSS JOIN night_store_total nst
WHERE o.since_launch = 1
GROUP BY o.is_night
ORDER BY o.is_night DESC;

-- @Q7: Which city has the most negative contribution margin per night order?
WITH city_store_costs AS (
    SELECT city, SUM(night_store_cost_total) AS city_store_cost_inr
    FROM store_nights
    GROUP BY city
)
SELECT
    o.city,
    COUNT(*) AS night_orders,
    ROUND(AVG(0.22 * (o.gmv - o.discount) + o.delivery_fee), 2) AS avg_net_revenue,
    ROUND(AVG(r.rider_cost_per_order), 2) AS avg_rider_cost,
    7.00 AS packaging_cost,
    ROUND(csc.city_store_cost_inr / COUNT(*), 2) AS avg_night_store_cost,
    ROUND(AVG(0.22 * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - 7.0) - csc.city_store_cost_inr / COUNT(*), 2) AS cm_per_night_order_inr,
    ROUND(SUM(0.22 * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - 7.0) - csc.city_store_cost_inr, 2) AS total_night_cm_inr
FROM clean_delivered_orders o
JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
JOIN city_store_costs csc ON o.city = csc.city
WHERE o.since_launch = 1 AND o.is_night = 1
GROUP BY o.city
ORDER BY cm_per_night_order_inr ASC;

-- @Q8: Night repeat rate: of customers with >=1 night order since launch, what % placed 2+?
WITH customer_night_orders AS (
    SELECT customer_id, COUNT(*) AS n_night_orders
    FROM clean_delivered_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN n_night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers_2plus,
    ROUND(100.0 * SUM(CASE WHEN n_night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM customer_night_orders;

-- @Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS day_part,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_gmv_pct,
    ROUND(100.0 * AVG(has_refund), 2) AS refund_order_incidence_pct
FROM clean_delivered_orders
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- @Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- @Q11: How many raw rows have timestamps in UTC?
SELECT
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS raw_utc_rows,
    COUNT(*) AS total_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) / COUNT(*), 2) AS raw_utc_pct
FROM raw_orders;

-- @Q12: Experiment: night orders per assigned user in free_delivery vs control since launch, and % lift.
WITH group_users AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
group_orders AS (
    SELECT experiment_group, COUNT(*) AS night_orders
    FROM clean_delivered_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY experiment_group
),
rates AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        o.night_orders,
        1.0 * o.night_orders / u.assigned_users AS orders_per_user
    FROM group_users u
    JOIN group_orders o ON u.experiment_group = o.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(orders_per_user, 4) AS night_orders_per_assigned_user,
    ROUND(
        100.0 * (
            (SELECT orders_per_user FROM rates WHERE experiment_group = 'free_delivery')
            - (SELECT orders_per_user FROM rates WHERE experiment_group = 'control')
        ) / (SELECT orders_per_user FROM rates WHERE experiment_group = 'control'),
        2
    ) AS pct_lift_fd_vs_control
FROM rates
ORDER BY experiment_group DESC;
