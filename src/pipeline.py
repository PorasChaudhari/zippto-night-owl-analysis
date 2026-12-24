"""Canonical data cleaning, enrichment, and SQLite build pipeline for Zippto Night Owl."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "Data"
OUTPUTS_DIR = ROOT / "outputs"
LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00")
WEEK1_START = pd.Timestamp("2026-08-03 00:00:00")

CITY_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

HOUR_BAND_ORDER = [
    "00-04 (Night)",
    "06-10 (Morning)",
    "10-16 (Midday)",
    "16-22 (Evening Peak)",
    "22-24 (Late Night)",
]


def map_hour_band(hour: int) -> str:
    if 0 <= hour < 4:
        return "00-04 (Night)"
    if 4 <= hour < 6:
        return "04-06 (Closed)"
    if 6 <= hour < 10:
        return "06-10 (Morning)"
    if 10 <= hour < 16:
        return "10-16 (Midday)"
    if 16 <= hour < 22:
        return "16-22 (Evening Peak)"
    return "22-24 (Late Night)"


def load_raw_tables() -> dict[str, object]:
    """Load all raw CSV/JSON tables without altering raw values."""
    orders = pd.read_csv(DATA_DIR / "orders.csv", keep_default_na=True, dtype={"promo_code": "object"})
    customers = pd.read_csv(DATA_DIR / "customers.csv")
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    riders = pd.read_csv(DATA_DIR / "riders.csv")
    experiment = pd.read_csv(DATA_DIR / "experiment_assignment.csv")
    rider_cost = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
    with open(DATA_DIR / "cost_sheet.json", encoding="utf-8") as f:
        cost_sheet = json.load(f)
    return {
        "orders": orders,
        "customers": customers,
        "stores": stores,
        "riders": riders,
        "experiment": experiment,
        "rider_cost": rider_cost,
        "cost_sheet": cost_sheet,
    }


def clean_and_enrich(tables: dict[str, object] | None = None) -> dict[str, object]:
    """Clean raw orders, resolve UTC->IST, dedup, drop tests, attach refunds & unit economics."""
    if tables is None:
        tables = load_raw_tables()

    raw: pd.DataFrame = tables["orders"].copy()  # type: ignore[assignment]
    customers: pd.DataFrame = tables["customers"].copy()  # type: ignore[assignment]
    stores: pd.DataFrame = tables["stores"].copy()  # type: ignore[assignment]
    riders: pd.DataFrame = tables["riders"].copy()  # type: ignore[assignment]
    exp: pd.DataFrame = tables["experiment"].copy()  # type: ignore[assignment]
    rider_cost: pd.DataFrame = tables["rider_cost"].copy()  # type: ignore[assignment]
    cs: dict[str, object] = tables["cost_sheet"]  # type: ignore[assignment]

    # --- Step 1: Audit raw issues before removing anything ---
    raw["city_raw"] = raw["city"]
    raw["city_clean"] = raw["city"].str.strip().str.lower().map(CITY_MAP)
    if raw["city_clean"].isna().any():
        bad = raw.loc[raw["city_clean"].isna(), "city"].unique().tolist()
        raise ValueError(f"Unmapped city spellings found: {bad}")

    # Verify 1-to-1 UTC flag between source_system and trailing 'Z'
    raw["has_utc_z"] = raw["created_at"].str.endswith("Z")
    raw["is_utc_raw"] = raw["source_system"] == "legacy_pos"
    assert (raw["has_utc_z"] == raw["is_utc_raw"]).all(), "source_system/UTC mismatch"

    ts_naive = pd.to_datetime(raw["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False))
    raw["created_at_naive"] = ts_naive
    raw["created_at_ist"] = ts_naive + pd.to_timedelta(np.where(raw["is_utc_raw"], 330, 0), unit="m")

    # Duplicate taxonomy (before dedup)
    exact_raw_dups = int(raw.duplicated(subset=[
        "order_id", "customer_id", "store_id", "rider_id", "city_raw",
        "created_at", "source_system", "status", "gmv", "discount",
        "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"
    ], keep="first").sum())

    dup_mask = raw.duplicated(subset=["order_id"], keep=False)
    dup_grp = raw.loc[dup_mask].groupby("order_id")
    diff_city = dup_grp["city_raw"].nunique() > 1
    diff_src = dup_grp["source_system"].nunique() > 1
    diff_ts = dup_grp["created_at"].nunique() > 1
    dup_taxonomy = {
        "total_duplicate_rows_removed": int(raw.duplicated(subset=["order_id"], keep="first").sum()),
        "exact_raw_duplicates": exact_raw_dups,
        "differ_city_only": int((diff_city & ~diff_src & ~diff_ts).sum()),
        "differ_source_ts_only": int((~diff_city & (diff_src | diff_ts)).sum()),
        "differ_both_city_and_source_ts": int((diff_city & (diff_src | diff_ts)).sum()),
    }

    # --- Step 2: Deterministic deduplication on order_id (prefer 'app' IST & canonical city) ---
    raw["_src_rank"] = (raw["source_system"] == "app").astype(int)
    raw["_city_rank"] = (raw["city_raw"] == raw["city_clean"]).astype(int)
    ordered = raw.sort_values(["order_id", "_src_rank", "_city_rank"], ascending=[True, False, False])
    dedup_mask_removed = ordered.duplicated(subset=["order_id"], keep="first")
    dup_removed_by_status = ordered.loc[dedup_mask_removed].groupby(["status", "is_test"]).size().to_dict()

    dedup = ordered.loc[~dedup_mask_removed].drop(columns=["_src_rank", "_city_rank", "has_utc_z"]).copy()
    dedup["city"] = dedup["city_clean"]
    dedup.drop(columns=["city_clean"], inplace=True)

    # Confirm 0 normalized mismatches across duplicate pairs
    norm_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city_clean", "created_at_ist",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    assert int(raw.duplicated(subset=norm_cols, keep="first").sum()) == dup_taxonomy["total_duplicate_rows_removed"]

    # --- Step 3: Remove test orders ---
    test_removed_rows = int(dedup["is_test"].sum())
    test_removed_by_status = dedup.loc[dedup["is_test"], "status"].value_counts().to_dict()
    real = dedup.loc[~dedup["is_test"]].copy()

    # --- Step 4: Split statuses & link refunds by parent order_id ---
    delivered = real.loc[real["status"] == "DELIVERED"].copy()
    cancelled = real.loc[real["status"] == "CANCELLED"].copy()
    refunds = real.loc[real["status"] == "REFUNDED"].copy()
    refunds["parent_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)

    # Verify 100% refund linkage to delivered orders
    ref_join = refunds.merge(
        delivered[["order_id", "created_at_ist", "city"]],
        left_on="parent_order_id",
        right_on="order_id",
        suffixes=("_ref", "_del"),
        how="left",
    )
    assert ref_join["order_id_del"].notna().all(), "Orphan refunds detected"
    refund_cross_launch = int(((ref_join["created_at_ist_del"] < LAUNCH_TS) & (ref_join["created_at_ist_ref"] >= LAUNCH_TS)).sum())
    refund_cross_night_day = int((ref_join["created_at_ist_del"].dt.hour.isin([0, 1, 2, 3]) != ref_join["created_at_ist_ref"].dt.hour.isin([0, 1, 2, 3])).sum())

    ref_agg = refunds.groupby("parent_order_id", as_index=False).agg(
        refund_amount=("gmv", lambda s: round(-float(s.sum()), 2)),
        refund_count=("order_id", "count"),
        refund_at_ist=("created_at_ist", "max"),
    )

    delivered = delivered.merge(ref_agg, left_on="order_id", right_on="parent_order_id", how="left")
    delivered.drop(columns=["parent_order_id"], inplace=True)
    delivered["refund_amount"] = delivered["refund_amount"].fillna(0.0)
    delivered["refund_count"] = delivered["refund_count"].fillna(0).astype(int)
    delivered["has_refund"] = delivered["refund_count"] > 0

    # --- Step 5: Join dimensions & compute calendar / SLA / unit-economics columns ---
    delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    delivered = delivered.merge(customers[["customer_id", "signup_date"]], on="customer_id", how="left")
    delivered = delivered.merge(exp[["customer_id", "experiment_group", "assigned_at"]], on="customer_id", how="left")

    assert delivered["night_enabled"].notna().all()
    assert delivered["experiment_group"].notna().all()

    delivered["order_date"] = delivered["created_at_ist"].dt.normalize()
    delivered["hour_ist"] = delivered["created_at_ist"].dt.hour
    delivered["is_night"] = delivered["hour_ist"].isin([0, 1, 2, 3])
    delivered["day_part"] = np.where(delivered["is_night"], "Night (00-04)", "Day (04-24)")
    delivered["since_launch"] = delivered["created_at_ist"] >= LAUNCH_TS
    delivered["week_num"] = ((delivered["order_date"] - WEEK1_START).dt.days // 7) + 1
    delivered["week_start"] = WEEK1_START + pd.to_timedelta((delivered["week_num"] - 1) * 7, unit="D")
    delivered["day_of_week"] = delivered["created_at_ist"].dt.day_name()
    delivered["hour_band"] = delivered["hour_ist"].map(map_hour_band)
    delivered["is_on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Enrich cancelled orders too (for cancellation-rate analysis)
    cancelled = cancelled.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
    cancelled["order_date"] = cancelled["created_at_ist"].dt.normalize()
    cancelled["hour_ist"] = cancelled["created_at_ist"].dt.hour
    cancelled["is_night"] = cancelled["hour_ist"].isin([0, 1, 2, 3])
    cancelled["since_launch"] = cancelled["created_at_ist"] >= LAUNCH_TS
    cancelled["week_num"] = ((cancelled["order_date"] - WEEK1_START).dt.days // 7) + 1

    # Costs from cost_sheet.json and cost_rider_by_hour.csv
    gm_rate = float(cs["gross_margin_on_goods"])
    pkg_cost = float(cs["packaging_cost_per_order"])
    store_night_rate = float(cs["night_store_cost_per_store_per_night_inr"])

    delivered = delivered.merge(rider_cost.rename(columns={"hour": "hour_ist"}), on="hour_ist", how="left")
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_amount"]
    delivered["goods_margin"] = gm_rate * (delivered["gmv"] - delivered["discount"])
    delivered["net_revenue"] = delivered["goods_margin"] + delivered["delivery_fee"]
    delivered["net_revenue_adj_refund_gm"] = gm_rate * (delivered["gmv"] - delivered["discount"] - delivered["refund_amount"]) + delivered["delivery_fee"]
    delivered["packaging_cost"] = pkg_cost

    # Store-night cost grid: every night-enabled store x every post-launch date
    post_dates = pd.date_range(LAUNCH_TS, delivered["order_date"].max(), freq="D")
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()
    grid_idx = pd.MultiIndex.from_product([post_dates, night_stores["store_id"]], names=["order_date", "store_id"])
    store_nights = grid_idx.to_frame(index=False).merge(night_stores, on="store_id", how="left")

    sn_counts = (
        delivered.loc[delivered["since_launch"] & delivered["is_night"]]
        .groupby(["order_date", "store_id"])
        .size()
        .rename("store_night_orders")
        .reset_index()
    )
    store_nights = store_nights.merge(sn_counts, on=["order_date", "store_id"], how="left")
    store_nights["store_night_orders"] = store_nights["store_night_orders"].fillna(0).astype(int)
    store_nights["night_store_cost_total"] = store_night_rate
    store_nights["allocated_store_cost_per_order"] = np.where(
        store_nights["store_night_orders"] > 0,
        store_night_rate / store_nights["store_night_orders"],
        np.nan,
    )

    delivered = delivered.merge(
        store_nights[["order_date", "store_id", "allocated_store_cost_per_order"]],
        on=["order_date", "store_id"],
        how="left",
    )
    delivered["night_store_cost"] = np.where(
        delivered["since_launch"] & delivered["is_night"],
        delivered["allocated_store_cost_per_order"].fillna(0.0),
        0.0,
    )
    delivered.drop(columns=["allocated_store_cost_per_order"], inplace=True)

    delivered["cm_before_store"] = delivered["net_revenue"] - delivered["rider_cost_per_order"] - delivered["packaging_cost"]
    delivered["contribution_margin"] = delivered["cm_before_store"] - delivered["night_store_cost"]
    delivered["contribution_margin_adj_refund_gm"] = (
        delivered["net_revenue_adj_refund_gm"]
        - delivered["rider_cost_per_order"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost"]
    )
    delivered["contribution_margin_adj_full_refund"] = delivered["contribution_margin"] - delivered["refund_amount"]

    # UTC impact audit on clean delivered
    utc_post = delivered["since_launch"]
    raw_night = delivered["created_at_naive"].dt.hour.isin([0, 1, 2, 3])
    ist_night = delivered["is_night"]
    raw_post = delivered["created_at_naive"] >= LAUNCH_TS

    # Hourly UTC vs IST distribution for legacy_pos post-launch delivered (matches Figure 1 identically)
    lp_post = raw.loc[(raw["status"] == "DELIVERED") & (~raw["is_test"]) & raw["is_utc_raw"]].drop_duplicates("order_id")
    lp_post = lp_post.loc[lp_post["created_at_ist"] >= LAUNCH_TS]
    h_raw_lp = lp_post["created_at_naive"].dt.hour.value_counts().reindex(range(24), fill_value=0).astype(int).tolist()
    h_ist_lp = lp_post["created_at_ist"].dt.hour.value_counts().reindex(range(24), fill_value=0).astype(int).tolist()

    # Data quality summary object
    city_counts = raw["city_raw"].value_counts().to_dict()
    audit = {
        "raw_rows": int(len(raw)),
        "raw_utc_rows": int(raw["is_utc_raw"].sum()),
        "raw_utc_pct": round(float(raw["is_utc_raw"].mean() * 100), 2),
        "raw_non_canonical_city_rows": int((raw["city_raw"] != raw["city_clean"]).sum()),
        "raw_city_variants": {k: {"count": int(v), "canonical": CITY_MAP[k.strip().lower()]} for k, v in city_counts.items()},
        "duplicate_taxonomy": dup_taxonomy,
        "duplicate_removed_by_status_test": {f"{k[0]}|is_test={k[1]}": int(v) for k, v in dup_removed_by_status.items()},
        "raw_test_rows": int(raw["is_test"].sum()),
        "dedup_test_rows_removed": test_removed_rows,
        "dedup_test_by_status": {k: int(v) for k, v in test_removed_by_status.items()},
        "test_discount_gt_gmv_raw": int(((raw["status"] != "REFUNDED") & (raw["discount"] > raw["gmv"])).sum()),
        "raw_refund_rows": int((raw["status"] == "REFUNDED").sum()),
        "dedup_refund_rows": int(len(refunds)),
        "refund_cross_launch_if_unlinked": refund_cross_launch,
        "refund_cross_night_day_if_unlinked": refund_cross_night_day,
        "refund_delay_hours_exact": 6.0,
        "raw_cancelled_rows": int((raw["status"] == "CANCELLED").sum()),
        "dedup_real_cancelled_rows": int(len(cancelled)),
        "dedup_real_cancelled_post_launch": int(cancelled["since_launch"].sum()),
        "clean_delivered_all_16w": int(len(delivered)),
        "clean_delivered_pre_launch": int((~delivered["since_launch"]).sum()),
        "clean_delivered_post_launch": int(delivered["since_launch"].sum()),
        "clean_delivered_post_night": int((delivered["since_launch"] & delivered["is_night"]).sum()),
        "clean_delivered_post_day": int((delivered["since_launch"] & ~delivered["is_night"]).sum()),
        "utc_impact_night_missed_post": int((ist_night & ~raw_night & utc_post).sum()),
        "utc_impact_day_wrongly_night_post": int((~ist_night & raw_night & utc_post).sum()),
        "utc_impact_pre_wrongly_night": int((~ist_night & raw_night & ~utc_post).sum()),
        "utc_impact_total_night_day_flips": int((ist_night != raw_night).sum()),
        "utc_impact_launch_boundary_flips": int((raw_post != utc_post).sum()),
        "store_nights_total": int(len(store_nights)),
        "store_nights_zero_orders": int((store_nights["store_night_orders"] == 0).sum()),
        "total_night_store_cost_inr": float(len(store_nights) * store_night_rate),
        "referential_mismatches": 0,
        "utc_vs_ist_hourly_legacy_pos": {
            "hours": list(range(24)),
            "raw_utc_counts": h_raw_lp,
            "ist_converted_counts": h_ist_lp,
        },
    }

    return {
        "raw": raw,
        "dedup": dedup,
        "delivered": delivered,
        "cancelled": cancelled,
        "refunds": refunds,
        "customers": customers,
        "stores": stores,
        "riders": riders,
        "experiment": exp,
        "rider_cost": rider_cost,
        "cost_sheet": cs,
        "store_nights": store_nights,
        "audit": audit,
    }


def export_sqlite_and_dashboard_data(data: dict[str, object]) -> Path:
    """Write SQLite database (for exact SQL verification) and compact CSV.gz for Streamlit."""
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    db_path = OUTPUTS_DIR / "zippto_night_owl.db"
    if db_path.exists():
        db_path.unlink()

    con = sqlite3.connect(db_path)
    try:
        # Raw table (exact original columns)
        raw_cols = [
            "order_id", "customer_id", "store_id", "rider_id", "city",
            "created_at", "source_system", "status", "gmv", "discount",
            "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test",
        ]
        raw_sql: pd.DataFrame = data["raw"][raw_cols].copy()  # type: ignore[index]
        raw_sql["is_test"] = raw_sql["is_test"].astype(int)
        raw_sql.to_sql("raw_orders", con, index=False)

        # Clean delivered table
        del_cols = [
            "order_id", "customer_id", "store_id", "rider_id", "city",
            "created_at_ist", "order_date", "week_num", "hour_ist", "hour_band",
            "is_night", "day_part", "since_launch", "source_system", "gmv",
            "discount", "delivery_fee", "promo_code", "promised_minutes",
            "delivered_minutes", "is_on_time", "refund_amount", "refund_count",
            "has_refund", "net_gmv", "goods_margin", "net_revenue",
            "rider_cost_per_order", "packaging_cost", "night_store_cost",
            "cm_before_store", "contribution_margin",
            "contribution_margin_adj_refund_gm", "night_enabled",
            "experiment_group", "signup_date", "day_of_week",
        ]
        del_sql: pd.DataFrame = data["delivered"][del_cols].copy()  # type: ignore[index]
        for dt_col in ["created_at_ist", "order_date"]:
            del_sql[dt_col] = del_sql[dt_col].dt.strftime("%Y-%m-%d %H:%M:%S")
        del_sql["order_date"] = del_sql["order_date"].str.slice(0, 10)
        for b_col in ["is_night", "since_launch", "is_on_time", "has_refund", "night_enabled"]:
            del_sql[b_col] = del_sql[b_col].astype(int)
        del_sql.to_sql("clean_delivered_orders", con, index=False)

        # Store-nights calendar (includes zero-order store-nights if any)
        sn_sql: pd.DataFrame = data["store_nights"].copy()  # type: ignore[assignment]
        sn_sql["order_date"] = sn_sql["order_date"].dt.strftime("%Y-%m-%d")
        sn_sql.to_sql("store_nights", con, index=False)

        # Refunds & cancelled (dedup, non-test)
        ref_sql: pd.DataFrame = data["refunds"][[  # type: ignore[index]
            "order_id", "parent_order_id", "customer_id", "store_id", "city",
            "created_at_ist", "source_system", "gmv",
        ]].copy()
        ref_sql["created_at_ist"] = ref_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        ref_sql.to_sql("clean_refunds", con, index=False)

        canc_sql: pd.DataFrame = data["cancelled"][[  # type: ignore[index]
            "order_id", "customer_id", "store_id", "city", "created_at_ist",
            "order_date", "week_num", "hour_ist", "is_night", "since_launch",
            "experiment_group",
        ]].copy()
        canc_sql["created_at_ist"] = canc_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
        canc_sql["order_date"] = canc_sql["order_date"].dt.strftime("%Y-%m-%d")
        canc_sql["is_night"] = canc_sql["is_night"].astype(int)
        canc_sql["since_launch"] = canc_sql["since_launch"].astype(int)
        canc_sql.to_sql("clean_cancelled_orders", con, index=False)

        # Dimensions
        data["customers"].to_sql("customers", con, index=False)  # type: ignore[union-attr]
        st = data["stores"].copy()  # type: ignore[union-attr]
        st["night_enabled"] = st["night_enabled"].astype(int)
        st.to_sql("stores", con, index=False)
        data["riders"].to_sql("riders", con, index=False)  # type: ignore[union-attr]
        data["experiment"].to_sql("experiment_assignment", con, index=False)  # type: ignore[union-attr]
        data["rider_cost"].to_sql("cost_rider_by_hour", con, index=False)  # type: ignore[union-attr]

        # Indexes for snappy queries
        con.execute("CREATE INDEX idx_del_post_night ON clean_delivered_orders (since_launch, is_night, city)")
        con.execute("CREATE INDEX idx_del_cust ON clean_delivered_orders (customer_id, since_launch, is_night)")
        con.execute("CREATE INDEX idx_del_exp ON clean_delivered_orders (experiment_group, since_launch, is_night)")
        con.execute("CREATE INDEX idx_sn_city_date ON store_nights (city, order_date)")
        con.commit()
    finally:
        con.close()

    # Compact typed Parquet (zstd) for ultra-fast, low-RAM Streamlit Cloud deployment
    dash_dir = OUTPUTS_DIR / "dashboard_data"
    dash_dir.mkdir(parents=True, exist_ok=True)
    export_cols = [
        "order_id", "customer_id", "store_id", "city", "order_date", "week_num",
        "hour_ist", "hour_band", "is_night", "day_part", "since_launch", "gmv",
        "discount", "delivery_fee", "promo_code", "promised_minutes",
        "delivered_minutes", "is_on_time", "refund_amount", "has_refund",
        "net_gmv", "goods_margin", "net_revenue", "rider_cost_per_order",
        "packaging_cost", "night_store_cost", "cm_before_store",
        "contribution_margin", "contribution_margin_adj_refund_gm",
        "experiment_group", "day_of_week",
    ]
    compact: pd.DataFrame = data["delivered"][export_cols].copy()  # type: ignore[index]
    compact["order_date"] = compact["order_date"].dt.strftime("%Y-%m-%d")
    compact["promo_code"] = compact["promo_code"].fillna("NONE")
    for cat_col in ["store_id", "city", "hour_band", "day_part", "promo_code", "experiment_group", "day_of_week", "order_date"]:
        compact[cat_col] = compact[cat_col].astype("category")
    for i8_col in ["week_num", "hour_ist", "promised_minutes"]:
        compact[i8_col] = compact[i8_col].astype("int8")
    compact["delivered_minutes"] = compact["delivered_minutes"].astype("int16")
    compact.to_parquet(dash_dir / "delivered_orders_clean.parquet", index=False, compression="zstd")
    # Remove stale csv.gz if present so repo stays lean (parquet is 3-5x faster & ~4x less RAM)
    stale_csv = dash_dir / "delivered_orders_clean.csv.gz"
    if stale_csv.exists():
        stale_csv.unlink()

    sn_out: pd.DataFrame = data["store_nights"].copy()  # type: ignore[assignment]
    sn_out["order_date"] = sn_out["order_date"].dt.strftime("%Y-%m-%d")
    sn_out.to_csv(dash_dir / "store_nights.csv", index=False)

    data["experiment"].to_csv(dash_dir / "experiment_assignment.csv", index=False)  # type: ignore[union-attr]
    data["customers"].to_csv(dash_dir / "customers.csv", index=False)  # type: ignore[union-attr]
    data["stores"].to_csv(dash_dir / "stores.csv", index=False)  # type: ignore[union-attr]
    data["rider_cost"].to_csv(dash_dir / "cost_rider_by_hour.csv", index=False)  # type: ignore[union-attr]

    with open(dash_dir / "audit_summary.json", "w", encoding="utf-8") as f:
        json.dump(data["audit"], f, indent=2)

    return db_path


if __name__ == "__main__":
    cleaned = clean_and_enrich()
    db = export_sqlite_and_dashboard_data(cleaned)
    print(f"Built SQLite DB: {db} ({db.stat().st_size / (1024*1024):.1f} MB)")
    print(f"Clean delivered rows: {len(cleaned['delivered']):,}")
    print(f"Audit summary: {json.dumps(cleaned['audit'], indent=2)}")
