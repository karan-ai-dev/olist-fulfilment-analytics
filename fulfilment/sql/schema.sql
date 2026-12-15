-- Olist fulfilment analytics: star schema (MySQL 8).
-- Full-refresh model: the ETL recreates these tables on every run.

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS fact_order_items;
DROP TABLE IF EXISTS fact_payments;
DROP TABLE IF EXISTS fact_orders;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_seller;
DROP TABLE IF EXISTS dim_customer;
DROP TABLE IF EXISTS dim_date;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE dim_date (
    date_key     INT         NOT NULL PRIMARY KEY,      -- yyyymmdd
    full_date    DATE        NOT NULL UNIQUE,
    year         SMALLINT    NOT NULL,
    quarter      TINYINT     NOT NULL,
    month        TINYINT     NOT NULL,
    month_name   VARCHAR(9)  NOT NULL,
    period_month CHAR(7)     NOT NULL,                  -- 'YYYY-MM'
    iso_week     TINYINT     NOT NULL,
    day_of_week  TINYINT     NOT NULL,                  -- 1 = Monday
    day_name     VARCHAR(9)  NOT NULL,
    is_weekend   TINYINT(1)  NOT NULL,
    INDEX idx_date_period (period_month)
);

CREATE TABLE dim_customer (
    customer_key       INT         NOT NULL PRIMARY KEY,
    customer_id        CHAR(32)    NOT NULL UNIQUE,
    customer_unique_id CHAR(32)    NOT NULL,            -- same person across orders
    zip_prefix         CHAR(5)     NOT NULL,
    city               VARCHAR(64) NOT NULL,
    state              CHAR(2)     NOT NULL,
    region             VARCHAR(12) NOT NULL,
    INDEX idx_customer_state (state),
    INDEX idx_customer_unique (customer_unique_id)
);

CREATE TABLE dim_seller (
    seller_key  INT         NOT NULL PRIMARY KEY,
    seller_id   CHAR(32)    NOT NULL UNIQUE,
    zip_prefix  CHAR(5)     NOT NULL,
    city        VARCHAR(64) NOT NULL,
    state       CHAR(2)     NOT NULL,
    region      VARCHAR(12) NOT NULL,
    INDEX idx_seller_state (state)
);

CREATE TABLE dim_product (
    product_key   INT          NOT NULL PRIMARY KEY,
    product_id    CHAR(32)     NOT NULL UNIQUE,
    category      VARCHAR(64)  NOT NULL,                -- English; 'unknown' if missing
    category_pt   VARCHAR(64)  NULL,
    weight_g      INT          NULL,
    volume_cm3    INT          NULL,
    photos_qty    TINYINT      NULL,
    INDEX idx_product_category (category)
);

