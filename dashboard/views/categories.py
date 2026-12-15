import streamlit as st

from dashboard.common import data_table, header, q
from fulfilment import charts

header("Product categories", "Which categories matter most, and how reliably do they arrive?")

cats = q("category_performance", min_orders=100)
if cats.empty:
    st.info("No category has enough orders in the selected period.")
    st.stop()
top = st.slider("Categories to show", 5, min(25, len(cats)), min(12, len(cats)))
left, right = st.columns(2)
left.plotly_chart(charts.category_revenue(cats, top), width="stretch")
right.plotly_chart(charts.category_late(cats, top), width="stretch")
data_table(cats, "category_performance")
