-- How delivery timing drives customer satisfaction.
SELECT CASE
         WHEN delay_days <= -10 THEN '1. 10+ days early'
         WHEN delay_days <= -1  THEN '2. 1-9 days early'
         WHEN delay_days = 0    THEN '3. On the promised day'
         WHEN delay_days <= 3   THEN '4. 1-3 days late'
         WHEN delay_days <= 7   THEN '5. 4-7 days late'
         WHEN delay_days <= 14  THEN '6. 8-14 days late'
         ELSE                        '7. 15+ days late'
       END                                                                AS delivery_timing,
       COUNT(*)                                                           AS orders,
       ROUND(AVG(review_score), 2)                                        AS avg_review,
       ROUND(100 * AVG(review_score = 1), 1)                              AS one_star_pct,
       ROUND(100 * AVG(review_score = 5), 1)                              AS five_star_pct,
       ROUND(100 * AVG(has_review_comment), 1)                            AS wrote_comment_pct
FROM fact_orders
WHERE delivery_outcome IN ('ON_TIME', 'LATE')
  AND review_score IS NOT NULL
  AND purchase_ts >= :start_date AND purchase_ts < :end_date + INTERVAL 1 DAY
GROUP BY delivery_timing
ORDER BY delivery_timing;
