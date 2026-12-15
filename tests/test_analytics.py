"""Check every SQL analysis against the hand-made orders in conftest.py,
whose correct answers are known (MySQL test database)."""
import pytest

from fulfilment import analytics
from fulfilment.db import create_schema
from fulfilment.etl.pipeline import load_tables
from fulfilment.etl.transform import build_star
from tests.conftest import make_raw_frames

START, END = "2018-01-01", "2018-01-31"


@pytest.fixture(scope="module")
def engine(test_engine):
    create_schema(test_engine)
    tables, _ = build_star(make_raw_frames())
    with test_engine.begin() as conn:
        load_tables(conn, tables)
    return test_engine


def q(engine, name, **params):
    return analytics.run(engine, name, START, END, **params)


def test_kpi_summary(engine):
    k = q(engine, "kpi_summary").iloc[0]
    assert k["orders"] == 5
    assert k["delivered"] == 2                      # A on time, B late
    assert k["on_time_pct"] == 50.0
    assert k["avg_days_late"] == 3.0
    assert k["avg_review"] == 3.0                    # A=5, B=1
    assert k["gmv"] == 60 + 120.5 + 25 + 48         # everything except canceled C
    assert k["cancel_pct"] == 20.0


def test_date_filter(engine):
    assert q(engine, "kpi_summary").iloc[0]["orders"] == 5
    only_first = analytics.run(engine, "kpi_summary", "2018-01-01", "2018-01-01").iloc[0]
    assert only_first["orders"] == 1
    with pytest.raises(ValueError):
        analytics.run(engine, "kpi_summary", "2018-02-01", "2018-01-01")


def test_monthly_trend(engine):
    m = q(engine, "monthly_trend")
    assert m["period_month"].tolist() == ["2018-01"]
    row = m.iloc[0]
    assert (row["orders"], row["delivered"], row["late"], row["late_pct"]) == (5, 2, 1, 50.0)


def test_state_performance(engine):
    s = q(engine, "state_performance").set_index("state")
    assert s.loc["MG", "late_pct"] == 100.0 and s.loc["MG", "late_rank"] == 1
    assert s.loc["SP", "late_pct"] == 0.0
    assert s.loc["AM", "region"] == "North"


def test_route_performance(engine):
    r = q(engine, "route_performance", min_orders=1, top_n=10).set_index("lane")
    assert r.loc["RJ -> MG", "late_pct"] == 100.0   # B's primary (highest-price) seller is s2 in RJ
    assert r.loc["SP -> SP", "late_pct"] == 0.0


def test_seller_scorecard(engine):
    s = q(engine, "seller_scorecard", min_orders=1).set_index("seller_id")
    assert s.loc["s2", "late_pct"] == 100.0 and s.loc["s2", "delay_rank"] == 1
    assert s.loc["s1", "orders"] == 4               # A, B, D, E
    assert s.loc["s1", "missed_deadline_pct"] == 25.0   # only B of A, B, D, E
    assert set(s["tier"]) <= {"A - Excellent", "B - Good", "C - Watch", "D - Action needed"}


def test_delay_analysis(engine):
    stages = q(engine, "delay_stage_breakdown").set_index("delivery_outcome")
    assert stages.loc["ON_TIME", "carrier_transit_days"] == 3.0
    assert stages.loc["LATE", "seller_handling_days"] == 6.0
    cause = q(engine, "delay_root_cause")
    assert cause.to_dict("records")[0]["root_cause"] == "Seller missed hand-over deadline"
    assert cause["late_orders"].sum() == 1 and cause["share_pct"].sum() == 100.0


def test_review_impact(engine):
    r = q(engine, "review_impact").set_index("delivery_timing")
    assert r.loc["2. 1-9 days early", "avg_review"] == 5.0
    assert r.loc["4. 1-3 days late", "one_star_pct"] == 100.0


def test_open_orders_at_risk(engine):
    risk = q(engine, "open_orders_at_risk", as_of="2018-02-01")
    assert risk["order_id"].tolist() == ["E"]       # in progress and past its 01-30 promise
    assert risk.iloc[0]["days_past_promise"] == 2
    assert q(engine, "open_orders_at_risk", as_of="2018-01-05").empty


def test_repeat_purchase(engine):
    r = q(engine, "repeat_purchase_by_experience").set_index("first_order_outcome")
    assert r.loc["ON_TIME", "customers"] == 1 and r.loc["LATE", "repeat_rate_pct"] == 0.0


def test_stored_procedure(engine):
    snap = analytics.daily_snapshot(engine, "2018-01-18").iloc[0]
    assert (snap["delivered"], snap["delivered_late"]) == (1, 1)
    assert snap["open_past_promise"] == 0


def test_every_query_runs(engine):
    for name in analytics.QUERY_DEFAULTS:
        analytics.run(engine, name, START, END)


def test_bad_query_arguments(engine):
    with pytest.raises(KeyError):
        analytics.run(engine, "no_such_query")
    with pytest.raises(TypeError):
        analytics.run(engine, "kpi_summary", min_orders=5)
