import streamlit as st

from dashboard.common import data_table, header, q
from fulfilment import charts

header("Geography & shipping lanes", "Which regions and routes are hardest to serve on time?")

states = q("state_performance")
metric = st.segmented_control("Colour the map by", ["Late %", "Avg delivery days", "Avg review"],
                              default="Late %")
column = {"Late %": "late_pct", "Avg delivery days": "avg_delivery_days",
          "Avg review": "avg_review"}.get(metric or "Late %")
st.plotly_chart(charts.state_map(states, column, metric or "Late %"), width="stretch")
data_table(states, "state_performance", "View state data")

st.subheader("Shipping lanes")
c1, c2 = st.columns(2)
min_orders = c1.slider("Minimum deliveries per lane", 50, 2000, 300, step=50)
top_n = c2.slider("Lanes to show", 5, 30, 15)
lanes = q("route_performance", min_orders=min_orders, top_n=top_n)
if lanes.empty:
    st.info("No lane has that many deliveries in the selected period.")
else:
    st.plotly_chart(charts.lane_late(lanes), width="stretch")
    data_table(lanes, "route_performance", "View lane data")
