import streamlit as st

from dashboard.common import sql

st.title("Data quality")
st.caption("Every ETL run is logged, with what each data-quality check found and what was done about it.")

issues = sql("""SELECT q.severity, q.source_table, q.check_name, q.rows_affected, q.action_taken, q.sample_ids
                FROM data_quality_issues q
                WHERE q.run_id = (SELECT MAX(run_id) FROM etl_run_log WHERE status = 'SUCCESS')
                ORDER BY FIELD(q.severity, 'ERROR', 'WARNING', 'INFO'), q.rows_affected DESC""")
c = st.columns(3)
for col, sev, icon in zip(c, ["ERROR", "WARNING", "INFO"], [":material/error:", ":material/warning:", ":material/info:"]):
    d = issues[issues["severity"] == sev]
    col.metric(f"{sev.title()} checks", f"{len(d)}", help=f"{int(d['rows_affected'].sum()):,} rows affected")
st.dataframe(issues, hide_index=True, width="stretch")

st.subheader("ETL run history")
runs = sql("""SELECT run_id, started_at, finished_at, status,
                     TIMESTAMPDIFF(SECOND, started_at, finished_at) AS seconds,
                     issues_found, message
              FROM etl_run_log ORDER BY run_id DESC LIMIT 20""")
st.dataframe(runs, hide_index=True, width="stretch")
