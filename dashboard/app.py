"""Streamlit dashboard:  streamlit run dashboard/app.py   (or: python -m fulfilment dashboard)"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from dashboard import common  # noqa: E402

st.set_page_config(page_title="Olist Fulfilment Analytics", page_icon=":material/local_shipping:",
                   layout="wide")

pages = [
    st.Page("views/overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page("views/delays.py", title="Delay analysis", icon=":material/schedule:"),
    st.Page("views/geography.py", title="Geography & lanes", icon=":material/map:"),
    st.Page("views/sellers.py", title="Seller scorecard", icon=":material/storefront:"),
    st.Page("views/categories.py", title="Categories", icon=":material/category:"),
    st.Page("views/order_lookup.py", title="Order lookup", icon=":material/search:"),
    st.Page("views/exceptions.py", title="Exceptions & daily ops", icon=":material/warning:"),
    st.Page("views/data_quality.py", title="Data quality", icon=":material/fact_check:"),
]
nav = st.navigation(pages)
common.require_database()
common.sidebar_filters()
nav.run()
