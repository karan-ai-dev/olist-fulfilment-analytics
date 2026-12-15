-- Most likely cause of each late delivery.
--   1. Seller handed the parcel to the carrier after the agreed deadline
--   2. Payment approval took more than 2 days
--   3. Otherwise the time was lost in carrier transit
WITH late AS (
    SELECT CASE
             WHEN seller_missed_deadline = 1 THEN 'Seller missed hand-over deadline'
             WHEN approval_hours > 48         THEN 'Slow payment approval (> 2 days)'
             WHEN carrier_transit_days IS NULL THEN 'Unknown (inconsistent timestamps)'
             ELSE 'Carrier transit delay'
           END                                                            AS root_cause,
           delay_days,
           review_score
    FROM fact_orders
    WHERE delivery_outcome = 'LATE'
      AND purchase_ts >= :start_date AND purchase_ts < :end_date + INTERVAL 1 DAY
)
SELECT root_cause,
       COUNT(*)                                                           AS late_orders,
       ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)                   AS share_pct,
       ROUND(AVG(delay_days), 1)                                          AS avg_days_late,
       ROUND(AVG(review_score), 2)                                        AS avg_review
FROM late
GROUP BY root_cause
ORDER BY late_orders DESC;
