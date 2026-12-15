"""Plotly chart builders for the dashboard and reports.

Design rules (see README): one y-axis per chart, colours by role (blue =
on time / neutral measure, orange = late), sequential single-hue blue for
magnitudes, thin marks with rounded data-ends, recessive grid, and direct
labels where they help. Each function takes a query result DataFrame and
returns a plotly Figure.
"""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd
import plotly.graph_objects as go

from .config import PROJECT_ROOT

BLUE = "#257de0"            # categorical slot 1: on time / neutral measure
ORANGE = "#f47230"          # categorical slot 2: late
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
TIER_COLOURS = {            # ordinal ramp, light -> dark = best -> worst
    "A - Excellent": "#84b9f3",
    "B - Good": "#338ced",
    "C - Watch": "#1b64be",
    "D - Action needed": "#0e3d7e",
}
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'
GEOJSON_PATH = PROJECT_ROOT / "data" / "geo" / "brazil-states.geojson"


def _layout(fig: go.Figure, title: str, height: int = 360, **kwargs) -> go.Figure:
    fig.update_layout(
        title={"text": title, "x": 0, "xanchor": "left", "font": {"size": 15, "color": INK}},
        font={"family": FONT, "size": 12, "color": INK_2},
        plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
        margin={"l": 8, "r": 16, "t": 48, "b": 8}, height=height,
        hoverlabel={"bgcolor": "#ffffff", "font": {"family": FONT, "color": INK}},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 1, "xanchor": "right"},
        bargap=0.25, bargroupgap=0.08,
        **kwargs,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="", zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False)
    return fig


def _bar_style(fig: go.Figure) -> go.Figure:
    fig.update_traces(selector={"type": "bar"}, marker_line_width=0, marker_cornerradius=4)
    return fig


# --------------------------------------------------------------------------- trend
def monthly_orders(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=df["period_month"], y=df["orders"], marker_color=BLUE, name="Orders",
        hovertemplate="%{x}<br><b>%{y:,}</b> orders<extra></extra>"))
    _layout(fig, "Orders per month", yaxis_title=None, showlegend=False)
    return _bar_style(fig)


def monthly_late_rate(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["period_month"], y=df["late_pct"], mode="lines+markers", name="Late %",
        line={"color": ORANGE, "width": 2}, marker={"size": 8, "line": {"color": "#fff", "width": 2}},
        hovertemplate="%{x}<br>Late: <b>%{y:.1f}%</b><extra></extra>"))
    if len(df):
        worst = df.loc[df["late_pct"].idxmax()]
        fig.add_annotation(x=worst["period_month"], y=worst["late_pct"], text=f"{worst['late_pct']:.1f}%",
                           showarrow=False, yshift=14, font={"color": INK})
    _layout(fig, "Share of delivered orders that arrived late", showlegend=False,
            yaxis={"ticksuffix": "%", "rangemode": "tozero"}, hovermode="x unified")
    return fig


# --------------------------------------------------------------------------- delays
def stage_breakdown(df: pd.DataFrame) -> go.Figure:
    stages = [("approval_days", "Payment approval"), ("seller_handling_days", "Seller handling"),
              ("carrier_transit_days", "Carrier transit")]
    fig = go.Figure()
    for outcome, colour, label in (("ON_TIME", BLUE, "On time"), ("LATE", ORANGE, "Late")):
        row = df[df["delivery_outcome"] == outcome]
        if row.empty:
            continue
        values = [float(row.iloc[0][c]) for c, _ in stages]
        fig.add_trace(go.Bar(
            y=[s for _, s in stages], x=values, orientation="h", name=label, marker_color=colour,
            text=[f"{v:.1f} d" for v in values], textposition="outside", cliponaxis=False,
            textfont={"color": INK},
            hovertemplate=f"{label}<br>%{{y}}: <b>%{{x:.1f}} days</b><extra></extra>"))
    _layout(fig, "Average days spent in each stage", barmode="group",
            xaxis_title="days", yaxis={"autorange": "reversed", "showgrid": False})
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return _bar_style(fig)


def root_cause(df: pd.DataFrame) -> go.Figure:
    d = df.sort_values("late_orders")
    fig = go.Figure(go.Bar(
        y=d["root_cause"], x=d["share_pct"], orientation="h", marker_color=ORANGE,
        text=[f"{p:.0f}%  ({n:,} orders)" for p, n in zip(d["share_pct"], d["late_orders"])],
        textposition="outside", cliponaxis=False, textfont={"color": INK},
        hovertemplate="%{y}<br><b>%{x:.1f}%</b> of late orders<extra></extra>"))
    _layout(fig, "Most likely cause of each late delivery", showlegend=False,
            xaxis={"ticksuffix": "%", "range": [0, max(100, d["share_pct"].max() * 1.35) if len(d) else 100]},
            yaxis={"showgrid": False})
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return _bar_style(fig)


