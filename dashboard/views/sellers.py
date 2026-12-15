import streamlit as st

from dashboard.common import data_table, header, q
from fulfilment import charts

header("Seller scorecard", "Which sellers cause delays, and who needs attention?")

min_orders = st.slider("Only sellers with at least this many delivered orders", 10, 500, 50, step=10)
sellers = q("seller_scorecard", min_orders=min_orders)
if sellers.empty:
    st.info("No seller has that many delivered orders in the selected period.")
    st.stop()

counts = sellers["tier"].value_counts()
c = st.columns(4)
for col, tier in zip(c, charts.TIER_COLOURS):
    col.metric(tier, f"{counts.get(tier, 0):,} sellers")
st.caption("Tiers are quartiles of sellers ranked by late rate, then missed hand-over deadlines, then reviews.")

st.plotly_chart(charts.seller_scatter(sellers), width="stretch")

tiers = st.multiselect("Show tiers", list(charts.TIER_COLOURS), default=["D - Action needed"])
table = sellers[sellers["tier"].isin(tiers)] if tiers else sellers
st.dataframe(table, hide_index=True, width="stretch",
             column_config={"late_pct": st.column_config.ProgressColumn("Late %", min_value=0, max_value=100,
                                                                         format="%.1f%%"),
                            "revenue": st.column_config.NumberColumn("Revenue", format="R$ %.0f")})
st.download_button("Download scorecard CSV", sellers.to_csv(index=False).encode("utf-8"),
                   "seller_scorecard.csv", "text/csv")
