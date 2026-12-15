"""ETL pipeline: extract CSVs -> transform -> load into MySQL, with an audit trail.

Every run is recorded in `etl_run_log`, and every data-quality finding in
`data_quality_issues`, so the history of loads can be queried later.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from ..config import LOG_DIR, RAW_DIR
from ..db import create_schema
from .transform import Issue, build_star, load_raw

LOAD_ORDER = ["dim_date", "dim_customer", "dim_seller", "dim_product",
              "fact_orders", "fact_order_items", "fact_payments"]

log = logging.getLogger("fulfilment.etl")


@dataclass
class RunResult:
    run_id: int
    rows_loaded: dict[str, int]
    issues: list[Issue]
    seconds: float


def setup_logging(to_file: bool = True) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if to_file:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(LOG_DIR / "etl.log", encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True,
                        format="%(asctime)s %(levelname)-7s %(message)s")
    logging.getLogger("mysql.connector").setLevel(logging.WARNING)


def _for_sql(df: pd.DataFrame) -> pd.DataFrame:
    """Turn pandas missing values (NaN, NaT, pd.NA) into None for the driver."""
    out = df.astype(object)
    return out.where(pd.notna(out), None)


def load_tables(conn, tables: dict[str, pd.DataFrame], chunksize: int = 5000) -> dict[str, int]:
    counts = {}
    for name in LOAD_ORDER:
        df = _for_sql(tables[name])
        df.to_sql(name, conn, if_exists="append", index=False, chunksize=chunksize)
        counts[name] = len(df)
        log.info("loaded %-17s %8d rows", name, len(df))
    return counts


def run(engine: Engine, raw_dir: str | Path = RAW_DIR) -> RunResult:
    started = time.perf_counter()
    log.info("ETL started (source: %s)", raw_dir)
    create_schema(engine)
    with engine.begin() as conn:
        run_id = conn.execute(
            text("INSERT INTO etl_run_log (started_at, status) VALUES (:t, 'RUNNING')"),
            {"t": datetime.now()},
        ).lastrowid
    try:
        raw = load_raw(raw_dir)
        log.info("extracted %d source files", len(raw))
        tables, issues = build_star(raw)
        log.info("transformed: %d data-quality checks flagged rows", len(issues))
        for i in issues:
            log.log(logging.WARNING if i.severity == "ERROR" else logging.INFO,
                    "  [%s] %s.%s: %d rows -> %s", i.severity, i.table, i.check, i.rows, i.action)
        with engine.begin() as conn:  # one transaction: all tables load, or none
            counts = load_tables(conn, tables)
            if issues:
                conn.execute(
                    text("""INSERT INTO data_quality_issues
                            (run_id, check_name, source_table, severity, rows_affected, action_taken, sample_ids)
                            VALUES (:run_id, :check, :tbl, :sev, :rows, :action, :sample)"""),
                    [{"run_id": run_id, "check": i.check, "tbl": i.table, "sev": i.severity,
                      "rows": i.rows, "action": i.action, "sample": ", ".join(i.sample)[:300]}
                     for i in issues],
                )
            conn.execute(
                text("""UPDATE etl_run_log SET finished_at = :t, status = 'SUCCESS',
                        rows_loaded = :rows, issues_found = :n WHERE run_id = :id"""),
                {"t": datetime.now(), "rows": json.dumps(counts), "n": len(issues), "id": run_id},
            )
    except Exception as exc:
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE etl_run_log SET finished_at = :t, status = 'FAILED', message = :m
                        WHERE run_id = :id"""),
                {"t": datetime.now(), "m": f"{type(exc).__name__}: {exc}"[:500], "id": run_id},
            )
        log.exception("ETL run %s failed", run_id)
        raise
    seconds = time.perf_counter() - started
    log.info("ETL run %s finished in %.1fs", run_id, seconds)
    return RunResult(run_id, counts, issues, seconds)
