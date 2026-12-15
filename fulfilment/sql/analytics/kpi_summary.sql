-- Headline numbers for the selected period.
SELECT COUNT(*)                                                          AS orders,
       SUM(delivery_outcome IN ('ON_TIME', 'LATE'))                      AS delivered,
       ROUND(100 * AVG(CASE WHEN delivery_outcome IN ('ON_TIME', 'LATE')
                            THEN is_late = 0 END), 2)                    AS on_time_pct,
       ROUND(AVG(total_delivery_days), 2)                                AS avg_delivery_days,
       ROUND(AVG(promised_days), 1)                                      AS avg_promised_days,
       ROUND(AVG(CASE WHEN delivery_outcome = 'LATE' THEN delay_days END), 1) AS avg_days_late,
       ROUND(AVG(review_score), 2)                                       AS avg_review,
       ROUND(SUM(CASE WHEN delivery_outcome <> 'NOT_DELIVERED'
                      THEN items_value + freight_value ELSE 0 END), 2)   AS gmv,
       ROUND(100 * AVG(delivery_outcome = 'NOT_DELIVERED'), 2)           AS cancel_pct,
       ROUND(100 * AVG(CASE WHEN seller_missed_deadline IS NOT NULL
                            THEN seller_missed_deadline END), 2)         AS seller_missed_deadline_pct
FROM fact_orders
WHERE purchase_ts >= :start_date AND purchase_ts < :end_date + INTERVAL 1 DAY;
