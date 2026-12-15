"""Plain-language findings computed from the analysis results.

Shared by the dashboard and the Excel report so both always say the same
thing, and every sentence is derived from the numbers for the chosen period.
Findings use **bold** markdown; call plain() to strip it.
"""
from __future__ import annotations

import re

import pandas as pd


def key_findings(results: dict[str, pd.DataFrame]) -> list[str]:
    findings: list[str] = []
    kpi = results["kpi_summary"].iloc[0]
    stages = results["delay_stage_breakdown"].set_index("delivery_outcome")
    causes = results["delay_root_cause"]
    reviews = results["review_impact"].set_index("delivery_timing")
    repeat = results["repeat_purchase_by_experience"].set_index("first_order_outcome")
    states = results["state_performance"]

    if {"ON_TIME", "LATE"} <= set(stages.index):
        findings.append(
            f"**Carrier transit is where late orders lose time.** Late orders spent "
            f"{stages.loc['LATE', 'carrier_transit_days']:.1f} days with the carrier versus "
            f"{stages.loc['ON_TIME', 'carrier_transit_days']:.1f} for on-time orders; seller handling was "
            f"{stages.loc['LATE', 'seller_handling_days']:.1f} vs "
            f"{stages.loc['ON_TIME', 'seller_handling_days']:.1f} days.")
    if len(causes):
        top = causes.iloc[0]
        text = f"**{top['share_pct']:.0f}% of late deliveries** are mainly a {top['root_cause'].lower()}"
        seller = causes[causes["root_cause"].str.startswith("Seller")]
        if len(seller) and seller.iloc[0]["root_cause"] != top["root_cause"]:
            text += (f"; **{seller.iloc[0]['share_pct']:.0f}%** start with a seller missing the "
                     f"hand-over deadline")
        findings.append(text + ".")
    early = [i for i in reviews.index if "early" in i]
    very_late = [i for i in reviews.index if i.startswith(("5.", "6.", "7."))]
    if early and very_late:
        e, v = reviews.loc[early], reviews.loc[very_late]
        e_pct = (e["one_star_pct"] * e["orders"]).sum() / e["orders"].sum()
        v_pct = (v["one_star_pct"] * v["orders"]).sum() / v["orders"].sum()
        findings.append(f"**Lateness drives bad reviews:** {e_pct:.0f}% of early deliveries get a 1-star "
                        f"review, against {v_pct:.0f}% of deliveries 4+ days late.")
    if {"ON_TIME", "LATE"} <= set(repeat.index):
        on, late = repeat.loc["ON_TIME", "repeat_rate_pct"], repeat.loc["LATE", "repeat_rate_pct"]
        if on > 0:
            findings.append(
                f"**Late first orders lose customers:** {late:.2f}% of customers whose first order was "
                f"late ordered again, vs {on:.2f}% after an on-time first order "
                f"({(1 - late / on) * 100:.0f}% fewer).")
    big = states[states["delivered"] >= 300]
    if len(big) and pd.notna(kpi["on_time_pct"]):
        w = big.iloc[0]
        findings.append(f"**Regional gap:** among states with 300+ deliveries, {w['state']} ({w['region']}) "
                        f"has the highest late rate at {w['late_pct']:.1f}%, against "
                        f"{100 - kpi['on_time_pct']:.1f}% overall.")
    return findings


def plain(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text)
