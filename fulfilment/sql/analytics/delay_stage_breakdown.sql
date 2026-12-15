-- Where does the time go? Average duration of each fulfilment stage,
-- on-time vs late orders. Only orders with all stages valid are compared.
SELECT delivery_outcome,
       COUNT(*)                                                           AS orders,
       ROUND(AVG(approval_hours) / 24, 2)                                 AS approval_days,
       ROUND(AVG(seller_handling_days), 2)                                AS seller_handling_days,
       ROUND(AVG(carrier_transit_days), 2)                                AS carrier_transit_days,
       ROUND(AVG(total_delivery_days), 2)                                 AS total_days,
       ROUND(AVG(promised_days), 2)                                       AS promised_days,
       ROUND(100 * AVG(seller_missed_deadline), 2)                        AS seller_missed_deadline_pct
FROM fact_orders
WHERE delivery_outcome IN ('ON_TIME', 'LATE')
  AND approval_hours IS NOT NULL
  AND seller_handling_days IS NOT NULL
  AND carrier_transit_days IS NOT NULL
  AND purchase_ts >= :start_date AND purchase_ts < :end_date + INTERVAL 1 DAY
GROUP BY delivery_outcome
ORDER BY delivery_outcome DESC;
