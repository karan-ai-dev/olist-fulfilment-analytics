"""Integration test: run the real pipeline on a slice of the Olist data
against the MySQL test database (skipped when MySQL or the data is missing)."""
import json

import pandas as pd
import pytest
from sqlalchemy import text

from fulfilment.config import RAW_DIR
from fulfilment.db import read_sql
from fulfilment.etl import pipeline
from fulfilment.etl.transform import RAW_FILES

N_ORDERS = 1500


@pytest.fixture(scope="module")
def sample_dir(tmp_path_factory):
    if not all((RAW_DIR / f).exists() for f in RAW_FILES.values()):
        pytest.skip("Olist CSVs not downloaded (see README)")
    out = tmp_path_factory.mktemp("raw")
    orders = pd.read_csv(RAW_DIR / RAW_FILES["orders"], dtype=str).head(N_ORDERS)
    ids = set(orders["order_id"])
    keep = {"orders": orders}
    for name in ("items", "payments", "reviews"):
        df = pd.read_csv(RAW_DIR / RAW_FILES[name], dtype=str)
        keep[name] = df[df["order_id"].isin(ids)]
    customers = pd.read_csv(RAW_DIR / RAW_FILES["customers"], dtype=str)
    keep["customers"] = customers[customers["customer_id"].isin(orders["customer_id"])]
    for name in ("sellers", "products", "translation"):
        keep[name] = pd.read_csv(RAW_DIR / RAW_FILES[name], dtype=str)
    for name, df in keep.items():
        df.to_csv(out / RAW_FILES[name], index=False)
    return out


@pytest.fixture(scope="module")
def loaded(test_engine, sample_dir):
    return pipeline.run(test_engine, sample_dir)


def test_row_counts_match_source(loaded, test_engine):
    assert loaded.rows_loaded["fact_orders"] == N_ORDERS
    for table, n in loaded.rows_loaded.items():
        assert read_sql(test_engine, f"SELECT COUNT(*) AS n FROM {table}")["n"][0] == n


def test_run_is_logged(loaded, test_engine):
    run = read_sql(test_engine, "SELECT * FROM etl_run_log WHERE run_id = :id", {"id": loaded.run_id}).iloc[0]
    assert run["status"] == "SUCCESS"
    assert json.loads(run["rows_loaded"])["fact_orders"] == N_ORDERS
    n_issues = read_sql(test_engine, "SELECT COUNT(*) AS n FROM data_quality_issues WHERE run_id = :id",
                        {"id": loaded.run_id})["n"][0]
    assert n_issues == len(loaded.issues) > 0


def test_referential_integrity(loaded, test_engine):
    orphans = read_sql(test_engine, """
        SELECT COUNT(*) AS n FROM fact_order_items i
        LEFT JOIN fact_orders o ON o.order_id = i.order_id WHERE o.order_id IS NULL""")["n"][0]
    assert orphans == 0


def test_rerun_replaces_data_instead_of_duplicating(loaded, test_engine, sample_dir):
    again = pipeline.run(test_engine, sample_dir)
    assert again.run_id > loaded.run_id
    assert read_sql(test_engine, "SELECT COUNT(*) AS n FROM fact_orders")["n"][0] == N_ORDERS


def test_failed_run_is_recorded_and_raises(test_engine, tmp_path):
    with pytest.raises(FileNotFoundError):
        pipeline.run(test_engine, tmp_path)  # empty folder: no CSVs
    last = read_sql(test_engine, "SELECT status, message FROM etl_run_log ORDER BY run_id DESC LIMIT 1").iloc[0]
    assert last["status"] == "FAILED" and "Missing source files" in last["message"]
