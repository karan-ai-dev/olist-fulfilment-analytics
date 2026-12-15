"""Run the named SQL analyses in sql/analytics/ and return DataFrames."""
from __future__ import annotations

from datetime import date
from functools import lru_cache

import pandas as pd
from sqlalchemy.engine import Engine

from .config import SQL_DIR
from .db import is_tidb, read_sql

ANALYTICS_DIR = SQL_DIR / "analytics"

# Olist has very few orders before 2017 and after Aug 2018 (data collection
# stopped), so the default window covers the 20 complete months in between.
DEFAULT_START = date(2017, 1, 1)
DEFAULT_END = date(2018, 8, 31)

# Extra parameters each query takes, with defaults.
QUERY_DEFAULTS: dict[str, dict] = {
    "kpi_summary": {},
    "monthly_trend": {},
    "state_performance": {},
    "route_performance": {"min_orders": 300, "top_n": 15},
    "seller_scorecard": {"min_orders": 50},
    "category_performance": {"min_orders": 500},
    "delay_stage_breakdown": {},
    "delay_root_cause": {},
    "review_impact": {},
    "weekday_pattern": {},
    "open_orders_at_risk": {"as_of": DEFAULT_END},
    "repeat_purchase_by_experience": {},
    "data_quality_report": {},
}


@lru_cache(maxsize=None)
def query_text(name: str) -> str:
    if name not in QUERY_DEFAULTS:
        raise KeyError(f"Unknown analysis {name!r}. Choose from: {', '.join(QUERY_DEFAULTS)}")
    return (ANALYTICS_DIR / f"{name}.sql").read_text(encoding="utf-8")


def run(engine: Engine, name: str, start_date=DEFAULT_START, end_date=DEFAULT_END,
        **params) -> pd.DataFrame:
    """Run one analysis for purchases between start_date and end_date (inclusive)."""
    if pd.Timestamp(start_date) > pd.Timestamp(end_date):
        raise ValueError("start_date must be on or before end_date")
    unknown = set(params) - set(QUERY_DEFAULTS.get(name, {}))
    if unknown:
        raise TypeError(f"{name} does not take parameter(s): {', '.join(sorted(unknown))}")
    bound = {"start_date": pd.Timestamp(start_date).date(), "end_date": pd.Timestamp(end_date).date(),
             **QUERY_DEFAULTS.get(name, {}), **params}
    sql = query_text(name)
    used = {k: v for k, v in bound.items() if f":{k}" in sql}
    return _tidy(read_sql(engine, sql, used))


# MySQL returns SUM() of 0/1 flags as DECIMAL; show these counts as whole numbers.
COUNT_COLUMNS = {"orders", "delivered", "late", "came_back", "late_orders", "customers",
                 "orders_placed", "handed_to_carrier", "delivered_late", "open_past_promise",
                 "awaiting_seller_past_deadline"}


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    for col in COUNT_COLUMNS & set(df.columns):
        df[col] = pd.to_numeric(df[col]).round().astype("Int64")
    return df


def run_all(engine: Engine, start_date=DEFAULT_START, end_date=DEFAULT_END) -> dict[str, pd.DataFrame]:
    return {name: run(engine, name, start_date, end_date) for name in QUERY_DEFAULTS}


def daily_snapshot(engine: Engine, day) -> pd.DataFrame:
    """Call the sp_daily_operations_snapshot stored procedure.

    TiDB has no stored procedures, so there the same SELECT runs as a plain query.
    """
    if is_tidb(engine):
        sql = (SQL_DIR / "daily_operations_snapshot.sql").read_text(encoding="utf-8")
        return _tidy(read_sql(engine, sql, {"p_day": pd.Timestamp(day).date()}))
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("CALL sp_daily_operations_snapshot(%s)", (pd.Timestamp(day).date(),))
        columns = [c[0] for c in cur.description]
        rows = cur.fetchall()
        while cur.nextset():  # drain the status result CALL always sends,
            pass              # so the pooled connection is clean for the next query
        cur.close()
    finally:
        raw.close()
    return _tidy(pd.DataFrame(rows, columns=columns))
