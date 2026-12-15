-- One wide row per order with customer, seller and product context.
-- Used by the dashboard's order lookup and for ad-hoc analysis.
CREATE OR REPLACE VIEW v_order_delivery AS
SELECT o.order_id,
       o.order_status,
       o.delivery_outcome,
       o.purchase_ts,
       d.period_month,
       d.day_name                AS purchase_day,
       o.approved_ts,
       o.carrier_handover_ts,
       o.delivered_ts,
       o.estimated_delivery_date,
       o.shipping_limit_ts,
       o.approval_hours,
       o.seller_handling_days,
       o.carrier_transit_days,
       o.total_delivery_days,
       o.promised_days,
       o.delay_days,
       o.is_late,
       o.seller_missed_deadline,
       o.is_cross_state,
       o.item_count,
       o.items_value,
       o.freight_value,
       o.payment_value,
       o.payment_type,
       o.review_score,
       o.dq_flags,
       c.customer_unique_id,
       c.city                    AS customer_city,
       c.state                   AS customer_state,
       c.region                  AS customer_region,
       s.seller_id,
       s.city                    AS seller_city,
       s.state                   AS seller_state,
       p.category
FROM fact_orders o
JOIN dim_customer c   ON c.customer_key = o.customer_key
JOIN dim_date d       ON d.date_key     = o.purchase_date_key
LEFT JOIN dim_seller s  ON s.seller_key  = o.primary_seller_key
LEFT JOIN dim_product p ON p.product_key = o.primary_product_key;
