import streamlit as st

from dashboard.common import data_table, header, q
from fulfilment import charts

header("Delay analysis", "Where does time go, why are orders late, and how do customers react?")

stages = q("delay_stage_breakdown")
causes = q("delay_root_cause")
left, right = st.columns(2)
left.plotly_chart(charts.stage_breakdown(stages), width="stretch")
right.plotly_chart(charts.root_cause(causes), width="stretch")
st.caption("Root cause rules: the seller handed over after the agreed shipping deadline → seller; "
           "payment approval over 2 days → approval; otherwise the delay happened in carrier transit.")
data_table(stages, "delay_stage_breakdown", "View stage data")
data_table(causes, "delay_root_cause", "View root-cause data")

st.subheader("Impact on customer reviews")
reviews = q("review_impact")
left, right = st.columns(2)
left.plotly_chart(charts.review_one_star(reviews), width="stretch")
right.plotly_chart(charts.review_average(reviews), width="stretch")
data_table(reviews, "review_impact")

st.subheader("Day-of-week pattern")
week = q("weekday_pattern")
st.plotly_chart(charts.weekday_late(week), width="stretch")
data_table(week, "weekday_pattern")
