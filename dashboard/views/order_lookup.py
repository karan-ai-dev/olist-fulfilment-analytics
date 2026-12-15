import pandas as pd
import streamlit as st

from dashboard.common import engine, header, sql
from fulfilment.db import read_sql
from fulfilment import charts

header("Order lookup", "Follow a single order through every fulfilment step")

if "order_id" not in st.session_state:
    st.session_state["order_id"] = ""
c1, c2, c3 = st.columns([3, 1, 1])
c1.text_input("Order id (32 characters)", key="order_id", placeholder="e.g. 47770eb9100c2d0c44946d9cf07ec65d")


def pick_random(outcome: str) -> None:
    # not cached: every click should give a different order
    st.session_state["order_id"] = read_sql(
        engine(), "SELECT order_id FROM fact_orders WHERE delivery_outcome = :o ORDER BY RAND() LIMIT 1",
        {"o": outcome})["order_id"][0]


c2.button("Random late order", width="stretch", on_click=pick_random, args=("LATE",))
c3.button("Random on-time order", width="stretch", on_click=pick_random, args=("ON_TIME",))

order_id = st.session_state["order_id"].strip()
if not order_id:
    st.info("Enter an order id, or pick a random order.")
    st.stop()

found = sql("SELECT * FROM v_order_delivery WHERE order_id = :id", id=order_id)
if found.empty:
    st.error(f"No order with id {order_id!r}.")
    st.stop()
o = found.iloc[0]

outcome = {"ON_TIME": "On time", "LATE": "Late", "IN_PROGRESS": "In progress",
           "NOT_DELIVERED": "Not delivered", "DATA_ERROR": "Data error"}[o["delivery_outcome"]]
c = st.columns(5)
c[0].metric("Outcome", outcome)
c[1].metric("Delivery time", "–" if pd.isna(o["total_delivery_days"]) else f"{o['total_delivery_days']:.1f} days")
if pd.isna(o["delay_days"]):
    vs_promise = "–"
elif o["delay_days"] > 0:
    vs_promise = f"{int(o['delay_days'])} days late"
else:
    vs_promise = f"{-int(o['delay_days'])} days early"
c[2].metric("Versus promise", vs_promise)
c[3].metric("Order value", f"R$ {o['items_value'] + o['freight_value']:,.2f}")
c[4].metric("Review", "–" if pd.isna(o["review_score"]) else f"{int(o['review_score'])} / 5")

st.plotly_chart(charts.order_timeline(o), width="stretch")
if not pd.isna(o["dq_flags"]):
    st.warning(f"Data-quality flags on this order: {o['dq_flags']}")

left, right = st.columns(2)
with left:
    st.markdown("**Route**")
    st.write(f"Seller in {str(o['seller_city']).title()} ({o['seller_state']}) → customer in "
             f"{str(o['customer_city']).title()} ({o['customer_state']}), {o['customer_region']} region")
    st.write(f"Status: `{o['order_status']}` · Paid by {o['payment_type']} · Category: {o['category']}")
with right:
    st.markdown("**Items**")
    items = sql("""SELECT i.order_item_id AS item, p.category, s.seller_id, s.state AS seller_state,
                          i.price, i.freight_value, i.shipping_limit_ts AS hand_over_deadline
                   FROM fact_order_items i
                   JOIN dim_product p ON p.product_key = i.product_key
                   JOIN dim_seller s  ON s.seller_key  = i.seller_key
                   WHERE i.order_id = :id ORDER BY i.order_item_id""", id=order_id)
    st.dataframe(items, hide_index=True, width="stretch")
