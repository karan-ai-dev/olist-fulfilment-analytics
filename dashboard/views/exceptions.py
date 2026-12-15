from datetime import date

import streamlit as st

from dashboard.common import engine, header, query
from fulfilment import analytics

header("Exceptions & daily operations", "Which open orders need action today?", show_period=False)
st.caption("The dataset ends in Oct 2018, so 'today' is a date you pick within it. "
           "This page ignores the purchase-date filter: it lists every order still open on that day.")

as_of = st.date_input("As of", value=date(2018, 8, 31), min_value=date(2016, 10, 1),
                      max_value=date(2018, 10, 31), format="YYYY-MM-DD")

snap = analytics.daily_snapshot(engine(), as_of).iloc[0]
c = st.columns(6)
c[0].metric("Orders placed", f"{snap['orders_placed']:,}")
c[1].metric("Handed to carrier", f"{snap['handed_to_carrier']:,}")
c[2].metric("Delivered", f"{snap['delivered']:,}")
c[3].metric("Delivered late", f"{snap['delivered_late']:,}")
c[4].metric("Open & past promise", f"{snap['open_past_promise']:,}")
c[5].metric("Seller past deadline", f"{snap['awaiting_seller_past_deadline']:,}")
st.caption("From the `sp_daily_operations_snapshot` stored procedure: activity on that day, and the backlog "
           "as it stood at the end of it.")

st.subheader("Open orders at risk")
risk = query("open_orders_at_risk", analytics.DEFAULT_START, analytics.DEFAULT_END, as_of=as_of)
if risk.empty:
    st.success("No open orders past their promise or hand-over deadline.")
    st.stop()
stages = risk["stage"].value_counts()
cols = st.columns(len(stages))
for col, (stage, n) in zip(cols, stages.items()):
    col.metric(stage, f"{n:,}")
max_age = st.slider("Hide orders more than this many days past promise (stale records)", 7, 720, 90)
recent = risk[risk["days_past_promise"].fillna(0) <= max_age]
st.dataframe(recent, hide_index=True, width="stretch")
st.download_button("Download exception list", recent.to_csv(index=False).encode("utf-8"),
                   f"exceptions_{as_of}.csv", "text/csv")