def review_one_star(df: pd.DataFrame) -> go.Figure:
    labels = df["delivery_timing"].str.replace(r"^\d\. ", "", regex=True)
    late = df["delivery_timing"].str.contains("late")
    fig = go.Figure(go.Bar(
        x=labels, y=df["one_star_pct"], marker_color=[ORANGE if l else BLUE for l in late],
        text=[f"{v:.0f}%" for v in df["one_star_pct"]], textposition="outside", cliponaxis=False,
        textfont={"color": INK},
        hovertemplate="%{x}<br>1-star reviews: <b>%{y:.1f}%</b><extra></extra>"))
    _layout(fig, "Share of 1-star reviews by delivery timing", showlegend=False,
            yaxis={"ticksuffix": "%", "rangemode": "tozero"})
    return _bar_style(fig)


def review_average(df: pd.DataFrame) -> go.Figure:
    labels = df["delivery_timing"].str.replace(r"^\d\. ", "", regex=True)
    late = df["delivery_timing"].str.contains("late")
    fig = go.Figure(go.Bar(
        x=labels, y=df["avg_review"], marker_color=[ORANGE if l else BLUE for l in late],
        text=[f"{v:.2f}" for v in df["avg_review"]], textposition="outside", cliponaxis=False,
        textfont={"color": INK},
        hovertemplate="%{x}<br>Average review: <b>%{y:.2f}</b> / 5<extra></extra>"))
    _layout(fig, "Average review score (1-5) by delivery timing", showlegend=False,
            yaxis={"range": [0, 5.4]})
    return _bar_style(fig)


def weekday_late(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=df["day_name"].str[:3], y=df["avg_handling_days"], marker_color=BLUE,
        text=[f"{v:.1f}" for v in df["avg_handling_days"]], textposition="outside", cliponaxis=False,
        textfont={"color": INK},
        hovertemplate="%{x}<br>Seller handling: <b>%{y:.2f} days</b><extra></extra>"))
    _layout(fig, "Seller handling time by day the order was placed", showlegend=False,
            yaxis={"title": "days", "rangemode": "tozero"})
    return _bar_style(fig)


# --------------------------------------------------------------------------- geography
@lru_cache(maxsize=1)
def brazil_geojson() -> dict:
    return json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))


def state_map(df: pd.DataFrame, value: str = "late_pct", label: str = "Late %") -> go.Figure:
    fig = go.Figure(go.Choropleth(
        geojson=brazil_geojson(), featureidkey="properties.sigla",
        locations=df["state"], z=df[value],
        colorscale=[[i / (len(SEQUENTIAL) - 1), c] for i, c in enumerate(SEQUENTIAL)],
        marker_line_color="#ffffff", marker_line_width=1,
        colorbar={"title": {"text": label}, "ticksuffix": "%" if "pct" in value else "",
                  "thickness": 12, "len": 0.7},
        customdata=df[["region", "orders", "avg_delivery_days"]],
        hovertemplate=("<b>%{location}</b> (%{customdata[0]})<br>" + label + ": <b>%{z:.1f}</b><br>"
                       "Orders: %{customdata[1]:,}<br>Avg delivery: %{customdata[2]:.1f} days<extra></extra>"),
    ))
    fig.update_geos(fitbounds="locations", visible=False)
    _layout(fig, f"{label} by customer state", height=520)
    fig.update_layout(margin={"l": 0, "r": 0, "t": 48, "b": 0})
    return fig


def lane_late(df: pd.DataFrame) -> go.Figure:
    d = df.sort_values("late_pct")
    fig = go.Figure(go.Bar(
        y=d["lane"], x=d["late_pct"], orientation="h", marker_color=ORANGE,
        text=[f"{v:.1f}%" for v in d["late_pct"]], textposition="outside", cliponaxis=False,
        textfont={"color": INK}, customdata=d[["delivered", "avg_transit_days"]],
        hovertemplate=("%{y}<br>Late: <b>%{x:.1f}%</b><br>Delivered: %{customdata[0]:,}"
                       "<br>Avg transit: %{customdata[1]:.1f} days<extra></extra>")))
    _layout(fig, "Shipping lanes with the highest late rate (seller state -> customer state)",
            height=max(320, 28 * len(d) + 80), showlegend=False,
            xaxis={"ticksuffix": "%"}, yaxis={"showgrid": False})
    return _bar_style(fig)


