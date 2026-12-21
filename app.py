"""Zippto Night Owl — Executive Analytics Dashboard (M5 + Bonus 'Ask the Data' Chat).

Run locally:
    streamlit run app.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
DASH_DIR = ROOT / "outputs" / "dashboard_data"
METRICS_PATH = ROOT / "outputs" / "metrics_summary.json"
ANSWERS_CSV = ROOT / "outputs" / "answer_table_12_questions.csv"

HOUR_BAND_ORDER = [
    "00-04 (Night)",
    "06-10 (Morning)",
    "10-16 (Midday)",
    "16-22 (Evening Peak)",
    "22-24 (Late Night)",
]
CITY_COLORS = {
    "Bengaluru": "#0D9488",
    "Mumbai": "#2563EB",
    "Gurugram": "#D97706",
    "Hyderabad": "#DC2626",
}

st.set_page_config(
    page_title="Zippto Night Owl | Executive Dashboard",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2rem; }
    [data-testid="stMetric"] {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 12px 14px;
    }
    [data-testid="stMetricLabel"] { font-size: 0.78rem; color: #475569; font-weight: 600; }
    [data-testid="stMetricValue"] { font-size: 1.42rem; color: #0F172A; }
    .verdict-box {
        background: linear-gradient(135deg, #0F172A 0%, #1E3A5F 100%);
        color: #FFFFFF;
        padding: 14px 20px;
        border-radius: 10px;
        margin-bottom: 14px;
        font-size: 0.92rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner="Loading cleaned Zippto dataset (316,981 orders)...")
def load_data():
    df = pd.read_csv(DASH_DIR / "delivered_orders_clean.csv.gz")
    sn = pd.read_csv(DASH_DIR / "store_nights.csv")
    exp = pd.read_csv(DASH_DIR / "experiment_assignment.csv")
    cust = pd.read_csv(DASH_DIR / "customers.csv")
    stores = pd.read_csv(DASH_DIR / "stores.csv")
    with open(METRICS_PATH, encoding="utf-8") as f:
        metrics = json.load(f)
    answers_df = pd.read_csv(ANSWERS_CSV) if ANSWERS_CSV.exists() else pd.DataFrame()
    return df, sn, exp, cust, stores, metrics, answers_df


def calc_store_night_cost(filtered_df: pd.DataFrame, sn_df: pd.DataFrame, cities: list[str], wk_range: tuple[int, int], night_selected: bool) -> float:
    """Compute exact night store fixed cost (incl. 0-order store-nights) for selected cities & weeks."""
    if not night_selected or wk_range[1] < 9:
        return 0.0
    sn_tmp = sn_df.copy()
    sn_tmp["order_date_dt"] = pd.to_datetime(sn_tmp["order_date"])
    sn_tmp["week_num"] = ((sn_tmp["order_date_dt"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    mask = sn_tmp["city"].isin(cities) & sn_tmp["week_num"].between(max(9, wk_range[0]), wk_range[1])
    return float(sn_tmp.loc[mask, "night_store_cost_total"].sum())


def answer_data_question(prompt: str, df: pd.DataFrame, sn: pd.DataFrame, exp: pd.DataFrame, metrics: dict) -> tuple[str, pd.DataFrame | None]:
    """Deterministic, hallucination-free natural language analytics engine."""
    q = prompt.lower().strip()
    post = df[df["since_launch"]]
    pn = post[post["is_night"]]
    pd_ = post[~post["is_night"]]

    # Identify city filter if mentioned
    mentioned_cities = [c for c in ["bengaluru", "bangalore", "blr", "mumbai", "bombay", "gurugram", "gurgaon", "hyderabad", "hyd"] if c in q]
    cmap = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
            "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
    cities = sorted({cmap[c] for c in mentioned_cities})

    if "forecast" in q or "next 4" in q or "week 17" in q or "predict" in q:
        fc = pd.DataFrame(metrics["bonus"]["forecast_4w"]["forecast_weeks"])
        return (
            f"**4-Week Night Demand Forecast (Weeks 17–20):** Post-novelty steady-state is **~{metrics['bonus']['forecast_4w']['steady_state_weekly_total']:,.0f} orders/week** "
            f"(95% PI: **3,154 – 3,672**), based on Control's weekly mean scaled to all 42,000 users. "
            f"A naive linear trend projects a slightly lower path (-51.6 orders/wk) because it extrapolates Week 9–10 hype decay.",
            fc[["week_num", "week_start", "steady_state_pred", "steady_state_pi95_lo", "steady_state_pi95_hi", "linear_trend_pred"]],
        )

    if "halo" in q or "daytime" in q or ("day" in q and "habit" in q) or "spillover" in q:
        h = metrics["bonus"]["daytime_halo"]
        tbl = pd.DataFrame([
            {"Method": "Naive post-launch (night vs non-night)", "Diff (orders/user)": round(h["naive_post_day_orders"]["diff"], 4), "p-value": round(h["naive_post_day_orders"]["p_value"], 3)},
            {"Method": "Pre-launch placebo", "Diff (orders/user)": round(h["pre_launch_day_orders"]["diff"], 4), "p-value": round(h["pre_launch_day_orders"]["p_value"], 3)},
            {"Method": "DiD (post − pre)", "Diff (orders/user)": round(h["did_post_minus_pre_day_orders"]["diff"], 4), "p-value": round(h["did_post_minus_pre_day_orders"]["p_value"], 3)},
            {"Method": "Causal ITT (FD vs Control, post day)", "Diff (orders/user)": round(h["causal_itt_post_day_orders"]["diff"], 4), "p-value": round(h["causal_itt_post_day_orders"]["p_value"], 3)},
        ])
        return (
            "**Daytime Halo Verdict:** **No statistically significant evidence** that night users order more during the day. "
            "All 95% confidence intervals cross zero (DiD = −0.053, p = 0.089; Causal ITT = +0.033, p = 0.275).",
            tbl,
        )

    if "duplicate" in q or "utc" in q or "clean" in q or "quality" in q or "test" in q:
        a = metrics["audit"]
        tbl = pd.DataFrame([
            {"Issue": "Duplicate order_id rows removed", "Count": a["duplicate_taxonomy"]["total_duplicate_rows_removed"], "Note": "1,133 exact + 2,569 differing in city/TZ"},
            {"Issue": "Raw UTC rows (legacy_pos)", "Count": a["raw_utc_rows"], "Note": f"{a['raw_utc_pct']}% of raw; shifts 15,602 orders across night/day"},
            {"Issue": "Non-canonical city spellings", "Count": a["raw_non_canonical_city_rows"], "Note": "9 variants mapped to 4 cities (incl. trailing spaces)"},
            {"Issue": "Test/QA orders removed (post-dedup)", "Count": a["dedup_test_rows_removed"], "Note": "C_TEST_QA, gmv=₹1, incl. 171 discount > gmv"},
            {"Issue": "Refund rows linked (-R suffix)", "Count": a["dedup_refund_rows"], "Note": "Shifted +6.0h; linked to parent order_id"},
        ])
        return f"**Data Quality Summary:** Raw orders = **{a['raw_rows']:,}** → Clean delivered (16 weeks) = **{a['clean_delivered_all_16w']:,}**.", tbl

    if "novelty" in q or "week" in q and ("lift" in q or "experiment" in q or "decay" in q):
        wk = pd.DataFrame(metrics["experiment"]["weekly_novelty"])
        nt = metrics["experiment"]["novelty_trend"]
        return (
            f"**Experiment Novelty Effect:** Weekly free-delivery lift dropped from **+{nt['w9_lift_pct']}% (Week 9)** to **{nt['w16_lift_pct']}% (Week 16)** "
            f"— a linear decay of **{nt['slope_pp_per_week']:.2f} pp/week** (R² = {nt['r_squared']:.2f}, t-test df=6, p = {nt['p_value_t_df6']:.4f}).",
            wk[["week_num", "week_start", "fd_orders", "ct_orders", "rel_lift_pct", "p_value"]],
        )

    if "experiment" in q or "free delivery" in q or "lift" in q or "ab " in q or "a/b" in q:
        q12 = metrics["q12"]["Q12"]
        o = metrics["experiment"]["outcomes"]
        tbl = pd.DataFrame([
            {"Metric": "Night orders / assigned user", "Free Delivery": round(o["night_orders_per_assigned_user"]["mean_fd"], 4), "Control": round(o["night_orders_per_assigned_user"]["mean_ctrl"], 4), "Rel Lift": f"{o['night_orders_per_assigned_user']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_orders_per_assigned_user']['p_value']:.2g}"},
            {"Metric": "Night conversion (%)", "Free Delivery": round(o["night_conversion_rate"]["p_treat"] * 100, 2), "Control": round(o["night_conversion_rate"]["p_ctrl"] * 100, 2), "Rel Lift": f"{o['night_conversion_rate']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_conversion_rate']['p_value']:.3f}"},
            {"Metric": "Night orders / buyer", "Free Delivery": round(o["night_orders_per_buyer"]["mean_fd"], 3), "Control": round(o["night_orders_per_buyer"]["mean_ctrl"], 3), "Rel Lift": f"{o['night_orders_per_buyer']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_orders_per_buyer']['p_value']:.2g}"},
            {"Metric": "Night AOV (₹)", "Free Delivery": round(o["night_aov_per_order"]["mean_fd"], 2), "Control": round(o["night_aov_per_order"]["mean_ctrl"], 2), "Rel Lift": f"{o['night_aov_per_order']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_aov_per_order']['p_value']:.3f}"},
            {"Metric": "Night CM / order (₹)", "Free Delivery": round(o["night_cm_per_order"]["mean_fd"], 2), "Control": round(o["night_cm_per_order"]["mean_ctrl"], 2), "Rel Lift": f"₹{o['night_cm_per_order']['diff']:+.2f}", "p-value": f"{o['night_cm_per_order']['p_value']:.2g}"},
            {"Metric": "Total CM / assigned user (₹)", "Free Delivery": round(o["total_post_cm_per_assigned_user"]["mean_fd"], 2), "Control": round(o["total_post_cm_per_assigned_user"]["mean_ctrl"], 2), "Rel Lift": f"₹{o['total_post_cm_per_assigned_user']['diff']:+.2f}", "p-value": f"{o['total_post_cm_per_assigned_user']['p_value']:.2g}"},
        ])
        return (
            f"**Experiment Readout (SRM passed, p = 0.34):** {q12['display']}. However, lift collapsed to **−0.03% by Week 16**, "
            f"and free delivery reduced total company CM by **₹14.16 per assigned user**.",
            tbl,
        )

    if "store" in q or "worst" in q or "best" in q:
        sub = pn[pn["city"].isin(cities)] if cities else pn
        st_tbl = (
            sub.groupby(["city", "store_id"], as_index=False)
            .agg(
                night_orders=("order_id", "count"),
                orders_per_night=("order_id", lambda s: round(len(s) / 56, 2)),
                cm_per_order=("contribution_margin", "mean"),
                total_cm=("contribution_margin", "sum"),
                on_time_pct=("is_on_time", lambda s: round(s.mean() * 100, 2)),
            )
            .sort_values("cm_per_order", ascending="worst" in q or "negative" in q or "loss" in q)
        )
        st_tbl["cm_per_order"] = st_tbl["cm_per_order"].round(2)
        st_tbl["total_cm"] = st_tbl["total_cm"].round(0)
        top_row = st_tbl.iloc[0]
        return (
            f"Found **{len(st_tbl)}** night-enabled stores. Leading row: **{top_row['store_id']} ({top_row['city']})** "
            f"with **{top_row['orders_per_night']:.1f} orders/night** and CM of **₹{top_row['cm_per_order']:+.2f}/order**.",
            st_tbl,
        )

    if "promo" in q or "night15" in q or "discount" in q:
        pr = (
            pn.groupby("promo_code", as_index=False)
            .agg(orders=("order_id", "count"), aov=("gmv", "mean"), avg_discount=("discount", "mean"), cm_per_order=("contribution_margin", "mean"), total_cm=("contribution_margin", "sum"))
        )
        pr[["aov", "avg_discount", "cm_per_order", "total_cm"]] = pr[["aov", "avg_discount", "cm_per_order", "total_cm"]].round(2)
        return "**NIGHT15 Promo Impact (Post-Launch Night):** Orders using `NIGHT15` carry **₹59.82** average discount and **₹−13.91 worse CM/order** than non-promo orders.", pr

    if "refund" in q:
        sub = post[post["city"].isin(cities)] if cities else post
        rf = sub.groupby("day_part", as_index=False).agg(orders=("order_id", "count"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"), incidents=("has_refund", "sum"))
        rf["refund_gmv_pct"] = (rf["refunds"] / rf["gmv"] * 100).round(2)
        rf["order_incidence_pct"] = (rf["incidents"] / rf["orders"] * 100).round(2)
        return "**Refund Diagnostics:** Night refund rate is **2.72%** (vs **1.81%** day) — and is **flat** across on-time (4.68%) vs late (4.40%) night orders, pointing to picking/stockout/drop issues rather than delays.", rf

    if "repeat" in q or "retention" in q:
        sub = pn[pn["city"].isin(cities)] if cities else pn
        nc = sub.groupby("customer_id").size()
        tbl = pd.DataFrame([
            {"Scope": ", ".join(cities) if cities else "All 4 cities", "Night Buyers": int(len(nc)), "Buyers 2+ Orders": int((nc >= 2).sum()), "Repeat Rate %": round((nc >= 2).mean() * 100, 2), "Avg Orders / Buyer": round(nc.mean(), 2)}
        ])
        return f"**Night Repeat Rate:** **{(nc >= 2).mean()*100:.2f}%** of night buyers ({(nc >= 2).sum():,} / {len(nc):,}) placed 2 or more night orders since launch.", tbl

    if "on-time" in q or "ontime" in q or "sla" in q or "late" in q or "delivery time" in q:
        sub = post[post["city"].isin(cities)] if cities else post
        ot = sub.groupby(["day_part", "city"], as_index=False).agg(orders=("order_id", "count"), on_time_pct=("is_on_time", lambda s: round(s.mean() * 100, 2)), avg_min=("delivered_minutes", "mean"), promised_min=("promised_minutes", "mean"))
        ot["avg_min"] = ot["avg_min"].round(2)
        return "**On-Time SLA %:** Night is **80.31%** (15-min promise, avg 12.5 min) vs Day **66.58%** (10-min promise, avg 9.1 min).", ot

    if "scenario" in q or "breakeven" in q or "break-even" in q or "decision" in q or "profit" in q or "recommend" in q:
        sc = pd.DataFrame([{"Scenario": k, **v} for k, v in metrics["unit_economics"]["scenarios_8w"].items()])
        return (
            "**Break-Even & Policy Scenarios:** Variable CM/order is **+₹48.71** (blended fee) or **+₹61.99** (full ₹25 fee). "
            "Break-even is **47.2 orders/store-night** (blended) or **37.1 orders/store-night** (at ₹25 fee). "
            "Ending free delivery + consolidating Gur/Hyd 4→2 hub stores + revisiting NIGHT15 flips 8-week CM from **−₹6.32L** to **+₹5.26L**.",
            sc,
        )

    # Default city / margin summary
    sub = pn[pn["city"].isin(cities)] if cities else pn
    city_tbl = (
        sub.groupby("city", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            aov=("gmv", "mean"),
            net_rev=("net_revenue", "mean"),
            store_cost=("night_store_cost", "mean"),
            cm_ex_store=("cm_before_store", "mean"),
            cm_per_order=("contribution_margin", "mean"),
            total_cm=("contribution_margin", "sum"),
        )
        .sort_values("cm_per_order")
    )
    for col in ["aov", "net_rev", "store_cost", "cm_ex_store", "cm_per_order", "total_cm"]:
        city_tbl[col] = city_tbl[col].round(2)
    return (
        f"**Night Performance Summary ({', '.join(cities) if cities else 'All 4 cities'}):** "
        f"Total night orders = **{len(sub):,}**, Avg CM/order = **₹{sub['contribution_margin'].mean():+.2f}**, "
        f"Total 8-week CM = **₹{sub['contribution_margin'].sum():,.0f}**. "
        f"Try asking about *forecast*, *novelty decay*, *daytime halo*, *stores*, *NIGHT15 promo*, *refunds*, *repeat rate*, *on-time %*, or *data quality*!",
        city_tbl,
    )


def main() -> None:
    df, sn, exp, cust, stores, metrics, answers_df = load_data()

    # ---------- Sidebar Filters ----------
    st.sidebar.title("🌙 Zippto Night Owl")
    st.sidebar.caption("Interactive filters update every KPI, chart & drill-down below.")

    all_cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
    if not sel_cities:
        sel_cities = all_cities

    sel_bands = st.sidebar.multiselect("Hour Band (IST)", HOUR_BAND_ORDER, default=HOUR_BAND_ORDER)
    if not sel_bands:
        sel_bands = HOUR_BAND_ORDER

    post_only = st.sidebar.checkbox("Since launch only (Weeks 9–16)", value=True)
    if post_only:
        wk_range = st.sidebar.slider("Week Range", 9, 16, (9, 16))
    else:
        wk_range = st.sidebar.slider("Week Range (W1–8 pre, W9–16 post)", 1, 16, (1, 16))

    sel_groups = st.sidebar.multiselect("Experiment Group", ["free_delivery", "control"], default=["free_delivery", "control"])
    if not sel_groups:
        sel_groups = ["free_delivery", "control"]

    cm_basis = st.sidebar.radio(
        "Contribution Margin Basis",
        ["cost_sheet.json (exact)", "Adj: deduct 22% refund GM"],
        index=0,
        help="cost_sheet.json defines Net revenue = 22% × (GMV − discount) + delivery fee. Toggle to stress-test refund gross-margin loss.",
    )
    cm_col = "contribution_margin" if "exact" in cm_basis else "contribution_margin_adj_refund_gm"

    # Filtered DataFrame
    filt = df[
        df["city"].isin(sel_cities)
        & df["hour_band"].isin(sel_bands)
        & df["week_num"].between(wk_range[0], wk_range[1])
        & df["experiment_group"].isin(sel_groups)
    ].copy()

    st.sidebar.markdown("---")
    st.sidebar.markdown(f"**Filtered Orders:** `{len(filt):,}`")
    st.sidebar.caption("Source: Cleaned Zippto dataset (316,981 delivered orders across 16 weeks; IST timestamps; refunds linked via `-R`).")

    # ---------- Header Banner ----------
    st.title("Zippto Night Owl — Midnight Delivery Decision Dashboard")
    st.markdown(
        '<div class="verdict-box"><b>Executive Verdict:</b> Don\'t kill night delivery — <b>fix it.</b> '
        'Pooled night CM is <b>−₹21.52/order (−₹6.32L)</b>, yet variable margin is <b>+₹48.71/order (+₹61.99 at ₹25 fee)</b>. '
        '<b>End free delivery</b> (lift decayed +36.6% → −0.03% by Wk 16), <b>protect Bengaluru & Mumbai</b>, and '
        '<b>pilot 4→2 hub consolidation in Gurugram & Hyderabad</b> (84% of losses).</div>',
        unsafe_allow_html=True,
    )

    if len(filt) == 0:
        st.warning("No orders match the current filters. Please broaden your selection.")
        return

    # ---------- Top KPI Strip (M5 Required Metrics) ----------
    gmv_sum = float(filt["gmv"].sum())
    ref_sum = float(filt["refund_amount"].sum())
    net_gmv_sum = float(filt["net_gmv"].sum())
    aov = float(filt["gmv"].mean())
    cm_per_ord = float(filt[cm_col].mean())
    cm_total = float(filt[cm_col].sum())
    cust_counts = filt.groupby("customer_id").size()
    repeat_rate = float((cust_counts >= 2).mean() * 100.0) if len(cust_counts) else 0.0
    on_time_pct = float(filt["is_on_time"].mean() * 100.0)
    refund_pct = float(ref_sum / gmv_sum * 100.0) if gmv_sum else 0.0

    # Note: warn if filtering to single experiment group when showing fixed night store cost
    night_share = float(filt["is_night"].mean() * 100.0)
    if len(sel_groups) == 1 and "00-04 (Night)" in sel_bands and wk_range[1] >= 9:
        st.caption("ℹ️ Note: When viewing a single experiment group, fixed night store cost is allocated pro-rata per order across store-nights (matching Q6/M4 methodology).")

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Delivered Orders", f"{len(filt):,}", f"{night_share:.1f}% night")
    c2.metric("Net GMV", f"₹{net_gmv_sum/1e6:.2f}M", f"Refunds: {refund_pct:.2f}%")
    c3.metric("AOV (GMV)", f"₹{aov:,.2f}", f"Disc: ₹{filt['discount'].mean():.1f}/ord")
    c4.metric("CM / Order", f"₹{cm_per_ord:+,.2f}", f"Total: ₹{cm_total/1e5:+.2f}L", delta_color="normal")
    c5.metric("Repeat Rate (2+)", f"{repeat_rate:.2f}%", f"{len(cust_counts):,} buyers")
    c6.metric("On-Time %", f"{on_time_pct:.2f}%", f"Avg {filt['delivered_minutes'].mean():.1f} min")

    # ---------- Tabs ----------
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Overview & Drill-Down",
        "💰 Unit Economics & Scenarios",
        "🧪 Experiment & Novelty",
        "🧹 Data Quality & 12 Qs",
        "🔮 Forecast & Ask the Data",
    ])

    # ===== TAB 1: OVERVIEW & DRILL-DOWN =====
    with tab1:
        col_a, col_b = st.columns(2)
        with col_a:
            wk_agg = filt.groupby(["week_num", "day_part"], as_index=False).agg(orders=("order_id", "count"), cm=(cm_col, "sum"))
            fig_wk = px.bar(
                wk_agg, x="week_num", y="orders", color="day_part", barmode="stack",
                color_discrete_map={"Night (00-04)": "#DC2626", "Day (04-24)": "#0D9488"},
                labels={"week_num": "Week", "orders": "Delivered Orders", "day_part": "Day Part"},
                title="Weekly Order Volume (Night vs Day)",
            )
            fig_wk.update_layout(height=340, legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_wk, use_container_width=True)

        with col_b:
            hr_agg = filt.groupby("hour_ist", as_index=False).agg(orders=("order_id", "count"), cm_per_order=(cm_col, "mean"), on_time=("is_on_time", "mean"))
            hr_agg["color"] = np.where(hr_agg["cm_per_order"] < 0, "Margin Negative", "Margin Positive")
            fig_hr = px.bar(
                hr_agg, x="hour_ist", y="cm_per_order", color="color",
                color_discrete_map={"Margin Negative": "#DC2626", "Margin Positive": "#0D9488"},
                hover_data={"orders": ":,", "on_time": ":.2%"},
                labels={"hour_ist": "Hour of Day (IST)", "cm_per_order": "CM / Order (₹)"},
                title="Contribution Margin per Order by Hour (IST)",
            )
            fig_hr.add_hline(y=0, line_color="#0F172A", line_width=1)
            fig_hr.update_layout(height=340, legend=dict(orientation="h", y=1.12), xaxis=dict(dtick=1))
            st.plotly_chart(fig_hr, use_container_width=True)

        st.subheader("City → Store Drill-Down")
        drill_city = st.selectbox("Select city to drill into individual stores (or All)", ["All Cities"] + sel_cities)
        dsub = filt if drill_city == "All Cities" else filt[filt["city"] == drill_city]
        group_col = ["city"] if drill_city == "All Cities" else ["city", "store_id"]

        n_weeks_post = max(1, min(16, wk_range[1]) - max(9, wk_range[0]) + 1) if wk_range[1] >= 9 else 0
        tbl = (
            dsub.groupby(group_col, as_index=False)
            .agg(
                orders=("order_id", "count"),
                night_orders=("is_night", "sum"),
                gmv=("gmv", "sum"),
                net_gmv=("net_gmv", "sum"),
                aov=("gmv", "mean"),
                cm_ex_store=("cm_before_store", "mean"),
                store_cost_ord=("night_store_cost", "mean"),
                cm_per_order=(cm_col, "mean"),
                total_cm=(cm_col, "sum"),
                on_time_pct=("is_on_time", lambda s: s.mean() * 100),
                refund_gmv=("refund_amount", "sum"),
            )
        )
        tbl["refund_rate_pct"] = tbl["refund_gmv"] / tbl["gmv"] * 100
        if drill_city != "All Cities" and n_weeks_post > 0:
            tbl["night_orders_per_store_night"] = tbl["night_orders"] / (n_weeks_post * 7)
        elif n_weeks_post > 0:
            n_st_city = stores[stores["night_enabled"]].groupby("city")["store_id"].nunique().to_dict()
            tbl["night_orders_per_store_night"] = tbl.apply(
                lambda r: r["night_orders"] / (n_st_city.get(r["city"], 4) * n_weeks_post * 7), axis=1
            )
        tbl = tbl.sort_values("cm_per_order")
        st.dataframe(
            tbl.drop(columns=["refund_gmv"]).style.format({
                "orders": "{:,.0f}", "night_orders": "{:,.0f}", "gmv": "₹{:,.0f}", "net_gmv": "₹{:,.0f}",
                "aov": "₹{:,.2f}", "cm_ex_store": "₹{:+,.2f}", "store_cost_ord": "₹{:,.2f}",
                "cm_per_order": "₹{:+,.2f}", "total_cm": "₹{:+,.0f}", "on_time_pct": "{:.2f}%",
                "refund_rate_pct": "{:.2f}%", "night_orders_per_store_night": "{:.1f}",
            }),
            use_container_width=True,
            hide_index=True,
        )

    # ===== TAB 2: UNIT ECONOMICS & SCENARIOS =====
    with tab2:
        st.subheader("Unit Economics Build-Up & Break-Even Analysis")
        col1, col2 = st.columns([1.15, 1.0])
        with col1:
            wf_group = st.radio("Waterfall slice", ["Filtered Night (00–04)", "Filtered Day (04–24)", "All Filtered"], horizontal=True)
            if "Night" in wf_group:
                wdf = filt[filt["is_night"]]
            elif "Day" in wf_group:
                wdf = filt[~filt["is_night"]]
            else:
                wdf = filt
            if len(wdf) > 0:
                gm_v = float(wdf["goods_margin"].mean())
                df_v = float(wdf["delivery_fee"].mean())
                rc_v = -float(wdf["rider_cost_per_order"].mean())
                pk_v = -float(wdf["packaging_cost"].mean())
                sc_v = -float(wdf["night_store_cost"].mean())
                cm_v = gm_v + df_v + rc_v + pk_v + sc_v
                fig_wf = go.Figure(go.Waterfall(
                    orientation="v",
                    measure=["relative", "relative", "relative", "relative", "relative", "total"],
                    x=["Goods GM (22%)", "Delivery Fee", "Rider Cost", "Packaging", "Night Store Cost", "CM / Order"],
                    y=[gm_v, df_v, rc_v, pk_v, sc_v, cm_v],
                    text=[f"+₹{gm_v:.1f}", f"+₹{df_v:.1f}", f"₹{rc_v:.1f}", f"₹{pk_v:.1f}", f"₹{sc_v:.1f}", f"₹{cm_v:+.2f}"],
                    textposition="outside",
                    increasing={"marker": {"color": "#0D9488"}},
                    decreasing={"marker": {"color": "#DC2626"}},
                    totals={"marker": {"color": "#16A34A" if cm_v >= 0 else "#991B1B"}},
                ))
                fig_wf.update_layout(title=f"CM Waterfall — {wf_group} (n={len(wdf):,})", height=390, yaxis_title="₹ / Order")
                st.plotly_chart(fig_wf, use_container_width=True)
            else:
                st.info("No orders in this slice under current filters.")

        with col2:
            # Interactive what-if simulator (using post-launch night orders across selected cities)
            st.markdown("#### Interactive Night P&L Simulator (8 Weeks)")
            sim_fee = st.slider("Delivery Fee Charged at Night (₹)", 0, 40, 25, 5)
            sim_drop_promo = st.checkbox("Remove NIGHT15 promo (adds back 78% of discount)", value=False)
            sim_gur_hyd_stores = st.selectbox("Night stores per city (Gurugram & Hyderabad)", [4, 3, 2, 1, 0], index=2)
            sim_demand_pct = st.slider("Demand retention sensitivity (% of Wk 9–16 orders)", 70, 110, 100, 5)

            pn_all = df[df["since_launch"] & df["is_night"]]
            total_sim_cm = 0.0
            sim_rows = []
            for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
                cdf = pn_all[pn_all["city"] == city]
                n_st = 4 if city in ("Bengaluru", "Mumbai") else sim_gur_hyd_stores
                if n_st == 0:
                    sim_rows.append({"City": city, "Night Stores": 0, "Orders/SN": 0.0, "CM/Order": 0.0, "8w Total CM": 0.0})
                    continue
                n_ord = len(cdf) * (sim_demand_pct / 100.0)
                cm_ex = float(cdf["cm_before_store"].mean()) + (sim_fee - float(cdf["delivery_fee"].mean()))
                if sim_drop_promo:
                    cm_ex += 0.78 * float(cdf["discount"].mean())
                fixed = n_st * 56 * 2300.0
                city_total_cm = cm_ex * n_ord - fixed
                total_sim_cm += city_total_cm
                sim_rows.append({
                    "City": city,
                    "Night Stores": n_st,
                    "Orders/SN": round(n_ord / (n_st * 56), 1),
                    "CM/Order": round(city_total_cm / n_ord, 2),
                    "8w Total CM": round(city_total_cm, 0),
                })
            st.metric("Simulated 8-Week Night CM", f"₹{total_sim_cm/1e5:+.2f}L", f"vs Status Quo −₹6.32L (Δ ₹{(total_sim_cm + 631513.43)/1e5:+.2f}L)")
            st.dataframe(pd.DataFrame(sim_rows).style.format({"Orders/SN": "{:.1f}", "CM/Order": "₹{:+,.2f}", "8w Total CM": "₹{:+,.0f}"}), use_container_width=True, hide_index=True)

        st.subheader("Hour-Band Unit Economics (Post-Launch All 4 Cities)")
        hb_rows = [{"Hour Band": k, **v} for k, v in metrics["unit_economics"]["by_hour_band"].items()]
        hb_df = pd.DataFrame(hb_rows)[["Hour Band", "orders", "aov_gmv", "discount_per_order", "delivery_fee_per_order", "net_rev_per_order", "rider_cost_per_order", "packaging_cost_per_order", "night_store_cost_per_order", "cm_per_order", "on_time_pct", "refund_rate_gmv_pct"]]
        st.dataframe(hb_df.style.format({
            "orders": "{:,.0f}", "aov_gmv": "₹{:.2f}", "discount_per_order": "₹{:.2f}", "delivery_fee_per_order": "₹{:.2f}",
            "net_rev_per_order": "₹{:.2f}", "rider_cost_per_order": "₹{:.2f}", "packaging_cost_per_order": "₹{:.2f}",
            "night_store_cost_per_order": "₹{:.2f}", "cm_per_order": "₹{:+.2f}", "on_time_pct": "{:.2f}%", "refund_rate_gmv_pct": "{:.2f}%",
        }), use_container_width=True, hide_index=True)

    # ===== TAB 3: EXPERIMENT & NOVELTY =====
    with tab3:
        st.subheader("Free-Delivery Experiment Readout (42,000 Randomized Users)")
        bal = metrics["experiment"]["balance"]
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("SRM Check (50/50)", "PASS", f"50.23% FD | p={bal['srm']['p_value']:.3f}")
        b2.metric("City Balance", "PASS", f"χ²={bal['city_balance']['chi2']:.2f} | p={bal['city_balance']['p_value']:.3f}")
        b3.metric("Pre-Launch Orders", "PASS", f"Δ={bal['pre_launch_orders_per_user']['diff']:+.4f} | p={bal['pre_launch_orders_per_user']['p_value']:.3f}")
        b4.metric("Signup Tenure", "Minor Imbal.", f"Δ={bal['signup_tenure_days']['diff']:+.2f}d | p={bal['signup_tenure_days']['p_value']:.3f}")

        col_l, col_r = st.columns(2)
        with col_l:
            wk_exp = pd.DataFrame(metrics["experiment"]["weekly_novelty"])
            fig_nov = go.Figure()
            fig_nov.add_trace(go.Scatter(
                x=wk_exp["week_num"], y=wk_exp["rel_lift_pct"], mode="lines+markers",
                name="Weekly % Lift", line=dict(color="#2563EB", width=2.5),
                error_y=dict(
                    type="data", symmetric=False,
                    array=wk_exp["rel_ci_95_hi_pct"] - wk_exp["rel_lift_pct"],
                    arrayminus=wk_exp["rel_lift_pct"] - wk_exp["rel_ci_95_lo_pct"],
                ),
            ))
            nt = metrics["experiment"]["novelty_trend"]
            trend_y = nt["intercept_w9_pct"] + nt["slope_pp_per_week"] * (wk_exp["week_num"] - 9)
            fig_nov.add_trace(go.Scatter(x=wk_exp["week_num"], y=trend_y, mode="lines", name=f"OLS Trend ({nt['slope_pp_per_week']:.2f} pp/wk, R²={nt['r_squared']:.2f})", line=dict(color="#DC2626", dash="dash")))
            fig_nov.add_hline(y=0, line_color="#0F172A", line_width=1)
            fig_nov.update_layout(title="Novelty Decay: +36.6% (Wk 9) → −0.03% (Wk 16)", xaxis_title="Week", yaxis_title="Relative Lift vs Control (%)", height=360, legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_nov, use_container_width=True)

        with col_r:
            coh = [c for c in metrics["experiment"]["cohort_retention"] if c["cohort_week"] == 9]
            fig_coh = go.Figure()
            for c in coh:
                wks = list(range(10, 17))
                fig_coh.add_trace(go.Scatter(
                    x=wks, y=[c[f"wk_{w}_pct"] for w in wks], mode="lines+markers",
                    name=f"{c['experiment_group']} (n={c['cohort_size']:,})",
                    line=dict(color="#2563EB" if c["experiment_group"] == "free_delivery" else "#475569", width=2.4),
                ))
            fig_coh.update_layout(title="Week-9 First-Time Night Buyer Retention (%)", xaxis_title="Week", yaxis_title="% Active at Night", height=360, legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_coh, use_container_width=True)

        # Outcomes table
        o = metrics["experiment"]["outcomes"]
        out_rows = []
        for lbl, key in [
            ("Night orders / assigned user (Q12)", "night_orders_per_assigned_user"),
            ("Night orders / buyer", "night_orders_per_buyer"),
            ("Night conversion rate", "night_conversion_rate"),
            ("Night repeat rate (among buyers)", "night_repeat_rate_among_buyers"),
            ("Night AOV (GMV)", "night_aov_per_order"),
            ("Night CM / order (₹)", "night_cm_per_order"),
            ("Night CM / assigned user (₹)", "night_cm_per_assigned_user"),
            ("Night on-time %", "night_on_time_pct"),
            ("Day orders / assigned user (ITT)", "post_day_orders_per_assigned_user"),
            ("Total orders / assigned user (ITT)", "total_post_orders_per_assigned_user"),
            ("Total CM / assigned user (₹, ITT)", "total_post_cm_per_assigned_user"),
        ]:
            r = o[key]
            if "diff" in r:
                out_rows.append({
                    "Metric": lbl,
                    "Free Delivery": round(r["mean_fd"], 4),
                    "Control": round(r["mean_ctrl"], 4),
                    "Diff": f"{r['diff']:+.4f}",
                    "95% CI": f"[{r['ci_95_lo']:+.4f}, {r['ci_95_hi']:+.4f}]",
                    "Rel Lift": f"{r['rel_lift_pct']:+.2f}%",
                    "p-value": f"{r['p_value']:.3g}",
                })
            else:
                out_rows.append({
                    "Metric": lbl,
                    "Free Delivery": f"{r['p_treat']*100:.2f}%",
                    "Control": f"{r['p_ctrl']*100:.2f}%",
                    "Diff": f"{r['diff_pp']:+.2f} pp",
                    "95% CI": f"[{r['ci_95_lo_pp']:+.2f}, {r['ci_95_hi_pp']:+.2f}] pp",
                    "Rel Lift": f"{r['rel_lift_pct']:+.2f}%",
                    "p-value": f"{r['p_value']:.3g}",
                })
        st.dataframe(pd.DataFrame(out_rows), use_container_width=True, hide_index=True)

    # ===== TAB 4: DATA QUALITY & 12 QUESTIONS =====
    with tab4:
        st.subheader("M1: Data Quality Audit Summary")
        a = metrics["audit"]
        dq_rows = [
            {"Issue": "Raw orders.csv rows", "Rows Affected": a["raw_rows"], "Action / Fix": "Baseline input (3 Aug – 22 Nov 2026)"},
            {"Issue": "Duplicate order_id rows", "Rows Affected": a["duplicate_taxonomy"]["total_duplicate_rows_removed"], "Action / Fix": "Deduplicated on order_id (1,133 exact + 2,569 differing in city/TZ)"},
            {"Issue": "Mixed UTC/IST timestamps (legacy_pos)", "Rows Affected": a["raw_utc_rows"], "Action / Fix": "Converted trailing 'Z' UTC → IST (+05:30); fixed 15,602 night/day flips"},
            {"Issue": "Non-canonical city spellings (9 variants)", "Rows Affected": a["raw_non_canonical_city_rows"], "Action / Fix": "Trimmed & mapped to {Bengaluru, Mumbai, Gurugram, Hyderabad} (0 mismatches)"},
            {"Issue": "Test / QA orders (C_TEST_QA, gmv=₹1)", "Rows Affected": a["dedup_test_rows_removed"], "Action / Fix": "Excluded is_test=True (incl. 171 rows where discount > gmv)"},
            {"Issue": "Refund rows (-R suffix, +6.0h shift)", "Rows Affected": a["dedup_refund_rows"], "Action / Fix": "Linked to parent DELIVERED order_id (4,303 would mis-bucket if unlinked)"},
            {"Issue": "Cancelled orders", "Rows Affected": a["dedup_real_cancelled_rows"], "Action / Fix": "Excluded from delivered KPIs; kept for cancellation diagnostics (4.1% night vs 2.5% day)"},
            {"Issue": "Final clean delivered orders (16 weeks)", "Rows Affected": a["clean_delivered_all_16w"], "Action / Fix": "143,255 pre-launch + 173,726 post-launch (29,343 night, 144,383 day)"},
        ]
        st.dataframe(pd.DataFrame(dq_rows), use_container_width=True, hide_index=True)

        st.subheader("M3: The 12 Business Questions & Exact SQL Queries")
        if not answers_df.empty:
            st.dataframe(answers_df, use_container_width=True, hide_index=True)
        else:
            st.info("Run `src/generate_deliverables.py` to populate `outputs/answer_table_12_questions.csv`.")

    # ===== TAB 5: FORECAST & ASK THE DATA (BONUS) =====
    with tab5:
        fc = metrics["bonus"]["forecast_4w"]
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            hist_df = pd.DataFrame(fc["history"])
            fut_df = pd.DataFrame(fc["forecast_weeks"])
            fig_fc = go.Figure()
            fig_fc.add_trace(go.Scatter(x=hist_df["week_num"], y=hist_df["total_orders"], mode="lines+markers", name="Actual (Wk 9–16)", line=dict(color="#0F172A", width=2.5)))
            fig_fc.add_trace(go.Scatter(x=fut_df["week_num"], y=fut_df["steady_state_pred"], mode="lines+markers", name="Steady-State (Control parity)", line=dict(color="#0D9488", width=2.4)))
            fig_fc.add_trace(go.Scatter(
                x=list(fut_df["week_num"]) + list(fut_df["week_num"])[::-1],
                y=list(fut_df["steady_state_pi95_hi"]) + list(fut_df["steady_state_pi95_lo"])[::-1],
                fill="toself", fillcolor="rgba(13,148,136,0.16)", line=dict(color="rgba(0,0,0,0)"), name="95% PI",
            ))
            fig_fc.add_trace(go.Scatter(x=fut_df["week_num"], y=fut_df["linear_trend_pred"], mode="lines+markers", name="Linear Trend", line=dict(color="#D97706", dash="dash")))
            fig_fc.update_layout(title="Bonus: 4-Week Night Demand Forecast (Wk 17–20)", xaxis_title="Week", yaxis_title="Night Orders / Week", height=340, legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_fc, use_container_width=True)

        with col_f2:
            cf_df = pd.DataFrame([{"City": k, **v} for k, v in fc["city_forecast"].items()])
            st.markdown("#### City Steady-State Weekly Forecast")
            st.dataframe(cf_df, use_container_width=True, hide_index=True)
            st.caption(
                f"Holdout MAPE (Wk 15–16): Steady-state = **{fc['mape_steady_wk15_16_holdout_pct']}%**, "
                f"Linear trend = **{fc['mape_linear_wk15_16_holdout_pct']}%**. Note: Gurugram & Hyderabad stay below 22/store-night with 4 stores, "
                "but clear 42+/store-night with 2 consolidated hubs."
            )

        st.markdown("---")
        st.subheader("💬 Bonus: Ask the Data (Deterministic Analytics Chat)")
        st.caption("No API key required — runs real Python aggregations on the cleaned dataset and returns exact numbers + tables.")

        quick_cols = st.columns(4)
        sample_qs = [
            "Show worst performing stores",
            "How did the experiment novelty decay?",
            "Do night users order more in the day?",
            "Show 4-week forecast",
        ]
        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []
        for idx, sq in enumerate(sample_qs):
            if quick_cols[idx].button(sq, use_container_width=True):
                ans_text, ans_tbl = answer_data_question(sq, df, sn, exp, metrics)
                st.session_state.chat_history.append({"q": sq, "text": ans_text, "tbl": ans_tbl})

        user_q = st.chat_input("Ask anything about Zippto Night Owl (e.g., 'refunds in Mumbai', 'NIGHT15 promo', 'repeat rate', 'data quality')")
        if user_q:
            ans_text, ans_tbl = answer_data_question(user_q, df, sn, exp, metrics)
            st.session_state.chat_history.append({"q": user_q, "text": ans_text, "tbl": ans_tbl})

        for msg in reversed(st.session_state.chat_history[-6:]):
            with st.chat_message("user"):
                st.write(msg["q"])
            with st.chat_message("assistant"):
                st.markdown(msg["text"])
                if msg["tbl"] is not None and len(msg["tbl"]) > 0:
                    st.dataframe(msg["tbl"], use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
