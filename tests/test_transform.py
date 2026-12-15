"""Unit tests for the transformation rules (no database needed)."""
import pandas as pd
import pytest

from fulfilment.etl.transform import REGIONS, build_dim_date, build_star


@pytest.fixture
def star(raw_frames):
    tables, issues = build_star(raw_frames)
    orders = tables["fact_orders"].set_index("order_id")
    return tables, {i.check: i for i in issues}, orders


def test_table_sizes(star):
    tables, _, _ = star
    assert {k: len(v) for k, v in tables.items() if k != "dim_date"} == {
        "dim_customer": 5, "dim_seller": 2, "dim_product": 3,
        "fact_orders": 5, "fact_order_items": 5, "fact_payments": 5,
    }


def test_delivery_outcomes(star):
    _, _, o = star
    assert o["delivery_outcome"].to_dict() == {
        "A": "ON_TIME", "B": "LATE", "C": "NOT_DELIVERED", "D": "DATA_ERROR", "E": "IN_PROGRESS"}
    assert o.loc["A", "delay_days"] == -5
    assert o.loc["B", "delay_days"] == 3
    assert o.loc["B", "is_late"] == 1 and o.loc["A", "is_late"] == 0
    assert pd.isna(o.loc["D", "delay_days"]) and pd.isna(o.loc["E", "is_late"])


def test_lead_time_breakdown(star):
    _, _, o = star
    a = o.loc["A"]
    assert a["approval_hours"] == 2.0
    assert a["seller_handling_days"] == 1.0
    assert a["carrier_transit_days"] == 3.0
    assert a["total_delivery_days"] == pytest.approx(4.08, abs=0.01)
    assert a["promised_days"] == 9
    # E's carrier date is before purchase, so the steps that use it are not calculated
    assert pd.isna(o.loc["E", "seller_handling_days"]) and pd.isna(o.loc["E", "carrier_transit_days"])
    assert o.loc["E", "approval_hours"] == 1.0


def test_order_rollups(star):
    _, _, o = star
    b = o.loc["B"]
    assert (b["item_count"], b["seller_count"]) == (2, 2)
    assert (b["items_value"], b["freight_value"], b["payment_value"]) == (100.0, 20.5, 120.5)
    assert b["payment_type"] == "credit_card"          # paid the larger share
    assert b["max_installments"] == 3
    assert b["is_cross_state"] == 1 and o.loc["A", "is_cross_state"] == 0
    assert b["seller_missed_deadline"] == 1 and o.loc["A", "seller_missed_deadline"] == 0
    # primary item = highest price: p3 sold by s2
    tables, _, _ = star
    seller_id = tables["dim_seller"].set_index("seller_key").loc[b["primary_seller_key"], "seller_id"]
    assert seller_id == "s2"


def test_canceled_order_without_items(star):
    _, issues, o = star
    c = o.loc["C"]
    assert (c["item_count"], c["items_value"]) == (0, 0.0)
    assert pd.isna(c["payment_value"]) and pd.isna(c["is_cross_state"])
    assert issues["no_items"].rows == 1 and issues["no_payment"].rows == 1


def test_reviews_keep_latest(star):
    _, issues, o = star
    assert o.loc["A", "review_score"] == 5 and o.loc["A", "has_review_comment"] == 1
    assert o.loc["B", "has_review_comment"] == 0         # whitespace-only comment
    assert pd.isna(o.loc["C", "review_score"])
    assert issues["multiple_reviews_per_order"].rows == 1


def test_data_quality_flags(star):
    _, issues, o = star
    assert o.loc["D", "dq_flags"] == "delivered_missing_date"
    assert "carrier_before_purchase" in o.loc["E", "dq_flags"]
    assert pd.isna(o.loc["A", "dq_flags"])
    assert issues["carrier_before_purchase"].severity == "ERROR"
    assert issues["carrier_before_purchase"].sample == ["E"]


def test_dimensions(star):
    tables, issues, _ = star
    cust = tables["dim_customer"].set_index("customer_id")
    assert cust.loc["c1", "zip_prefix"] == "01001"     # leading zero restored
    assert cust.loc["c2", "region"] == "Southeast" and cust.loc["c5", "region"] == "North"
    prod = tables["dim_product"].set_index("product_id")
    assert prod.loc["p1", "category"] == "health_beauty"
    assert prod.loc["p2", "category"] == "unknown"
    assert prod.loc["p3", "category"] == "pc_gamer"      # no translation: Portuguese kept
    assert prod.loc["p2", "volume_cm3"] == 1000
    assert issues["product_missing_category"].rows == 1
    assert issues["category_missing_translation"].rows == 1


def test_duplicates_are_removed_and_reported(raw_frames):
    raw = dict(raw_frames)
    raw["orders"] = pd.concat([raw["orders"], raw["orders"].iloc[[0]]], ignore_index=True)
    tables, issues = build_star(raw)
    assert len(tables["fact_orders"]) == 5
    assert any(i.check == "duplicate_key" and i.table == "orders" for i in issues)


def test_date_dimension():
    d = build_dim_date("2018-12-30", "2019-01-02").set_index("date_key")
    assert list(d.index) == [20181230, 20181231, 20190101, 20190102]
    assert d.loc[20181230, "is_weekend"] == 1 and d.loc[20181231, "day_of_week"] == 1
    assert d.loc[20190101, "period_month"] == "2019-01"


def test_all_27_states_have_a_region():
    assert len(REGIONS) == 27
    assert set(REGIONS.values()) == {"North", "Northeast", "Central-West", "Southeast", "South"}