-- One row per order: the order's journey and its outcome.
CREATE TABLE fact_orders (
    order_id                 CHAR(32)      NOT NULL PRIMARY KEY,
    customer_key             INT           NOT NULL,
    purchase_date_key        INT           NOT NULL,
    primary_seller_key       INT           NULL,        -- seller of the highest-value item
    primary_product_key      INT           NULL,
    order_status             VARCHAR(12)   NOT NULL,
    purchase_ts              DATETIME      NOT NULL,
    approved_ts              DATETIME      NULL,
    carrier_handover_ts      DATETIME      NULL,
    delivered_ts             DATETIME      NULL,
    estimated_delivery_date  DATE          NOT NULL,
    shipping_limit_ts        DATETIME      NULL,        -- earliest seller hand-over deadline
    item_count               SMALLINT      NOT NULL,
    seller_count             SMALLINT      NOT NULL,
    items_value              DECIMAL(10,2) NOT NULL,
    freight_value            DECIMAL(10,2) NOT NULL,
    payment_value            DECIMAL(10,2) NULL,
    payment_type             VARCHAR(12)   NULL,        -- type that paid the most
    max_installments         TINYINT       NULL,
    review_score             TINYINT       NULL,
    has_review_comment       TINYINT(1)    NOT NULL DEFAULT 0,
    is_cross_state           TINYINT(1)    NULL,        -- any seller in another state
    -- lead-time breakdown (NULL when a step is missing or timestamps are inconsistent)
    approval_hours           DECIMAL(8,2)  NULL,
    seller_handling_days     DECIMAL(6,2)  NULL,        -- approved -> handed to carrier
    carrier_transit_days     DECIMAL(6,2)  NULL,        -- carrier -> customer
    total_delivery_days      DECIMAL(6,2)  NULL,        -- purchase -> customer
    promised_days            SMALLINT      NOT NULL,    -- purchase -> estimated date
    delay_days               SMALLINT      NULL,        -- delivered date - estimated date
    is_late                  TINYINT(1)    NULL,
    seller_missed_deadline   TINYINT(1)    NULL,
    delivery_outcome         VARCHAR(16)   NOT NULL,    -- ON_TIME, LATE, IN_PROGRESS, NOT_DELIVERED, DATA_ERROR
    dq_flags                 VARCHAR(120)  NULL,
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_key)        REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_orders_date     FOREIGN KEY (purchase_date_key)   REFERENCES dim_date (date_key),
    CONSTRAINT fk_orders_seller   FOREIGN KEY (primary_seller_key)  REFERENCES dim_seller (seller_key),
    CONSTRAINT fk_orders_product  FOREIGN KEY (primary_product_key) REFERENCES dim_product (product_key),
    INDEX idx_orders_purchase (purchase_ts),
    INDEX idx_orders_outcome (delivery_outcome),
    INDEX idx_orders_status (order_status)
);

CREATE TABLE fact_order_items (
    order_id          CHAR(32)      NOT NULL,
    order_item_id     SMALLINT      NOT NULL,
    product_key       INT           NOT NULL,
    seller_key        INT           NOT NULL,
    shipping_limit_ts DATETIME      NOT NULL,
    price             DECIMAL(10,2) NOT NULL,
    freight_value     DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id),
    CONSTRAINT fk_items_order   FOREIGN KEY (order_id)    REFERENCES fact_orders (order_id),
    CONSTRAINT fk_items_product FOREIGN KEY (product_key) REFERENCES dim_product (product_key),
    CONSTRAINT fk_items_seller  FOREIGN KEY (seller_key)  REFERENCES dim_seller (seller_key),
    INDEX idx_items_seller (seller_key)
);

CREATE TABLE fact_payments (
    order_id           CHAR(32)      NOT NULL,
    payment_sequential SMALLINT      NOT NULL,
    payment_type       VARCHAR(12)   NOT NULL,
    installments       TINYINT       NOT NULL,
    payment_value      DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential),
    CONSTRAINT fk_payments_order FOREIGN KEY (order_id) REFERENCES fact_orders (order_id)
);

-- Pipeline audit trail (kept across runs).
CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id        INT AUTO_INCREMENT PRIMARY KEY,
    started_at    DATETIME     NOT NULL,
    finished_at   DATETIME     NULL,
    status        VARCHAR(10)  NOT NULL,                -- RUNNING, SUCCESS, FAILED
    rows_loaded   JSON         NULL,
    issues_found  INT          NULL,
    message       VARCHAR(500) NULL
);

CREATE TABLE IF NOT EXISTS data_quality_issues (
    issue_id      INT AUTO_INCREMENT PRIMARY KEY,
    run_id        INT          NOT NULL,
    check_name    VARCHAR(60)  NOT NULL,
    source_table  VARCHAR(40)  NOT NULL,
    severity      VARCHAR(8)   NOT NULL,                -- INFO, WARNING, ERROR
    rows_affected INT          NOT NULL,
    action_taken  VARCHAR(200) NOT NULL,
    sample_ids    VARCHAR(300) NULL,
    CONSTRAINT fk_dq_run FOREIGN KEY (run_id) REFERENCES etl_run_log (run_id)
);
