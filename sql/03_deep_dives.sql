-- ============================================================================
-- Zippto Night Owl | 03_deep_dives.sql
-- Supporting SQL queries for M1 (DQ audit), M2 (Hour bands), M4 (Novelty),
-- and Bonus (Daytime Halo + Store Economics)
-- ============================================================================

-- 1. Unit economics by hour band since launch (M2)
SELECT
    hour_band,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_del_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_rev,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_pkg,
    ROUND(AVG(night_store_cost), 2) AS avg_store_cost,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm,
    ROUND(100.0 * AVG(is_on_time), 2) AS on_time_pct,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM clean_delivered_orders
WHERE since_launch = 1
GROUP BY hour_band
ORDER BY MIN(hour_ist);

-- 2. Weekly experiment lift & novelty decay (M4)
WITH grp_n AS (
    SELECT
        SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END) AS n_fd,
        SUM(CASE WHEN experiment_group = 'control' THEN 1 ELSE 0 END) AS n_ct
    FROM experiment_assignment
),
wk AS (
    SELECT
        week_num,
        SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END) AS fd_orders,
        SUM(CASE WHEN experiment_group = 'control' THEN 1 ELSE 0 END) AS ct_orders
    FROM clean_delivered_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY week_num
)
SELECT
    w.week_num,
    w.fd_orders,
    w.ct_orders,
    ROUND(1.0 * w.fd_orders / g.n_fd, 4) AS fd_orders_per_user,
    ROUND(1.0 * w.ct_orders / g.n_ct, 4) AS ct_orders_per_user,
    ROUND(100.0 * ((1.0 * w.fd_orders / g.n_fd) - (1.0 * w.ct_orders / g.n_ct)) / (1.0 * w.ct_orders / g.n_ct), 2) AS lift_pct
FROM wk w
CROSS JOIN grp_n g
ORDER BY w.week_num;

-- 3. Store-level night economics and utilization (M2 drill-down)
SELECT
    o.city,
    o.store_id,
    COUNT(*) AS night_orders,
    ROUND(COUNT(*) / 56.0, 2) AS orders_per_night,
    ROUND(AVG(cm_before_store), 2) AS cm_ex_store,
    ROUND(AVG(night_store_cost), 2) AS store_cost_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm_8w,
    ROUND(100.0 * AVG(is_on_time), 2) AS on_time_pct
FROM clean_delivered_orders o
WHERE o.since_launch = 1 AND o.is_night = 1
GROUP BY o.city, o.store_id
ORDER BY cm_per_order ASC;

-- 4. Raw city spelling variant audit (M1)
SELECT
    city AS raw_city,
    COUNT(*) AS raw_rows,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS utc_rows
FROM raw_orders
GROUP BY city
ORDER BY raw_rows DESC;

-- 5. Daytime order comparison (pre vs post launch by experiment group, Bonus)
WITH user_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        SUM(CASE WHEN o.since_launch = 0 THEN 1 ELSE 0 END) AS pre_day_orders,
        SUM(CASE WHEN o.since_launch = 1 AND o.is_night = 0 THEN 1 ELSE 0 END) AS post_day_orders,
        SUM(CASE WHEN o.since_launch = 1 AND o.is_night = 1 THEN 1 ELSE 0 END) AS post_night_orders
    FROM experiment_assignment e
    LEFT JOIN clean_delivered_orders o ON e.customer_id = o.customer_id
    GROUP BY e.customer_id, e.experiment_group
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    ROUND(AVG(pre_day_orders), 4) AS avg_pre_day_orders,
    ROUND(AVG(post_day_orders), 4) AS avg_post_day_orders,
    ROUND(AVG(post_day_orders - pre_day_orders), 4) AS avg_day_change,
    ROUND(AVG(post_night_orders), 4) AS avg_post_night_orders
FROM user_orders
GROUP BY experiment_group;

-- 6. Night cancellation rate by city (post-launch)
SELECT
    d.city,
    d.del_orders,
    COALESCE(c.canc_orders, 0) AS canc_orders,
    ROUND(100.0 * COALESCE(c.canc_orders, 0) / (d.del_orders + COALESCE(c.canc_orders, 0)), 2) AS cancel_rate_pct
FROM (
    SELECT city, COUNT(*) AS del_orders
    FROM clean_delivered_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY city
) d
LEFT JOIN (
    SELECT city, COUNT(*) AS canc_orders
    FROM clean_cancelled_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY city
) c ON d.city = c.city
ORDER BY cancel_rate_pct DESC;
