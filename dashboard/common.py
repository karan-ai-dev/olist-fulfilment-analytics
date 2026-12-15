"""Shared helpers for dashboard pages: database access, filters, tables."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from fulfilment import analytics
from fulfilment.db import get_engine, read_sql

DATA_MIN, DATA_MAX = date(2016, 9, 1), date(2018, 10, 31)


@st.cache_resource(show_spinner=False)
def engine():
    return get_engine()


def require_database() -> None:
    try:
        n = read_sql(engine(), "SELECT COUNT(*) AS n FROM fact_orders")["n"][0]
    except Exception as exc:  # server stopped, no .env, ETL never run
        st.error("Cannot read the database. Start MySQL with "
                 "`powershell -ExecutionPolicy Bypass -File scripts\\start_mysql.ps1`, "
                 "then load the data with `python -m fulfilment etl`.")
        st.caption(f"Details: {type(exc).__name__}: {exc}")
        st.stop()
    if n == 0:
        st.warning("The database is empty. Run `python -m fulfilment etl` to load the Olist data.")
        st.stop()


def sidebar_filters() -> None:
    with st.sidebar:
        st.markdown("**Purchase date**")
        picked = st.date_input("Orders placed between", value=(analytics.DEFAULT_START, analytics.DEFAULT_END),
                               min_value=DATA_MIN, max_value=DATA_MAX, format="YYYY-MM-DD",
                               label_visibility="collapsed")
        start, end = (picked if isinstance(picked, (list, tuple)) and len(picked) == 2
                      else (analytics.DEFAULT_START, analytics.DEFAULT_END))
        st.session_state["period"] = (start, end)
        st.caption("Default: Jan 2017 – Aug 2018, the complete months in the dataset.")
        st.divider()
        st.caption("Data: Olist Brazilian E-Commerce public dataset (CC BY-NC-SA 4.0), "
                   "~100k orders 2016–2018.")


def period() -> tuple[date, date]:
    return st.session_state.get("period", (analytics.DEFAULT_START, analytics.DEFAULT_END))


@st.cache_data(ttl=600, show_spinner=False)
def query(name: str, start: date, end: date, **params) -> pd.DataFrame:
    return analytics.run(engine(), name, start, end, **params)


@st.cache_data(ttl=600, show_spinner=False)
def sql(text: str, **params) -> pd.DataFrame:
    return read_sql(engine(), text, params)


def q(name: str, **params) -> pd.DataFrame:
    start, end = period()
    return query(name, start, end, **params)


def data_table(df: pd.DataFrame, file_name: str, label: str = "View data") -> None:
    """The table view behind a chart, with CSV download."""
    with st.expander(label):
        st.dataframe(df, hide_index=True, width="stretch")
        st.download_button("Download CSV", df.to_csv(index=False).encode("utf-8"),
                           file_name=f"{file_name}.csv", mime="text/csv", key=f"dl_{file_name}")


def header(title: str, question: str, show_period: bool = True) -> None:
    start, end = period()
    st.title(title)
    st.caption(f"{question} · Orders placed {start:%d %b %Y} – {end:%d %b %Y}" if show_period else question)
