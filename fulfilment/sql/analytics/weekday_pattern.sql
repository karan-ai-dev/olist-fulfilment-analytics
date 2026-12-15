-- Does the day an order is placed affect dispatch speed and lateness?
SELECT d.day_of_week,
       d.day_name,
       COUNT(*)                                                           AS orders,
       ROUND(AVG(o.seller_handling_days), 2)                              AS avg_handling_days,
       ROUND(100 * AVG(CASE WHEN o.delivery_outcome IN ('ON_TIME', 'LATE')
                            THEN o.is_late END), 2)                       AS late_pct,
       ROUND(AVG(o.total_delivery_days), 2)                               AS avg_delivery_days
FROM fact_orders o
JOIN dim_date d ON d.date_key = o.purchase_date_key
WHERE o.purchase_ts >= :start_date AND o.purchase_ts < :end_date + INTERVAL 1 DAY
GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week;
