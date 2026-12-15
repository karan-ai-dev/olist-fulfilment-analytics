-- Seller scorecard: speed, reliability and customer rating per seller,
-- with a performance tier (NTILE quartiles) and a delay ranking.
WITH seller_orders AS (
    SELECT i.seller_key,
           o.order_id,
           o.delivery_outcome,
           o.is_late,
           o.review_score,
           MAX(o.carrier_handover_ts > i.shipping_limit_ts)               AS missed_deadline,
           MAX(TIMESTAMPDIFF(MINUTE, o.approved_ts, o.carrier_handover_ts)) / 1440 AS handling_days,
           SUM(i.price)                                                   AS revenue
    FROM fact_order_items i
    JOIN fact_orders o ON o.order_id = i.order_id
    WHERE o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
    GROUP BY i.seller_key, o.order_id, o.delivery_outcome, o.is_late, o.review_score
),
scored AS (
    SELECT seller_key,
           COUNT(*)                                                       AS orders,
           SUM(delivery_outcome IN ('ON_TIME', 'LATE'))                   AS delivered,
           AVG(CASE WHEN delivery_outcome IN ('ON_TIME', 'LATE') THEN is_late END) AS late_rate,
           AVG(missed_deadline)                                           AS missed_rate,
           AVG(CASE WHEN handling_days >= 0 THEN handling_days END)       AS handling_days,
           AVG(review_score)                                              AS avg_review,
           SUM(revenue)                                                   AS revenue
    FROM seller_orders
    GROUP BY seller_key
    HAVING SUM(delivery_outcome IN ('ON_TIME', 'LATE')) >= :min_orders
)
SELECT s.seller_id,
       s.city,
       s.state,
       sc.orders,
       sc.delivered,
       ROUND(100 * sc.late_rate, 2)                                       AS late_pct,
       ROUND(100 * sc.missed_rate, 2)                                     AS missed_deadline_pct,
       ROUND(sc.handling_days, 2)                                         AS avg_handling_days,
       ROUND(sc.avg_review, 2)                                            AS avg_review,
       ROUND(sc.revenue, 2)                                               AS revenue,
       DENSE_RANK() OVER (ORDER BY sc.late_rate DESC)                     AS delay_rank,
       CASE NTILE(4) OVER (ORDER BY sc.late_rate, sc.missed_rate, sc.avg_review DESC)
            WHEN 1 THEN 'A - Excellent'
            WHEN 2 THEN 'B - Good'
            WHEN 3 THEN 'C - Watch'
            ELSE 'D - Action needed' END                                  AS tier
FROM scored sc
JOIN dim_seller s ON s.seller_key = sc.seller_key
ORDER BY delay_rank, sc.orders DESC;
