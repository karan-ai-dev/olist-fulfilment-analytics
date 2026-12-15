"""Transform the raw Olist CSVs into star-schema tables.

All functions are pure pandas (no database), so they are easy to test.
Problems in the source data are never silently dropped: each one is counted
as an `Issue`, and affected orders carry a `dq_flags` value.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

RAW_FILES = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "translation": "product_category_name_translation.csv",
}

DATE_COLUMNS = {
    "orders": ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
               "order_delivered_customer_date", "order_estimated_delivery_date"],
    "items": ["shipping_limit_date"],
    "reviews": ["review_creation_date", "review_answer_timestamp"],
}

REGIONS = {
    **dict.fromkeys(["AC", "AP", "AM", "PA", "RO", "RR", "TO"], "North"),
    **dict.fromkeys(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"], "Northeast"),
    **dict.fromkeys(["DF", "GO", "MT", "MS"], "Central-West"),
    **dict.fromkeys(["ES", "MG", "RJ", "SP"], "Southeast"),
    **dict.fromkeys(["PR", "RS", "SC"], "South"),
}

UNDELIVERED_STATUSES = {"canceled", "unavailable"}


@dataclass
class Issue:
    check: str
    table: str
    severity: str          # INFO, WARNING, ERROR
    rows: int
    action: str
    sample: list = field(default_factory=list)


# --------------------------------------------------------------------------- extract
def load_raw(raw_dir: str | Path) -> dict[str, pd.DataFrame]:
    """Read every source CSV. Ids and zip prefixes stay text (zip codes keep leading zeros)."""
    raw_dir = Path(raw_dir)
    missing = [f for f in RAW_FILES.values() if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing source files in {raw_dir}: {', '.join(missing)}")
    frames = {}
    for name, filename in RAW_FILES.items():
        df = pd.read_csv(raw_dir / filename, dtype=str, keep_default_na=True)
        for col in DATE_COLUMNS.get(name, []):
            df[col] = pd.to_datetime(df[col], errors="coerce")
        frames[name] = df
    return frames


def _num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _sample(values, n: int = 3) -> list:
    return [str(v) for v in list(values)[:n]]


# --------------------------------------------------------------------------- dimensions
def build_dim_date(start, end) -> pd.DataFrame:
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq="D")
    iso = days.isocalendar()
    return pd.DataFrame({
        "date_key": days.strftime("%Y%m%d").astype(int),
        "full_date": days.date,
        "year": days.year,
        "quarter": days.quarter,
        "month": days.month,
        "month_name": days.month_name(),
        "period_month": days.strftime("%Y-%m"),
        "iso_week": iso.week.to_numpy(),
        "day_of_week": days.day_of_week + 1,
        "day_name": days.day_name(),
        "is_weekend": (days.day_of_week >= 5).astype(int),
    })


def _location_dim(df: pd.DataFrame, prefix: str, key: str, id_col: str) -> pd.DataFrame:
    out = pd.DataFrame({
        id_col: df[id_col],
        "zip_prefix": df[f"{prefix}_zip_code_prefix"].str.zfill(5),
        "city": df[f"{prefix}_city"].str.strip(),
        "state": df[f"{prefix}_state"].str.upper().str.strip(),
    })
    out["region"] = out["state"].map(REGIONS).fillna("Unknown")
    out.insert(0, key, np.arange(1, len(out) + 1))
    return out


def build_dim_customer(customers: pd.DataFrame) -> pd.DataFrame:
    dim = _location_dim(customers, "customer", "customer_key", "customer_id")
    dim.insert(2, "customer_unique_id", customers["customer_unique_id"].to_numpy())
    return dim


def build_dim_seller(sellers: pd.DataFrame) -> pd.DataFrame:
    return _location_dim(sellers, "seller", "seller_key", "seller_id")


def build_dim_product(products: pd.DataFrame, translation: pd.DataFrame,
                      issues: list[Issue]) -> pd.DataFrame:
    names = dict(zip(translation["product_category_name"], translation["product_category_name_english"]))
    pt = products["product_category_name"]
    en = pt.map(names)

    no_category = pt.isna()
    if no_category.any():
        issues.append(Issue("product_missing_category", "products", "WARNING", int(no_category.sum()),
                            "category set to 'unknown'", _sample(products.loc[no_category, "product_id"])))
    untranslated = pt.notna() & en.isna()
    if untranslated.any():
        issues.append(Issue("category_missing_translation", "products", "INFO", int(untranslated.sum()),
                            "Portuguese name kept as category",
                            _sample(sorted(pt[untranslated].unique()))))

    category = en.fillna(pt).fillna("unknown")
    volume = (_num(products["product_length_cm"]) * _num(products["product_height_cm"])
              * _num(products["product_width_cm"]))
    return pd.DataFrame({
        "product_key": np.arange(1, len(products) + 1),
        "product_id": products["product_id"],
        "category": category,
        "category_pt": pt,
        "weight_g": _num(products["product_weight_g"]).astype("Int64"),
        "volume_cm3": volume.round().astype("Int64"),
        "photos_qty": _num(products["product_photos_qty"]).astype("Int64"),
    })


# --------------------------------------------------------------------------- reviews
def latest_reviews(reviews: pd.DataFrame, issues: list[Issue]) -> pd.DataFrame:
    """One review per order: the most recently answered one."""
    per_order = reviews.groupby("order_id")["review_id"].transform("size")
    multi = reviews.loc[per_order > 1, "order_id"].unique()
    if len(multi):
        issues.append(Issue("multiple_reviews_per_order", "reviews", "INFO", len(multi),
                            "kept the most recently answered review", _sample(multi)))
    shared = reviews.groupby("review_id")["order_id"].nunique()
    shared = shared[shared > 1]
    if len(shared):
        issues.append(Issue("review_id_shared_by_orders", "reviews", "INFO", len(shared),
                            "review counted once per order", _sample(shared.index)))
    latest = (reviews.sort_values(["order_id", "review_answer_timestamp", "review_creation_date"])
              .drop_duplicates("order_id", keep="last"))
    comment = latest["review_comment_message"].fillna("").str.strip() != ""
    return pd.DataFrame({
        "order_id": latest["order_id"],
        "review_score": _num(latest["review_score"]).astype("Int64"),
        "has_review_comment": comment.astype(int),
    })


# --------------------------------------------------------------------------- facts
def build_fact_items(items: pd.DataFrame, dim_product, dim_seller) -> pd.DataFrame:
    out = items.merge(dim_product[["product_id", "product_key"]], on="product_id", how="left")
    out = out.merge(dim_seller[["seller_id", "seller_key"]], on="seller_id", how="left")
    return pd.DataFrame({
        "order_id": out["order_id"],
        "order_item_id": _num(out["order_item_id"]).astype(int),
        "product_key": out["product_key"],
        "seller_key": out["seller_key"],
        "shipping_limit_ts": out["shipping_limit_date"],
        "price": _num(out["price"]).round(2),
        "freight_value": _num(out["freight_value"]).round(2),
    })


def build_fact_payments(payments: pd.DataFrame, issues: list[Issue]) -> pd.DataFrame:
    out = pd.DataFrame({
        "order_id": payments["order_id"],
        "payment_sequential": _num(payments["payment_sequential"]).astype(int),
        "payment_type": payments["payment_type"],
        "installments": _num(payments["payment_installments"]).astype(int),
        "payment_value": _num(payments["payment_value"]).round(2),
    })
    undefined = out["payment_type"].eq("not_defined")
    if undefined.any():
        issues.append(Issue("payment_type_not_defined", "payments", "WARNING", int(undefined.sum()),
                            "kept; shown as 'not_defined'", _sample(out.loc[undefined, "order_id"])))
    zero = out["payment_value"].eq(0)
    if zero.any():
        issues.append(Issue("payment_zero_value", "payments", "INFO", int(zero.sum()),
                            "kept (vouchers can be zero)", _sample(out.loc[zero, "order_id"])))
    return out


def _days(later: pd.Series, earlier: pd.Series) -> pd.Series:
    return (later - earlier).dt.total_seconds() / 86400


def build_fact_orders(raw: dict[str, pd.DataFrame], dims: dict[str, pd.DataFrame],
                      fact_items: pd.DataFrame, fact_payments: pd.DataFrame,
                      reviews: pd.DataFrame, issues: list[Issue]) -> pd.DataFrame:
    o = raw["orders"].rename(columns={
        "order_purchase_timestamp": "purchase_ts",
        "order_approved_at": "approved_ts",
        "order_delivered_carrier_date": "carrier_handover_ts",
        "order_delivered_customer_date": "delivered_ts",
        "order_estimated_delivery_date": "estimated_delivery_date",
    })
    cust = dims["customer"][["customer_id", "customer_key", "state"]].rename(columns={"state": "customer_state"})
    o = o.merge(cust, on="customer_id", how="left")

    # ---- item roll-up: counts, value, earliest hand-over deadline, primary item
    items = fact_items.merge(dims["seller"][["seller_key", "state"]], on="seller_key", how="left")
    agg = items.groupby("order_id").agg(
        item_count=("order_item_id", "size"),
        seller_count=("seller_key", "nunique"),
        items_value=("price", "sum"),
        freight_value=("freight_value", "sum"),
        shipping_limit_ts=("shipping_limit_ts", "min"),
    )
    primary = (items.sort_values(["order_id", "price", "order_item_id"], ascending=[True, False, True])
               .drop_duplicates("order_id")
               .set_index("order_id")[["seller_key", "product_key"]]
               .rename(columns={"seller_key": "primary_seller_key", "product_key": "primary_product_key"}))
    seller_states = items.groupby("order_id")["state"].agg(set)
    o = o.join(agg, on="order_id").join(primary, on="order_id")
    o["is_cross_state"] = pd.array([
        (int(any(s != cs for s in states)) if isinstance(states, set) else pd.NA)
        for states, cs in zip(o["order_id"].map(seller_states), o["customer_state"])
    ], dtype="Int64")

    # ---- payments roll-up: total, biggest payment type, installments
    pay = fact_payments.groupby("order_id").agg(payment_value=("payment_value", "sum"),
                                                max_installments=("installments", "max"))
    by_type = fact_payments.groupby(["order_id", "payment_type"])["payment_value"].sum().reset_index()
    main_type = (by_type.sort_values(["order_id", "payment_value"], ascending=[True, False])
                 .drop_duplicates("order_id").set_index("order_id")["payment_type"])
    o = o.join(pay, on="order_id")
    o["payment_type"] = o["order_id"].map(main_type)
    o = o.merge(reviews, on="order_id", how="left")

    # ---- data-quality flags
    status = o["order_status"]
    checks = {
        "no_items": ("WARNING", o["item_count"].isna(), "order kept with zero items/value"),
        "no_payment": ("WARNING", o["payment_value"].isna(), "payment fields left empty"),
        "payment_differs_from_value": ("INFO", o["item_count"].notna() & (
            (o["payment_value"] - o["items_value"] - o["freight_value"]).abs() > 1),
            "kept; usually instalment interest or vouchers"),
        "approved_before_purchase": ("ERROR", o["approved_ts"] < o["purchase_ts"],
                                     "approval time ignored"),
        "carrier_before_purchase": ("ERROR", o["carrier_handover_ts"] < o["purchase_ts"],
                                    "seller handling and transit time not calculated"),
        "carrier_before_approval": ("WARNING", (o["carrier_handover_ts"] < o["approved_ts"])
                                    & ~(o["carrier_handover_ts"] < o["purchase_ts"]),
                                    "seller handling time not calculated"),
        "delivered_before_carrier": ("ERROR", o["delivered_ts"] < o["carrier_handover_ts"],
                                     "carrier transit time not calculated"),
        "delivered_missing_date": ("ERROR", status.eq("delivered") & o["delivered_ts"].isna(),
                                   "outcome set to DATA_ERROR"),
        "delivery_date_on_undelivered": ("WARNING", status.isin(UNDELIVERED_STATUSES)
                                         & o["delivered_ts"].notna(),
                                         "treated as not delivered"),
    }
    flags = pd.Series([[] for _ in range(len(o))], index=o.index)
    for name, (severity, mask, action) in checks.items():
        mask = mask.fillna(False).astype(bool)
        if mask.any():
            issues.append(Issue(name, "orders", severity, int(mask.sum()), action,
                                _sample(o.loc[mask, "order_id"])))
            for i in o.index[mask]:
                flags[i].append(name)
    has = lambda name: flags.map(lambda f: name in f)  # noqa: E731

    # ---- lead-time breakdown
    approval = _days(o["approved_ts"], o["purchase_ts"]) * 24
    o["approval_hours"] = approval.where(~has("approved_before_purchase")).round(2)
    handling = _days(o["carrier_handover_ts"], o["approved_ts"])
    o["seller_handling_days"] = handling.where(
        ~has("carrier_before_purchase") & ~has("carrier_before_approval")).round(2)
    transit = _days(o["delivered_ts"], o["carrier_handover_ts"])
    o["carrier_transit_days"] = transit.where(
        ~has("delivered_before_carrier") & ~has("carrier_before_purchase")).round(2)
    delivered_ok = status.eq("delivered") & o["delivered_ts"].notna()
    o["total_delivery_days"] = _days(o["delivered_ts"], o["purchase_ts"]).where(delivered_ok).round(2)
    o["promised_days"] = (o["estimated_delivery_date"].dt.normalize()
                          - o["purchase_ts"].dt.normalize()).dt.days
    delay = (o["delivered_ts"].dt.normalize() - o["estimated_delivery_date"].dt.normalize()).dt.days
    o["delay_days"] = delay.where(delivered_ok).astype("Int64")
    o["is_late"] = (o["delay_days"] > 0).astype("Int64").where(delivered_ok)
    missed = o["carrier_handover_ts"] > o["shipping_limit_ts"]
    o["seller_missed_deadline"] = missed.astype("Int64").where(
        o["carrier_handover_ts"].notna() & o["shipping_limit_ts"].notna())

    o["delivery_outcome"] = np.select(
        [delivered_ok & (o["delay_days"] > 0), delivered_ok,
         status.eq("delivered"), status.isin(UNDELIVERED_STATUSES)],
        ["LATE", "ON_TIME", "DATA_ERROR", "NOT_DELIVERED"],
        default="IN_PROGRESS",
    )
    o["dq_flags"] = flags.map(lambda f: ",".join(f)[:120] or None)
    o["purchase_date_key"] = o["purchase_ts"].dt.strftime("%Y%m%d").astype(int)
    for col in ("item_count", "seller_count"):
        o[col] = o[col].fillna(0).astype(int)
    for col in ("items_value", "freight_value"):
        o[col] = o[col].fillna(0).round(2)
    o["payment_value"] = o["payment_value"].round(2)
    for col in ("customer_key", "primary_seller_key", "primary_product_key", "max_installments"):
        o[col] = o[col].astype("Int64")
    o["has_review_comment"] = o["has_review_comment"].fillna(0).astype(int)
    o["estimated_delivery_date"] = o["estimated_delivery_date"].dt.date

    columns = [
        "order_id", "customer_key", "purchase_date_key", "primary_seller_key", "primary_product_key",
        "order_status", "purchase_ts", "approved_ts", "carrier_handover_ts", "delivered_ts",
        "estimated_delivery_date", "shipping_limit_ts", "item_count", "seller_count", "items_value",
        "freight_value", "payment_value", "payment_type", "max_installments", "review_score",
        "has_review_comment", "is_cross_state", "approval_hours", "seller_handling_days",
        "carrier_transit_days", "total_delivery_days", "promised_days", "delay_days", "is_late",
        "seller_missed_deadline", "delivery_outcome", "dq_flags",
    ]
    return o[columns]


# --------------------------------------------------------------------------- orchestration
def _dedupe(df: pd.DataFrame, keys: list[str], table: str, issues: list[Issue]) -> pd.DataFrame:
    dup = df.duplicated(keys)
    if dup.any():
        issues.append(Issue("duplicate_key", table, "ERROR", int(dup.sum()), "duplicates removed",
                            _sample(df.loc[dup, keys[0]])))
        df = df[~dup]
    return df


def build_star(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], list[Issue]]:
    """Build every warehouse table from the raw frames. Returns (tables, issues)."""
    issues: list[Issue] = []
    raw = dict(raw)
    raw["orders"] = _dedupe(raw["orders"], ["order_id"], "orders", issues)
    raw["customers"] = _dedupe(raw["customers"], ["customer_id"], "customers", issues)
    raw["sellers"] = _dedupe(raw["sellers"], ["seller_id"], "sellers", issues)
    raw["products"] = _dedupe(raw["products"], ["product_id"], "products", issues)
    raw["items"] = _dedupe(raw["items"], ["order_id", "order_item_id"], "items", issues)
    raw["payments"] = _dedupe(raw["payments"], ["order_id", "payment_sequential"], "payments", issues)

    dims = {
        "customer": build_dim_customer(raw["customers"]),
        "seller": build_dim_seller(raw["sellers"]),
        "product": build_dim_product(raw["products"], raw["translation"], issues),
    }
    items = build_fact_items(raw["items"], dims["product"], dims["seller"])
    orphans = items["product_key"].isna() | items["seller_key"].isna() | ~items["order_id"].isin(raw["orders"]["order_id"])
    if orphans.any():
        issues.append(Issue("orphan_order_items", "items", "ERROR", int(orphans.sum()),
                            "rows removed", _sample(items.loc[orphans, "order_id"])))
        items = items[~orphans]
    items = items.astype({"product_key": int, "seller_key": int})

    payments = build_fact_payments(raw["payments"], issues)
    orphan_pay = ~payments["order_id"].isin(raw["orders"]["order_id"])
    if orphan_pay.any():
        issues.append(Issue("orphan_payments", "payments", "ERROR", int(orphan_pay.sum()),
                            "rows removed", _sample(payments.loc[orphan_pay, "order_id"])))
        payments = payments[~orphan_pay]

    reviews = latest_reviews(raw["reviews"], issues)
    orders = build_fact_orders(raw, dims, items, payments, reviews, issues)
    no_customer = orders["customer_key"].isna()
    if no_customer.any():
        issues.append(Issue("order_without_customer", "orders", "ERROR", int(no_customer.sum()),
                            "rows removed", _sample(orders.loc[no_customer, "order_id"])))
        keep = set(orders.loc[~no_customer, "order_id"])
        orders = orders[~no_customer]
        items = items[items["order_id"].isin(keep)]
        payments = payments[payments["order_id"].isin(keep)]

    o = raw["orders"]
    end = max(o["order_estimated_delivery_date"].max(), o["order_delivered_customer_date"].max())
    dims["date"] = build_dim_date(o["order_purchase_timestamp"].min(), end)

    tables = {
        "dim_date": dims["date"],
        "dim_customer": dims["customer"],
        "dim_seller": dims["seller"],
        "dim_product": dims["product"],
        "fact_orders": orders,
        "fact_order_items": items,
        "fact_payments": payments,
    }
    return tables, issues
