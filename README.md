# Olist Fulfilment & Shipment Delay Analytics

An end-to-end order-tracking and shipment-reporting platform built on
**~100,000 real e-commerce orders** (the public Olist Brazilian E-Commerce
dataset). A Python ETL pipeline loads the raw data into a **MySQL star schema**
with data-quality checks and an audit trail. A layer of **SQL analyses**
(window functions, CTEs, a stored procedure) explains *why* orders arrive late,
and the results are delivered as an interactive **Streamlit dashboard** and an
automated **Excel operations report**.

![Delay analysis charts](docs/images/delays.png)

## What the data shows

Figures cover orders placed Jan 2017 – Aug 2018 (the dataset's complete months).

| Question | Answer |
|---|---|
| How reliable is delivery? | **93.2%** of 96,203 delivered orders arrived by the promised date; average delivery took **12.5 days** against **24.3 days** promised. |
| Where do late orders lose time? | In **carrier transit**: 27.9 days for late orders vs 8.0 for on-time ones. Seller handling roughly doubles too (5.5 vs 2.6 days). |
| What causes late deliveries? | **68%** carrier transit delay, **28%** seller missed the hand-over deadline, **4%** slow payment approval. |
| Does lateness hurt customers? | 1-star reviews rise from **7%** (delivered early) to **59–71%** (4+ days late); average review falls from 4.31 to 1.67. |
| …and repeat business? | Customers whose first order was late came back **17% less often** (2.57% vs 3.11%). |
| Where is it worst? | The Northeast: Alagoas **21.5%** late, Maranhão 17.5%. The worst lane is São Paulo → Maranhão at **19.0%** late. |

![Geography and seller charts](docs/images/geography_sellers.png)

## Architecture

```mermaid
flowchart LR
    A[8 Olist CSV files<br/>~550k rows] --> B[Extract<br/>pandas]
    B --> C[Transform<br/>clean · validate · derive lead times]
    C -->|14 data-quality checks| Q[(data_quality_issues)]
    C --> D[(MySQL 8 star schema<br/>4 dimensions · 3 facts)]
    C -->|run audit| R[(etl_run_log)]
    D --> E[13 SQL analyses<br/>+ view + stored procedure]
    E --> F[Streamlit dashboard<br/>8 pages]
    E --> G[Excel report<br/>12 formatted sheets]
    E --> H[CLI queries]
```

| Layer | Tools |
|---|---|
| Database | MySQL 8.4 (star schema, foreign keys, indexes, view, stored procedure) |
| Pipeline | Python 3.12, pandas, SQLAlchemy, mysql-connector-python |
| Analysis | SQL: CTEs, window functions (`LAG`, `RANK`, `DENSE_RANK`, `NTILE`, `ROW_NUMBER`, rolling `AVG … ROWS BETWEEN`), `CASE` classification |
| Dashboard | Streamlit, Plotly (choropleth map, interactive charts, CSV downloads) |
| Reporting | openpyxl (formatted Excel with native charts and conditional formatting) |
| Quality | pytest (43 tests), GitHub Actions CI against a MySQL service container |

## Data model

```
                 dim_date
                    │
dim_customer ── fact_orders ── dim_seller (primary seller)
                    │    └──── dim_product (primary product)
          ┌─────────┴─────────┐
  fact_order_items      fact_payments
   (→ dim_product, dim_seller)
```

`fact_orders` holds one row per order with its whole journey: purchase →
payment approval → hand-over to carrier → delivery, against the promised date.
The pipeline derives the **lead-time breakdown** (approval hours, seller
handling days, carrier transit days), delay in days, whether the seller missed
the hand-over deadline, whether the shipment crossed state lines, and a
`delivery_outcome` of `ON_TIME`, `LATE`, `IN_PROGRESS`, `NOT_DELIVERED` or
`DATA_ERROR`.

## Data quality

Real data is messy. The pipeline never silently drops or "fixes" a row: each
problem is counted, handled by a stated rule, and logged in
`data_quality_issues` for every run.

| Check | Rows | Handling |
|---|---:|---|
| Carrier hand-over recorded before the purchase | 166 | stage times not calculated |
| Delivered before handed to the carrier | 23 | transit time not calculated |
| Status "delivered" but no delivery date | 8 | outcome `DATA_ERROR` |
| Carrier hand-over before payment approval | 1,193 | handling time not calculated |
| Orders with no items (cancelled/unavailable) | 775 | kept with zero value |
| Products with no category | 610 | category `unknown` |
| Orders with more than one review | 555 | latest review kept |
| Payment total differs from order value by > R$1 | 250 | kept (instalment interest, vouchers) |
| …and 6 more | | see the dashboard's *Data quality* page |

Each run is also recorded in `etl_run_log` (start, end, status, rows loaded per
table, error message), and a run either loads every table or none.

## SQL analyses

Each analysis is a readable `.sql` file in
[fulfilment/sql/analytics/](fulfilment/sql/analytics/), filtered by purchase
date:

| File | Answers | Techniques |
|---|---|---|
| `kpi_summary` | Headline KPIs | conditional aggregation |
| `monthly_trend` | Monthly late rate, change and 3-month rolling average | CTE, `LAG`, `AVG() OVER (ROWS BETWEEN 2 PRECEDING …)`, named `WINDOW` |
| `state_performance` | Late rate by state, ranked | `RANK() OVER` |
| `route_performance` | Worst seller-state → customer-state lanes | CTE, `HAVING`, `RANK` |
| `seller_scorecard` | Seller reliability with A–D tiers | 2 CTEs, `DENSE_RANK`, `NTILE(4)` |
| `category_performance` | Revenue share and lateness by category | `SUM(SUM()) OVER ()` |
| `delay_stage_breakdown` | Time per fulfilment stage, on-time vs late | |
| `delay_root_cause` | Most likely cause of each late order | `CASE` rules, share of total |
| `review_impact` | Reviews by delivery timing bucket | |
| `weekday_pattern` | Dispatch speed by order weekday | |
| `open_orders_at_risk` | Exception list: open orders past promise or deadline | |
| `repeat_purchase_by_experience` | Repeat rate after a late vs on-time first order | `ROW_NUMBER`, `COUNT() OVER (PARTITION BY)` |
| `data_quality_report` | Findings of the latest ETL run | |

There is also the `v_order_delivery` view (one wide row per order) and the
`sp_daily_operations_snapshot(date)` stored procedure: orders placed, handed
over, delivered and delivered late on a day, plus the open backlog past its
promise.

## Running it

**Prerequisites:** Python 3.10+ and MySQL 8 running locally.

```bash
pip install -r requirements.txt

# 1. Database: create a database and a user, then fill in .env
#    CREATE DATABASE olist_analytics; CREATE DATABASE olist_analytics_test;
#    CREATE USER 'olist_app'@'localhost' IDENTIFIED BY '...';
#    GRANT ALL ON olist_analytics.* TO 'olist_app'@'localhost';
#    GRANT ALL ON olist_analytics_test.* TO 'olist_app'@'localhost';
cp .env.example .env

# 2. Data: download and verify the Olist CSVs (checksums checked)
python scripts/download_data.py

# 3. Load: about 1.5 minutes for ~450k rows
python -m fulfilment etl

# 4. Use it
python -m fulfilment dashboard                       # http://localhost:8501
python -m fulfilment report                          # output/fulfilment_report_2018-08-31.xlsx
python -m fulfilment report --start 2018-01-01 --end 2018-06-30
python -m fulfilment query seller_scorecard --limit 10
```

> **No admin rights?** MySQL also runs from its ZIP package without
> installation: extract it, run `mysqld --initialize-insecure`, then start
> `mysqld`. [scripts/start_mysql.ps1](scripts/start_mysql.ps1) starts a server
> installed that way in `%USERPROFILE%\mysql`.

### Tests

```bash
python -m pytest -v
```

- **Unit tests** check every transformation rule on a small hand-built set of
  orders whose correct results are known: lead times, outcomes, roll-ups and
  data-quality flags.
- **SQL tests** load those same orders into a MySQL test database and check
  every analysis and the stored procedure against hand-calculated answers.
- **Integration tests** run the real pipeline on a 1,500-order slice: row
  counts, referential integrity, re-runs that don't duplicate data, and
  failure logging.
- **Dashboard tests** render all 8 pages headlessly against the loaded database.

CI runs the suite on every push against a MySQL 8.4 service container. The
full-data tests skip there, since the CSVs are not in the repository.

## Project structure

```
fulfilment/
  etl/transform.py      cleaning, validation, lead-time derivation (pure pandas)
  etl/pipeline.py       load into MySQL in one transaction, audit log
  sql/schema.sql        star schema
  sql/views/            v_order_delivery
  sql/procedures/       sp_daily_operations_snapshot
  sql/analytics/        13 analysis queries
  analytics.py          runs the analyses with parameters
  insights.py           plain-language findings from the results
  charts.py             Plotly charts (shared by dashboard and docs)
  report.py             Excel report
dashboard/              Streamlit app (8 pages)
scripts/                data download, MySQL start/stop
tests/                  pytest suite
```

## Data source and licence

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
released under **CC BY-NC-SA 4.0**. Customer and seller identities in the
dataset are anonymised by Olist. The data files are not redistributed in this
repository; `scripts/download_data.py` fetches them. Brazil state outlines come
from [click_that_hood](https://github.com/codeforamerica/click_that_hood).
