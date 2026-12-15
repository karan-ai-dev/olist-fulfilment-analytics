-- Month-by-month delivery performance with month-over-month change (LAG)
-- and a 3-month rolling late rate (window frame).
WITH monthly AS (
    SELECT d.period_month,
           COUNT(*)                                                       AS orders,
           SUM(o.delivery_outcome IN ('ON_TIME', 'LATE'))                 AS delivered,
           SUM(o.delivery_outcome = 'LATE')                               AS late,
           ROUND(AVG(o.total_delivery_days), 2)                           AS avg_delivery_days,
           ROUND(AVG(o.review_score), 2)                                  AS avg_review,
           ROUND(SUM(o.items_value + o.freight_value), 2)                 AS gmv
    FROM fact_orders o
    JOIN dim_date d ON d.date_key = o.purchase_date_key
    WHERE o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
    GROUP BY d.period_month
)
SELECT period_month,
       orders,
       delivered,
       late,
       ROUND(100 * late / NULLIF(delivered, 0), 2)                        AS late_pct,
       ROUND(100 * late / NULLIF(delivered, 0)
             - LAG(100 * late / NULLIF(delivered, 0)) OVER w, 2)          AS late_pct_change,
       ROUND(AVG(100 * late / NULLIF(delivered, 0))
             OVER (ORDER BY period_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS late_pct_3m_avg,
       avg_delivery_days,
       avg_review,
       gmv,
       ROUND(100 * (orders - LAG(orders) OVER w) / LAG(orders) OVER w, 1) AS orders_growth_pct
FROM monthly
WINDOW w AS (ORDER BY period_month)
ORDER BY period_month;
