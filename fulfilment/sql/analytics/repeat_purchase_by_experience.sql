-- Did a late first delivery make customers less likely to buy again?
-- Each customer's first order (by customer_unique_id) is compared with
-- whether they placed any later order.
WITH ranked AS (
    SELECT c.customer_unique_id,
           o.delivery_outcome,
           ROW_NUMBER() OVER (PARTITION BY c.customer_unique_id ORDER BY o.purchase_ts) AS order_no,
           COUNT(*)     OVER (PARTITION BY c.customer_unique_id)                        AS total_orders
    FROM fact_orders o
    JOIN dim_customer c ON c.customer_key = o.customer_key
    WHERE o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
)
SELECT delivery_outcome                                                   AS first_order_outcome,
       COUNT(*)                                                           AS customers,
       SUM(total_orders > 1)                                              AS came_back,
       ROUND(100 * AVG(total_orders > 1), 2)                              AS repeat_rate_pct
FROM ranked
WHERE order_no = 1 AND delivery_outcome IN ('ON_TIME', 'LATE')
GROUP BY delivery_outcome
ORDER BY delivery_outcome DESC;
