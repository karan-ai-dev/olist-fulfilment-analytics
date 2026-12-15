-- Delivery performance by customer state, ranked from worst late rate.
SELECT c.state,
       c.region,
       COUNT(*)                                                           AS orders,
       SUM(o.delivery_outcome IN ('ON_TIME', 'LATE'))                     AS delivered,
       ROUND(100 * AVG(CASE WHEN o.delivery_outcome IN ('ON_TIME', 'LATE')
                            THEN o.is_late END), 2)                       AS late_pct,
       ROUND(AVG(o.total_delivery_days), 1)                               AS avg_delivery_days,
       ROUND(AVG(o.promised_days), 1)                                     AS avg_promised_days,
       ROUND(AVG(o.freight_value / NULLIF(o.items_value, 0)) * 100, 1)    AS freight_pct_of_price,
       ROUND(AVG(o.review_score), 2)                                      AS avg_review,
       RANK() OVER (ORDER BY AVG(CASE WHEN o.delivery_outcome IN ('ON_TIME', 'LATE')
                                      THEN o.is_late END) DESC)           AS late_rank
FROM fact_orders o
JOIN dim_customer c ON c.customer_key = o.customer_key
WHERE o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
GROUP BY c.state, c.region
ORDER BY late_rank;
