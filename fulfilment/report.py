"""Automated Excel operations report.

    python -m fulfilment report --start 2018-01-01 --end 2018-08-31 --as-of 2018-08-31

Writes output/fulfilment_report_<end>.xlsx: a summary sheet with KPIs and
key findings, one formatted sheet per analysis, the exception list of open
orders at risk, and the data-quality log of the latest ETL run.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule, DataBarRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy.engine import Engine

from . import analytics, insights
from .config import OUTPUT_DIR

HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color="191919")
NOTE_FONT = Font(italic=True, color="666666")
TIER_FILLS = {"A - Excellent": "CCE3FD", "B - Good": "9DC8F7", "C - Watch": "F8D3BF",
              "D - Action needed": "F47230"}

# sheet name -> (analysis name, extra parameters, note shown under the title)
SHEETS = [
    ("Monthly trend", "monthly_trend", {}, "Orders and late-delivery rate per month (by purchase month)."),
    ("Delay stages", "delay_stage_breakdown", {}, "Average days in each fulfilment stage, on-time vs late."),
    ("Delay causes", "delay_root_cause", {}, "Most likely cause of each late delivery."),
    ("Review impact", "review_impact", {}, "Review scores by how early/late the delivery was."),
    ("States", "state_performance", {}, "Delivery performance by customer state, worst first."),
    ("Lanes", "route_performance", {"min_orders": 300, "top_n": 30},
     "Seller state -> customer state lanes with 300+ deliveries, worst first."),
    ("Seller scorecard", "seller_scorecard", {"min_orders": 50},
     "Sellers with 50+ delivered orders. Tier D = action needed."),
    ("Categories", "category_performance", {"min_orders": 200}, "Categories with 200+ orders."),
    ("Repeat customers", "repeat_purchase_by_experience", {},
     "Share of customers who ordered again, by how their first order went."),
]
PCT_HINTS = ("_pct", "pct_")


def _style_table(ws: Worksheet, df: pd.DataFrame, header_row: int) -> None:
    for col_idx, name in enumerate(df.columns, start=1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        values = [str(name)] + [str(v) for v in df[name].head(200)]
        width = min(max(len(v) for v in values) + 2, 45)
        ws.column_dimensions[get_column_letter(col_idx)].width = max(width, 10)
        fmt = None
        if any(h in name for h in PCT_HINTS) or name.endswith("pct"):
            fmt = '0.00"%"'
        elif name in ("gmv", "revenue", "order_value", "items_value"):
            fmt = '"R$" #,##0.00'
        elif pd.api.types.is_float_dtype(df[name]):
            fmt = "0.00"
        elif pd.api.types.is_integer_dtype(df[name]):
            fmt = "#,##0"
        if fmt:
            for row in range(header_row + 1, header_row + 1 + len(df)):
                ws.cell(row=row, column=col_idx).number_format = fmt
    ws.row_dimensions[header_row].height = 30
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    if len(df):
        ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(df.columns))}{header_row + len(df)}"


def _write_sheet(writer, sheet: str, df: pd.DataFrame, title: str, note: str) -> Worksheet:
    df.to_excel(writer, sheet_name=sheet, startrow=3, index=False)
    ws = writer.sheets[sheet]
    ws["A1"], ws["A1"].font = title, TITLE_FONT
    ws["A2"], ws["A2"].font = note, NOTE_FONT
    _style_table(ws, df, header_row=4)
    return ws


def _column(df: pd.DataFrame, name: str) -> str | None:
    return get_column_letter(df.columns.get_loc(name) + 1) if name in df.columns else None


def _late_scale(ws: Worksheet, df: pd.DataFrame, column: str) -> None:
    col = _column(df, column)
    if col and len(df):
        ws.conditional_formatting.add(
            f"{col}5:{col}{4 + len(df)}",
            ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="F47230"))


def _add_trend_charts(ws: Worksheet, df: pd.DataFrame) -> None:
    """Two separate native charts (one axis each): orders, and late %."""
    if df.empty:
        return
    first, last = 5, 4 + len(df)
    months = Reference(ws, min_col=1, min_row=first, max_row=last)

    bars = BarChart()
    bars.title, bars.y_axis.title = "Orders per month", "orders"
    bars.add_data(Reference(ws, min_col=df.columns.get_loc("orders") + 1, min_row=4, max_row=last),
                  titles_from_data=True)
    bars.set_categories(months)
    bars.legend, bars.height, bars.width = None, 7.5, 18
    bars.series[0].graphicalProperties.solidFill = "257DE0"
    ws.add_chart(bars, f"{get_column_letter(len(df.columns) + 2)}4")

    line = LineChart()
    line.title, line.y_axis.title = "Late deliveries (%)", "late %"
    line.add_data(Reference(ws, min_col=df.columns.get_loc("late_pct") + 1, min_row=4, max_row=last),
                  titles_from_data=True)
    line.set_categories(months)
    line.legend, line.height, line.width = None, 7.5, 18
    line.series[0].graphicalProperties.line.solidFill = "F47230"
    line.series[0].graphicalProperties.line.width = 22000
    ws.add_chart(line, f"{get_column_letter(len(df.columns) + 2)}20")


def _summary_sheet(writer, kpi: pd.Series, findings: list[str], start, end, as_of, n_risk: int,
                   run_info: pd.DataFrame) -> None:
    ws = writer.book.create_sheet("Summary", 0)
    ws["A1"], ws["A1"].font = "Olist Fulfilment & Shipment Delay Report", TITLE_FONT
    ws["A2"] = f"Orders placed {start:%d %b %Y} – {end:%d %b %Y} · exceptions as of {as_of:%d %b %Y}"
    ws["A2"].font = NOTE_FONT
    ws["A3"] = f"Generated {datetime.now():%Y-%m-%d %H:%M}"
    ws["A3"].font = NOTE_FONT
    rows = [
        ("Orders", kpi["orders"], "#,##0"),
        ("Delivered", kpi["delivered"], "#,##0"),
        ("Delivered on time", kpi["on_time_pct"], '0.00"%"'),
        ("Average delivery time (days)", kpi["avg_delivery_days"], "0.0"),
        ("Average promised time (days)", kpi["avg_promised_days"], "0.0"),
        ("Average delay when late (days)", kpi["avg_days_late"], "0.0"),
        ("Average review (1-5)", kpi["avg_review"], "0.00"),
        ("Sales (GMV)", kpi["gmv"], '"R$" #,##0'),
        ("Cancelled / unavailable", kpi["cancel_pct"], '0.00"%"'),
        ("Seller missed hand-over deadline", kpi["seller_missed_deadline_pct"], '0.00"%"'),
        ("Open orders at risk (see Exceptions)", n_risk, "#,##0"),
    ]
    ws["A5"], ws["B5"] = "Metric", "Value"
    for c in ("A5", "B5"):
        ws[c].fill, ws[c].font = HEADER_FILL, HEADER_FONT
    for i, (label, value, fmt) in enumerate(rows, start=6):
        ws.cell(row=i, column=1, value=label)
        cell = ws.cell(row=i, column=2, value=None if pd.isna(value) else float(value))
        cell.number_format = fmt
    r = 6 + len(rows) + 1
    ws.cell(row=r, column=1, value="Key findings").font = Font(bold=True, size=13)
    for j, text in enumerate(findings, start=r + 1):
        cell = ws.cell(row=j, column=1, value=f"• {insights.plain(text)}")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=j, start_column=1, end_row=j, end_column=6)
        ws.row_dimensions[j].height = 45
    if not run_info.empty:
        info = run_info.iloc[0]
        ws.cell(row=r + len(findings) + 2, column=1,
                value=f"Data loaded by ETL run {info['run_id']} at {info['finished_at']}").font = NOTE_FONT
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 18
    for col in "CDEF":
        ws.column_dimensions[col].width = 18


def build_report(engine: Engine, start=analytics.DEFAULT_START, end=analytics.DEFAULT_END,
                 as_of=None, out_dir: str | Path = OUTPUT_DIR) -> Path:
    start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    as_of = pd.Timestamp(as_of or end).date()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"fulfilment_report_{end:%Y-%m-%d}.xlsx"

    names = {"kpi_summary", "delay_stage_breakdown", "delay_root_cause", "review_impact",
             "repeat_purchase_by_experience", "state_performance"} | {s[1] for s in SHEETS}
    results = {n: analytics.run(engine, n, start, end) for n in names}
    risk = analytics.run(engine, "open_orders_at_risk", start, end, as_of=as_of)
    quality = analytics.run(engine, "data_quality_report", start, end)
    findings = insights.key_findings(results)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet, name, params, note in SHEETS:
            df = analytics.run(engine, name, start, end, **params) if params else results[name]
            ws = _write_sheet(writer, sheet, df, sheet, note)
            if name == "monthly_trend":
                _add_trend_charts(ws, df)
            for col in ("late_pct", "one_star_pct"):
                _late_scale(ws, df, col)
            if name == "seller_scorecard":
                tier_col = _column(df, "tier")
                for i, tier in enumerate(df["tier"], start=5):
                    fill = TIER_FILLS.get(tier)
                    if fill:
                        ws[f"{tier_col}{i}"].fill = PatternFill("solid", fgColor=fill)
            if name == "category_performance" and len(df):
                col = _column(df, "revenue")
                ws.conditional_formatting.add(f"{col}5:{col}{4 + len(df)}",
                                              DataBarRule(start_type="min", end_type="max", color="257DE0"))
        ws = _write_sheet(writer, "Exceptions", risk, f"Open orders at risk as of {as_of:%d %b %Y}",
                          "Not delivered, and past the promised date or the seller's hand-over deadline. "
                          "Very old rows are records never closed in the source system.")
        ws = _write_sheet(writer, "Data quality", quality.drop(columns=["run_id", "run_finished_at"], errors="ignore"),
                          "Data-quality checks (latest ETL run)",
                          "What each check found in the source data and how the pipeline handled it.")
        _summary_sheet(writer, results["kpi_summary"].iloc[0], findings, start, end, as_of, len(risk),
                       quality[["run_id", "run_finished_at"]].rename(columns={"run_finished_at": "finished_at"}).head(1))
        writer.book.active = 0
    return path
