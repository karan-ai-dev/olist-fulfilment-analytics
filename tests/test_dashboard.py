"""Render every dashboard page headlessly against the loaded database
(skipped if MySQL is not running or the ETL has not been run)."""
import pytest

from fulfilment.config import PROJECT_ROOT
from fulfilment.db import get_engine, read_sql

PAGES = ["overview", "delays", "geography", "sellers", "categories", "order_lookup",
         "exceptions", "data_quality"]


@pytest.fixture(scope="module")
def app():
    try:
        n = read_sql(get_engine(), "SELECT COUNT(*) AS n FROM fact_orders")["n"][0]
    except Exception as exc:
        pytest.skip(f"database not available: {exc}")
    if n == 0:
        pytest.skip("database is empty; run the ETL first")
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(PROJECT_ROOT / "dashboard" / "app.py"), default_timeout=120)
    at.run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_errors(app, page):
    app.switch_page(f"views/{page}.py").run()
    assert not app.exception, [e.message for e in app.exception]
    assert not app.error, [e.value for e in app.error]
    assert app.title, f"{page} rendered no title"


def test_overview_numbers_and_findings(app):
    app.switch_page("views/overview.py").run()
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["Orders"].replace(",", "").isdigit()
    assert metrics["Delivered on time"].endswith("%")
    findings = [m.value for m in app.markdown if m.value.startswith("- **")]
    # Full Olist data gives 5 findings; the 5-order CI database gives fewer.
    full_data = read_sql(get_engine(), "SELECT COUNT(*) AS n FROM fact_orders")["n"][0] > 1000
    assert len(findings) >= (4 if full_data else 1)


def test_order_lookup_finds_an_order(app):
    order_id = read_sql(get_engine(), "SELECT order_id FROM fact_orders WHERE delivery_outcome='LATE' LIMIT 1")["order_id"][0]
    app.switch_page("views/order_lookup.py").run()
    app.text_input(key="order_id").set_value(order_id).run()
    assert not app.exception
    assert any(m.label == "Outcome" and m.value == "Late" for m in app.metric)
    app.text_input(key="order_id").set_value("does-not-exist").run()
    assert any("No order with id" in e.value for e in app.error)