# --------------------------------------------------------------------------- sellers / categories
def seller_scatter(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for tier, colour in TIER_COLOURS.items():
        d = df[df["tier"] == tier]
        if d.empty:
            continue
        fig.add_trace(go.Scatter(
            x=d["late_pct"], y=d["avg_review"], mode="markers", name=tier,
            marker={"color": colour, "size": 9, "opacity": 0.85, "line": {"color": "#ffffff", "width": 2}},
            customdata=d[["seller_id", "orders", "missed_deadline_pct", "state"]],
            hovertemplate=("Seller %{customdata[0]}<br>%{customdata[3]} · %{customdata[1]:,} orders<br>"
                           "Late: <b>%{x:.1f}%</b> · Review: <b>%{y:.2f}</b><br>"
                           "Missed hand-over deadline: %{customdata[2]:.1f}%<extra></extra>")))
    _layout(fig, "Sellers: late rate vs average review", height=440,
            xaxis={"title": "late deliveries (%)", "ticksuffix": "%", "showgrid": True, "gridcolor": GRID},
            yaxis={"title": "average review (1-5)"})
    return fig


def category_revenue(df: pd.DataFrame, top: int = 12) -> go.Figure:
    d = df.nlargest(top, "revenue").sort_values("revenue")
    fig = go.Figure(go.Bar(
        y=d["category"].str.replace("_", " "), x=d["revenue"], orientation="h", marker_color=BLUE,
        hovertemplate="%{y}<br>Revenue: <b>R$ %{x:,.0f}</b><extra></extra>"))
    _layout(fig, f"Top {top} categories by revenue", height=420, showlegend=False,
            xaxis={"tickprefix": "R$ "}, yaxis={"showgrid": False})
    return _bar_style(fig)


def category_late(df: pd.DataFrame, top: int = 12) -> go.Figure:
    d = df.nlargest(top, "revenue").sort_values("revenue")
    fig = go.Figure(go.Bar(
        y=d["category"].str.replace("_", " "), x=d["late_pct"], orientation="h", marker_color=ORANGE,
        text=[f"{v:.1f}%" for v in d["late_pct"]], textposition="outside", cliponaxis=False,
        textfont={"color": INK},
        hovertemplate="%{y}<br>Late: <b>%{x:.1f}%</b><extra></extra>"))
    _layout(fig, "Late rate for the same categories", height=420, showlegend=False,
            xaxis={"ticksuffix": "%"}, yaxis={"showgrid": False})
    return _bar_style(fig)


# --------------------------------------------------------------------------- order timeline
def order_timeline(order: pd.Series) -> go.Figure:
    """Each fulfilment step on its own row (steps often share a day, so
    labels on one line would collide), with the promised date marked."""
    steps = [("Purchased", order.get("purchase_ts")), ("Payment approved", order.get("approved_ts")),
             ("Handed to carrier", order.get("carrier_handover_ts")), ("Delivered", order.get("delivered_ts"))]
    steps = [(n, pd.Timestamp(t)) for n, t in steps if t is not None and not pd.isna(t)]
    late = order.get("delivery_outcome") == "LATE"
    colour = ORANGE if late else BLUE
    fig = go.Figure()
    if steps:
        fig.add_trace(go.Scatter(
            x=[t for _, t in steps], y=[n for n, _ in steps], mode="lines+markers+text",
            text=[f"{t:%d %b %H:%M}" for _, t in steps], textposition="middle right",
            textfont={"color": INK}, cliponaxis=False,
            line={"color": colour, "width": 2, "shape": "vh"},
            marker={"size": 12, "color": colour, "line": {"color": "#fff", "width": 2}},
            hovertemplate="%{y}<br><b>%{x|%d %b %Y %H:%M}</b><extra></extra>", name="Steps"))
    promised = order.get("estimated_delivery_date")
    if promised is not None and not pd.isna(promised):
        p = pd.Timestamp(promised)
        fig.add_vline(x=p, line={"color": INK_2, "width": 2, "dash": "dash"})
        fig.add_annotation(x=p, y=1, yref="paper", text=f"Promised {p:%d %b}", showarrow=False,
                           xanchor="left", xshift=6, yshift=10, font={"color": INK_2})
    _layout(fig, "Order journey", height=280, showlegend=False,
            yaxis={"categoryorder": "array", "categoryarray": [n for n, _ in reversed(steps)],
                   "showgrid": False})
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    fig.update_layout(margin={"l": 8, "r": 90, "t": 60, "b": 8})
    return fig
