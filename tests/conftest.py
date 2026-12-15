"""Shared fixtures.

`raw_frames` is a tiny hand-made copy of the Olist source files whose correct
results are known in advance:

  A  delivered on time, same state (SP->SP), 1 item, reviewed twice (latest = 5)
  B  delivered 3 days late, 2 items from SP and RJ sellers to an MG customer,
     seller handed over after the deadline, paid by card 100 + voucher 20.50
  C  canceled, no items, no payment
  D  status 'delivered' but no delivered date (data error)
  E  shipped, carrier date before purchase date (data error), still in progress
"""
from __future__ import annotations

import pandas as pd
import pytest
from sqlalchemy import text

from fulfilment.etl.transform import DATE_COLUMNS


def _frame(name: str, rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows).astype(str).replace({"None": None})
    for col in DATE_COLUMNS.get(name, []):
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def make_raw_frames() -> dict[str, pd.DataFrame]:
    orders = [
        dict(order_id="A", customer_id="c1", order_status="delivered",
             order_purchase_timestamp="2018-01-01 10:00:00", order_approved_at="2018-01-01 12:00:00",
             order_delivered_carrier_date="2018-01-02 12:00:00",
             order_delivered_customer_date="2018-01-05 12:00:00", order_estimated_delivery_date="2018-01-10"),
        dict(order_id="B", customer_id="c2", order_status="delivered",
             order_purchase_timestamp="2018-01-03 09:00:00", order_approved_at="2018-01-03 09:30:00",
             order_delivered_carrier_date="2018-01-09 09:30:00",
             order_delivered_customer_date="2018-01-18 15:00:00", order_estimated_delivery_date="2018-01-15"),
        dict(order_id="C", customer_id="c3", order_status="canceled",
             order_purchase_timestamp="2018-01-04 08:00:00", order_approved_at=None,
             order_delivered_carrier_date=None, order_delivered_customer_date=None,
             order_estimated_delivery_date="2018-01-20"),
        dict(order_id="D", customer_id="c4", order_status="delivered",
             order_purchase_timestamp="2018-01-05 08:00:00", order_approved_at="2018-01-05 09:00:00",
             order_delivered_carrier_date="2018-01-06 09:00:00", order_delivered_customer_date=None,
             order_estimated_delivery_date="2018-01-25"),
        dict(order_id="E", customer_id="c5", order_status="shipped",
             order_purchase_timestamp="2018-01-06 08:00:00", order_approved_at="2018-01-06 09:00:00",
             order_delivered_carrier_date="2018-01-05 09:00:00", order_delivered_customer_date=None,
             order_estimated_delivery_date="2018-01-30"),
    ]
    customers = [
        dict(customer_id=c, customer_unique_id=f"u{c}", customer_zip_code_prefix=z,
             customer_city=city, customer_state=st)
        for c, z, city, st in [("c1", "1001", "sao paulo", "SP"), ("c2", "30100", "belo horizonte", "MG"),
                               ("c3", "20000", "rio de janeiro", "RJ"), ("c4", "80000", "curitiba", "PR"),
                               ("c5", "69000", "manaus", "AM")]
    ]
    sellers = [
        dict(seller_id="s1", seller_zip_code_prefix="1300", seller_city="campinas", seller_state="SP"),
        dict(seller_id="s2", seller_zip_code_prefix="22000", seller_city="rio de janeiro", seller_state="RJ"),
    ]
    products = [
        dict(product_id="p1", product_category_name="beleza_saude", product_name_lenght="40",
             product_description_lenght="300", product_photos_qty="2", product_weight_g="500",
             product_length_cm="10", product_height_cm="10", product_width_cm="10"),
        dict(product_id="p2", product_category_name=None, product_name_lenght=None,
             product_description_lenght=None, product_photos_qty=None, product_weight_g="1000",
             product_length_cm="20", product_height_cm="5", product_width_cm="10"),
        dict(product_id="p3", product_category_name="pc_gamer", product_name_lenght="30",
             product_description_lenght="100", product_photos_qty="1", product_weight_g="200",
             product_length_cm="5", product_height_cm="5", product_width_cm="5"),
    ]
    items = [
        dict(order_id="A", order_item_id="1", product_id="p1", seller_id="s1",
             shipping_limit_date="2018-01-04 12:00:00", price="50.00", freight_value="10.00"),
        dict(order_id="B", order_item_id="1", product_id="p2", seller_id="s1",
             shipping_limit_date="2018-01-06 09:30:00", price="30.00", freight_value="5.25"),
        dict(order_id="B", order_item_id="2", product_id="p3", seller_id="s2",
             shipping_limit_date="2018-01-07 09:30:00", price="70.00", freight_value="15.25"),
        dict(order_id="D", order_item_id="1", product_id="p1", seller_id="s1",
             shipping_limit_date="2018-01-08 09:00:00", price="20.00", freight_value="5.00"),
        dict(order_id="E", order_item_id="1", product_id="p1", seller_id="s1",
             shipping_limit_date="2018-01-09 09:00:00", price="40.00", freight_value="8.00"),
    ]
    payments = [
        dict(order_id="A", payment_sequential="1", payment_type="boleto", payment_installments="1", payment_value="60.00"),
        dict(order_id="B", payment_sequential="1", payment_type="credit_card", payment_installments="3", payment_value="100.00"),
        dict(order_id="B", payment_sequential="2", payment_type="voucher", payment_installments="1", payment_value="20.50"),
        dict(order_id="D", payment_sequential="1", payment_type="credit_card", payment_installments="1", payment_value="25.00"),
        dict(order_id="E", payment_sequential="1", payment_type="debit_card", payment_installments="1", payment_value="48.00"),
    ]
    reviews = [
        dict(review_id="r1", order_id="A", review_score="3", review_comment_title=None,
             review_comment_message=None, review_creation_date="2018-01-06 00:00:00",
             review_answer_timestamp="2018-01-06 10:00:00"),
        dict(review_id="r2", order_id="A", review_score="5", review_comment_title=None,
             review_comment_message="Great, fast delivery", review_creation_date="2018-01-07 00:00:00",
             review_answer_timestamp="2018-01-07 10:00:00"),
        dict(review_id="r3", order_id="B", review_score="1", review_comment_title=None,
             review_comment_message="   ", review_creation_date="2018-01-19 00:00:00",
             review_answer_timestamp="2018-01-19 08:00:00"),
    ]
    translation = [dict(product_category_name="beleza_saude", product_category_name_english="health_beauty")]
    return {
        "orders": _frame("orders", orders), "customers": _frame("customers", customers),
        "sellers": _frame("sellers", sellers), "products": _frame("products", products),
        "items": _frame("items", items), "payments": _frame("payments", payments),
        "reviews": _frame("reviews", reviews), "translation": _frame("translation", translation),
    }


@pytest.fixture
def raw_frames() -> dict[str, pd.DataFrame]:
    return make_raw_frames()


@pytest.fixture(scope="session")
def test_engine():
    """Engine for the MySQL test database; skips the test if MySQL is unavailable."""
    try:
        from fulfilment.db import get_engine
        engine = get_engine(test=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # no .env, server stopped, CI without MySQL...
        pytest.skip(f"MySQL test database not available: {exc}")
    return engine
