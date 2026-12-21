# Zippto Night Owl — M3: The 12 Business Questions (Answer Table & SQL)

All answers computed on cleaned, delivered orders (IST timestamps, duplicates & test orders removed, refunds linked via `-R` suffix). Every query verified 1-to-1 in SQLite (`outputs/zippto_night_owl.db`) via `sql/02_twelve_questions.sql`.

| Q# | Business Question | Verified Answer | Key Context / Trap Avoided |
|---|---|---|---|
| **Q1** | How many delivered orders are there after cleaning (all 16 weeks)? | **316,981** | Excludes 3,702 dup rows, 900 unique test orders, 8,661 cancelled; links 10,005 refunds. |
| **Q2** | Net GMV (GMV minus refunds) by city since launch, ranked. | **#1 Bengaluru: ₹32,123,771.74 | #2 Mumbai: ₹29,164,027.49 | #3 Gurugram: ₹17,017,372.66 | #4 Hyderabad: ₹16,815,852.52** | Refunds linked to parent order_id via '-R' suffix; IST launch >= 2026-09-28 00:00. |
| **Q3** | Share of orders since launch that are night orders (%). | **16.89% (29,343 / 173,726)** | Night = 00:00–03:59:59 IST after shifting 102,224 UTC rows (+05:30). |
| **Q4** | Average order value (GMV) of night and day orders since launch. | **Night: ₹475.08 | Day: ₹575.30** | Night baskets are ₹100.22 (-17.4%) smaller than day baskets. |
| **Q5** | On-time % (delivered <= promised minutes) for night and day orders since launch. | **Night: 80.31% | Day: 66.58%** | Night has a 15-min SLA (avg 12.5m) vs Day's 10-min SLA (avg 9.1m). |
| **Q6** | Contribution margin per order for night and day orders since launch. | **Night: -₹21.52 | Day: ₹97.17** | cost_sheet.json formula; 896/896 store-nights active (0 empty), ₹20.61L total fixed store cost. Adj. for 22% refund GM: Night −₹24.36 | Day ₹94.88. |
| **Q7** | Which city has the most negative contribution margin per night order? | **Hyderabad (-₹52.14/order; runner-up Gurugram -₹50.65)** | Low store-night density: Hyderabad 22.6/sn (−₹101.80 store cost/ord), Gurugram 23.4/sn (−₹98.34/ord). |
| **Q8** | Night repeat rate: % of night customers with 2+ night orders since launch. | **85.72% (7,687 / 8,968)** | High repeat among the 21.4% of customers who adopt night (avg 3.27 orders/buyer). |
| **Q9** | Refund rate (refunded GMV as % of GMV) for night and day orders since launch. | **Night: 2.72% | Day: 1.81%** | Order incidence: Night 4.62% vs Day 2.99%. Flat across on-time vs late orders. |
| **Q10** | How many duplicate order rows did you remove? | **3,702 duplicate rows (1,133 exact + 2,569 differing in city/TZ)** | 3,461 real delivered + 16 test delivered + 123 refunded + 101 real cancelled + 1 test cancelled. Naive drop_duplicates() catches only 1,133! |
| **Q11** | How many raw rows have timestamps in UTC? | **102,224 raw rows (30.04%)** | 100% 1-to-1 with source_system='legacy_pos' and trailing 'Z'. |
| **Q12** | Experiment: night orders per assigned user (free delivery vs control) & % lift. | **Free Delivery: 0.7467 | Control: 0.6501 | Lift: +14.85%** | Pooled 8w lift (p=1.6e-10), but decayed +36.6% (Wk 9) → −0.03% (Wk 16)! |

## Exact SQL Queries (`sql/02_twelve_questions.sql`)

### Q1: How many delivered orders are there after cleaning (all 16 weeks)?
```sql
SELECT
    COUNT(*) AS delivered_orders_all_16w
FROM clean_delivered_orders;
```

### Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
```sql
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
```

### Q3: Share of orders since launch that are night orders (%).
```sql
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_post_launch_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM clean_delivered_orders
WHERE since_launch = 1;
```

### Q4: Average order value (GMV) of night and day orders since launch.
```sql
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr
FROM clean_delivered_orders
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q5: On-time % (delivered <= promised minutes) for night and day orders since launch.
```sql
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
```

### Q6: Contribution margin per order for night and day orders since launch.
```sql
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
```

### Q7: Which city has the most negative contribution margin per night order?
```sql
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
```

### Q8: Night repeat rate: % of night customers with 2+ night orders since launch.
```sql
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
```

### Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
```sql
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
```

### Q10: How many duplicate order rows did you remove?
```sql
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;
```

### Q11: How many raw rows have timestamps in UTC?
```sql
SELECT
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS raw_utc_rows,
    COUNT(*) AS total_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) / COUNT(*), 2) AS raw_utc_pct
FROM raw_orders;
```

### Q12: Experiment: night orders per assigned user (free delivery vs control) & % lift.
```sql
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
```
