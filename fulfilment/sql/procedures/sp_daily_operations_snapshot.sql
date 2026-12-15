-- single-statement
-- Operations snapshot for one day: what came in, what went out, what is overdue.
-- Usage: CALL sp_daily_operations_snapshot('2018-05-15');
CREATE PROCEDURE sp_daily_operations_snapshot(IN p_day DATE)
BEGIN
    SELECT p_day                                                            AS snapshot_date,
           SUM(DATE(purchase_ts) = p_day)                                   AS orders_placed,
           SUM(DATE(carrier_handover_ts) = p_day)                           AS handed_to_carrier,
           SUM(DATE(delivered_ts) = p_day AND delivery_outcome IN ('ON_TIME', 'LATE')) AS delivered,
           SUM(DATE(delivered_ts) = p_day AND delivery_outcome = 'LATE')    AS delivered_late,
           SUM(purchase_ts < p_day + INTERVAL 1 DAY
               AND order_status NOT IN ('canceled', 'unavailable')
               AND (delivered_ts IS NULL OR delivered_ts >= p_day + INTERVAL 1 DAY)
               AND estimated_delivery_date < p_day)                         AS open_past_promise,
           SUM(purchase_ts < p_day + INTERVAL 1 DAY
               AND order_status NOT IN ('canceled', 'unavailable')
               AND carrier_handover_ts IS NULL
               AND shipping_limit_ts < p_day)                               AS awaiting_seller_past_deadline
    FROM fact_orders;
END
