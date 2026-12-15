-- Exception list: orders not yet delivered, as of :as_of, that are past
-- their promised date or whose seller missed the hand-over deadline.
SELECT o.order_id,
       o.order_status,
       DATE(o.purchase_ts)                                                AS purchase_date,
       o.estimated_delivery_date,
       DATEDIFF(:as_of, o.estimated_delivery_date)                        AS days_past_promise,
       CASE
         WHEN o.carrier_handover_ts IS NULL AND o.shipping_limit_ts < :as_of
              THEN 'Seller has not shipped (deadline passed)'
         WHEN o.carrier_handover_ts IS NULL THEN 'Awaiting seller dispatch'
         ELSE 'With carrier'
       END                                                                AS stage,
       c.state                                                            AS customer_state,
       s.seller_id,
       s.state                                                            AS seller_state,
       ROUND(o.items_value + o.freight_value, 2)                          AS order_value
FROM fact_orders o
JOIN dim_customer c   ON c.customer_key = o.customer_key
LEFT JOIN dim_seller s ON s.seller_key  = o.primary_seller_key
WHERE o.delivery_outcome = 'IN_PROGRESS'
  AND o.purchase_ts < :as_of + INTERVAL 1 DAY
  AND (o.estimated_delivery_date < :as_of
       OR (o.carrier_handover_ts IS NULL AND o.shipping_limit_ts < :as_of))
ORDER BY days_past_promise DESC, order_value DESC;
