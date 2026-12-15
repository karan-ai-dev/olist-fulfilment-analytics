import streamlit as st

from dashboard.common import data_table, header, q
from fulfilment import charts, insights

header("Fulfilment overview", "How reliably are orders delivered, and what does lateness cost?")

k = q("kpi_summary").iloc[0]
if not k["orders"]:
    st.info("No orders in the selected period.")
    st.stop()

c = st.columns(6)
c[0].metric("Orders", f"{int(k['orders']):,}")
c[1].metric("Delivered on time", f"{k['on_time_pct']:.1f}%")
c[2].metric("Avg delivery time", f"{k['avg_delivery_days']:.1f} days",
            help=f"Customers were promised {k['avg_promised_days']:.0f} days on average.")
c[3].metric("Avg delay when late", f"{k['avg_days_late']:.1f} days")
c[4].metric("Avg review", f"{k['avg_review']:.2f} / 5")
c[5].metric("Sales (GMV)", f"R$ {k['gmv'] / 1e6:.1f}M",
            help=f"R$ {k['gmv']:,.2f}: items + freight, excluding cancelled orders.")

trend = q("monthly_trend")
left, right = st.columns(2)
left.plotly_chart(charts.monthly_orders(trend), width="stretch")
right.plotly_chart(charts.monthly_late_rate(trend), width="stretch")
data_table(trend, "monthly_trend")

st.subheader("Key findings")
names = ["kpi_summary", "delay_stage_breakdown", "delay_root_cause", "review_impact",
         "repeat_purchase_by_experience", "state_performance"]
for finding in insights.key_findings({n: q(n) for n in names}):
    st.markdown(f"- {finding}")
