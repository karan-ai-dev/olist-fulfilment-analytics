-- Shipping lanes (seller state -> customer state) with enough volume to judge,
-- ranked by late rate. Uses the order's primary seller.
WITH lanes AS (
    SELECT s.state                                                        AS seller_state,
           c.state                                                        AS customer_state,
           COUNT(*)                                                       AS delivered,
           SUM(o.is_late)                                                 AS late,
           AVG(o.carrier_transit_days)                                    AS avg_transit,
           AVG(o.promised_days)                                           AS avg_promised
    FROM fact_orders o
    JOIN dim_customer c ON c.customer_key = o.customer_key
    JOIN dim_seller s   ON s.seller_key   = o.primary_seller_key
    WHERE o.delivery_outcome IN ('ON_TIME', 'LATE')
      AND o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
    GROUP BY s.state, c.state
    HAVING COUNT(*) >= :min_orders
)
SELECT CONCAT(seller_state, ' -> ', customer_state)                       AS lane,
       seller_state,
       customer_state,
       delivered,
       late,
       ROUND(100 * late / delivered, 2)                                   AS late_pct,
       ROUND(avg_transit, 1)                                              AS avg_transit_days,
       ROUND(avg_promised, 1)                                             AS avg_promised_days,
       RANK() OVER (ORDER BY late / delivered DESC)                       AS late_rank
FROM lanes
ORDER BY late_rank
LIMIT :top_n;
