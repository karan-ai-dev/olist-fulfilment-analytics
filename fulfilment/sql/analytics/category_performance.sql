-- Product categories: volume, revenue, delivery reliability and rating.
SELECT p.category,
       COUNT(*)                                                           AS orders,
       ROUND(SUM(o.items_value), 2)                                       AS revenue,
       ROUND(100 * AVG(CASE WHEN o.delivery_outcome IN ('ON_TIME', 'LATE')
                            THEN o.is_late END), 2)                       AS late_pct,
       ROUND(AVG(o.total_delivery_days), 1)                               AS avg_delivery_days,
       ROUND(100 * AVG(o.freight_value / NULLIF(o.items_value, 0)), 1)    AS freight_pct_of_price,
       ROUND(AVG(o.review_score), 2)                                      AS avg_review,
       ROUND(100 * SUM(o.items_value) / SUM(SUM(o.items_value)) OVER (), 2) AS revenue_share_pct
FROM fact_orders o
JOIN dim_product p ON p.product_key = o.primary_product_key
WHERE o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
GROUP BY p.category
HAVING COUNT(*) >= :min_orders
ORDER BY revenue DESC;
