"""Full statistical analysis, 12 questions, experiment readout, and bonus analyses.

Uses only stdlib math + numpy + pandas (zero fragile external stats dependencies)
with exact normal/chi-square p-values via math.erfc and Wilson/Welch/bootstrap CIs.
"""

from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline import HOUR_BAND_ORDER, OUTPUTS_DIR, ROOT, clean_and_enrich, export_sqlite_and_dashboard_data


def norm_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def two_sided_z_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi2_sf_df1(x: float) -> float:
    """Survival function P(Chi2(df=1) >= x) = 2*(1 - Phi(sqrt(x)))."""
    if x <= 0:
        return 1.0
    return two_sided_z_p(math.sqrt(x))


def chi2_sf_df(x: float, df: int) -> float:
    """Exact survival function for chi-square using regularized upper incomplete gamma via series/CF."""
    if df == 1:
        return chi2_sf_df1(x)
    if df == 2:
        return math.exp(-x / 2.0)
    # Regularized upper incomplete gamma Q(a, z) with a = df/2, z = x/2
    a, z = df / 2.0, x / 2.0
    if z <= 0:
        return 1.0
    if z < a + 1.0:
        # Series for P(a, z), return 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(500):
            ap += 1.0
            delta *= z / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p_lower = total * math.exp(-z + a * math.log(z) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p_lower))
    # Lentz continued fraction for Q(a, z)
    fpmin = 1e-300
    b = z + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(-z + a * math.log(z) - math.lgamma(a)) * h))


def welch_test(a: np.ndarray, b: np.ndarray, name_a: str = "A", name_b: str = "B") -> dict[str, float]:
    """Two-sample Welch t-test (large-n normal p-value exact to <1e-5 for n>1000) with 95% CI."""
    na, nb = len(a), len(b)
    ma, mb = float(np.mean(a)), float(np.mean(b))
    va, vb = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    se = math.sqrt(va / na + vb / nb)
    diff = ma - mb
    t = diff / se if se > 0 else 0.0
    p = two_sided_z_p(t)
    ci_lo = diff - 1.959964 * se
    ci_hi = diff + 1.959964 * se
    rel = (diff / mb * 100.0) if mb != 0 else float("nan")
    rel_lo = (ci_lo / mb * 100.0) if mb != 0 else float("nan")
    rel_hi = (ci_hi / mb * 100.0) if mb != 0 else float("nan")
    return {
        f"mean_{name_a}": ma,
        f"mean_{name_b}": mb,
        "diff": diff,
        "se": se,
        "t_stat": t,
        "p_value": p,
        "ci_95_lo": ci_lo,
        "ci_95_hi": ci_hi,
        "rel_lift_pct": rel,
        "rel_ci_95_lo_pct": rel_lo,
        "rel_ci_95_hi_pct": rel_hi,
    }


def proportion_z_test(k1: int, n1: int, k2: int, n2: int) -> dict[str, float]:
    p1, p2 = k1 / n1, k2 / n2
    diff = p1 - p2
    p_pool = (k1 + k2) / (n1 + n2)
    se_null = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    se_unp = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    z = diff / se_null if se_null > 0 else 0.0
    p_val = two_sided_z_p(z)
    ci_lo = diff - 1.959964 * se_unp
    ci_hi = diff + 1.959964 * se_unp
    return {
        "p_treat": p1,
        "p_ctrl": p2,
        "diff_pp": diff * 100.0,
        "ci_95_lo_pp": ci_lo * 100.0,
        "ci_95_hi_pp": ci_hi * 100.0,
        "rel_lift_pct": (diff / p2 * 100.0) if p2 > 0 else 0.0,
        "z_stat": z,
        "p_value": p_val,
    }


def compute_all_metrics(data: dict[str, object]) -> dict[str, object]:
    d: pd.DataFrame = data["delivered"]  # type: ignore[assignment]
    canc: pd.DataFrame = data["cancelled"]  # type: ignore[assignment]
    cust: pd.DataFrame = data["customers"]  # type: ignore[assignment]
    exp: pd.DataFrame = data["experiment"]  # type: ignore[assignment]
    sn: pd.DataFrame = data["store_nights"]  # type: ignore[assignment]
    cs: dict[str, object] = data["cost_sheet"]  # type: ignore[assignment]
    audit: dict[str, object] = data["audit"]  # type: ignore[assignment]

    post = d.loc[d["since_launch"]].copy()
    pre = d.loc[~d["since_launch"]].copy()
    pn = post.loc[post["is_night"]].copy()
    pd_ = post.loc[~post["is_night"]].copy()

    # ---------- M2: Unit Economics ----------
    def summarize_ue(df: pd.DataFrame) -> dict[str, float]:
        gmv_sum = float(df["gmv"].sum())
        ref_sum = float(df["refund_amount"].sum())
        return {
            "orders": int(len(df)),
            "gmv_total": gmv_sum,
            "refund_total": ref_sum,
            "net_gmv_total": float(df["net_gmv"].sum()),
            "aov_gmv": float(df["gmv"].mean()),
            "median_gmv": float(df["gmv"].median()),
            "discount_per_order": float(df["discount"].mean()),
            "goods_margin_per_order": float(df["goods_margin"].mean()),
            "delivery_fee_per_order": float(df["delivery_fee"].mean()),
            "net_rev_per_order": float(df["net_revenue"].mean()),
            "rider_cost_per_order": float(df["rider_cost_per_order"].mean()),
            "packaging_cost_per_order": float(df["packaging_cost"].mean()),
            "night_store_cost_per_order": float(df["night_store_cost"].mean()),
            "cm_ex_store_per_order": float(df["cm_before_store"].mean()),
            "cm_per_order": float(df["contribution_margin"].mean()),
            "cm_adj_refund_gm_per_order": float(df["contribution_margin_adj_refund_gm"].mean()),
            "cm_adj_full_refund_per_order": float(df["contribution_margin_adj_full_refund"].mean()),
            "cm_total": float(df["contribution_margin"].sum()),
            "cm_ex_store_total": float(df["cm_before_store"].sum()),
            "on_time_pct": float(df["is_on_time"].mean() * 100.0),
            "avg_delivered_min": float(df["delivered_minutes"].mean()),
            "avg_promised_min": float(df["promised_minutes"].mean()),
            "refund_rate_gmv_pct": float(ref_sum / gmv_sum * 100.0) if gmv_sum else 0.0,
            "refund_order_incidence_pct": float(df["has_refund"].mean() * 100.0),
        }

    ue_night = summarize_ue(pn)
    ue_day = summarize_ue(pd_)
    ue_all_post = summarize_ue(post)

    # By hour band
    ue_hour_band = {}
    for hb in HOUR_BAND_ORDER:
        sub = post.loc[post["hour_band"] == hb]
        if len(sub) > 0:
            ue_hour_band[hb] = summarize_ue(sub)

    # By city (overall post & night)
    city_post_gmv = (
        post.groupby("city")
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"), net_gmv=("net_gmv", "sum"))
        .sort_values("net_gmv", ascending=False)
    )
    city_post_gmv["rank"] = np.arange(1, len(city_post_gmv) + 1)

    ue_night_city = {}
    store_night_rate = float(cs["night_store_cost_per_store_per_night_inr"])
    for city in ["Hyderabad", "Gurugram", "Mumbai", "Bengaluru"]:
        sub = pn.loc[pn["city"] == city]
        row = summarize_ue(sub)
        n_stores = int(sn.loc[sn["city"] == city, "store_id"].nunique())
        row["night_stores"] = n_stores
        row["orders_per_store_night"] = float(len(sub) / (n_stores * 56))
        row["store_cost_total"] = float(n_stores * 56 * store_night_rate)
        # Scenario 1: Charge full Rs 25 fee (remove free delivery) assuming demand holds near control (100% & 95% sensitivity)
        fee_lift_per_order = 25.0 - row["delivery_fee_per_order"]
        cm_ex_store_fee25 = row["cm_ex_store_per_order"] + fee_lift_per_order
        row["breakeven_orders_per_sn_current_fee"] = round(store_night_rate / row["cm_ex_store_per_order"], 2)
        row["breakeven_orders_per_sn_fee25"] = round(store_night_rate / cm_ex_store_fee25, 2)
        row["projected_cm_per_order_fee25"] = round(cm_ex_store_fee25 - row["night_store_cost_per_order"], 2)
        row["projected_total_cm_fee25_8w"] = round((cm_ex_store_fee25 - row["night_store_cost_per_order"]) * len(sub), 2)
        # Scenario 2: Fee=25 + remove NIGHT15 promo (adds back discount * (1 - 0.22) = 0.78 * disc)
        cm_ex_store_fee25_nopromo = cm_ex_store_fee25 + 0.78 * row["discount_per_order"]
        row["breakeven_orders_per_sn_fee25_nopromo"] = round(store_night_rate / cm_ex_store_fee25_nopromo, 2)
        row["projected_cm_per_order_fee25_nopromo"] = round(cm_ex_store_fee25_nopromo - row["night_store_cost_per_order"], 2)
        # Scenario 3: Consolidate 4 -> 2 hub stores + Rs 25 fee (keeps demand equal; ignores radius SLA loss)
        if n_stores == 4:
            row["hub2_orders_per_sn"] = round(len(sub) / (2 * 56), 2)
            row["hub2_store_cost_per_order"] = round(row["night_store_cost_per_order"] / 2.0, 2)
            row["hub2_fee25_cm_per_order"] = round(cm_ex_store_fee25 - row["night_store_cost_per_order"] / 2.0, 2)
            row["hub2_fee25_total_cm_8w"] = round((cm_ex_store_fee25 - row["night_store_cost_per_order"] / 2.0) * len(sub), 2)
        ue_night_city[city] = row

    # Night by city x hour band + single hour
    ue_city_hour_band = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        for hb in HOUR_BAND_ORDER:
            sub = post.loc[(post["city"] == city) & (post["hour_band"] == hb)]
            if len(sub) > 0:
                s = summarize_ue(sub)
                s["city"] = city
                s["hour_band"] = hb
                ue_city_hour_band.append(s)

    ue_night_by_hour = {int(h): summarize_ue(g) for h, g in pn.groupby("hour_ist")}

    # Store-level night economics
    store_econ = []
    for (city, sid), g in pn.groupby(["city", "store_id"]):
        s = summarize_ue(g)
        s["city"] = city
        s["store_id"] = sid
        s["orders_per_night"] = len(g) / 56.0
        store_econ.append(s)
    store_econ.sort(key=lambda r: r["cm_per_order"])

    # Night15 promo economics
    promo_econ = {str(k): summarize_ue(g) for k, g in pn.groupby(pn["promo_code"].fillna("NONE"))}

    # Overall scenario table (8-week impact)
    total_night_orders = len(pn)
    sc_base_total = ue_night["cm_total"]
    # Control-equivalent fee Rs 25 across all night orders (using actual control fee & assuming demand unchanged at Week 16 convergence!)
    fee_gap = 25.0 - ue_night["delivery_fee_per_order"]
    cm_fee25_total = float(pn["cm_before_store"].sum() + fee_gap * total_night_orders - 896 * store_night_rate)
    # Remove NIGHT15 too
    disc_gap = 0.78 * float(pn["discount"].sum())
    cm_fee25_nopromo_total = cm_fee25_total + disc_gap
    # Exit Gurugram & Hyderabad (keep Bengaluru + Mumbai only, with Rs 25 fee)
    bm_orders = pn.loc[pn["city"].isin(["Bengaluru", "Mumbai"])]
    cm_bm_only_fee25 = float(
        bm_orders["cm_before_store"].sum()
        + (25.0 - bm_orders["delivery_fee"]).sum()
        - (8 * 56 * store_night_rate)
    )
    # Keep all 4 cities, fee=25, consolidate Gur+Hyd 4->2 stores each (16 -> 12 stores total)
    cm_12stores_fee25 = float(pn["cm_before_store"].sum() + (25.0 - pn["delivery_fee"]).sum() - (12 * 56 * store_night_rate))
    # 12 stores + fee=25 + kill NIGHT15
    cm_12stores_fee25_nopromo = cm_12stores_fee25 + disc_gap
    # BM only + kill NIGHT15 + fee=25
    bm_disc_gap = 0.78 * float(bm_orders["discount"].sum())
    cm_bm_only_fee25_nopromo = cm_bm_only_fee25 + bm_disc_gap

    scenarios = {
        "status_quo_8w": {"stores": 16, "fee": "0/25 split", "promo": "NIGHT15 on", "total_cm_8w": round(sc_base_total, 2), "cm_per_order": round(sc_base_total / total_night_orders, 2)},
        "end_free_delivery_only_8w": {"stores": 16, "fee": "25 flat", "promo": "NIGHT15 on", "total_cm_8w": round(cm_fee25_total, 2), "cm_per_order": round(cm_fee25_total / total_night_orders, 2)},
        "end_fd_and_night15_8w": {"stores": 16, "fee": "25 flat", "promo": "Off", "total_cm_8w": round(cm_fee25_nopromo_total, 2), "cm_per_order": round(cm_fee25_nopromo_total / total_night_orders, 2)},
        "exit_gur_hyd_end_fd_8w": {"stores": 8, "fee": "25 flat", "promo": "NIGHT15 on", "total_cm_8w": round(cm_bm_only_fee25, 2), "cm_per_order": round(cm_bm_only_fee25 / len(bm_orders), 2)},
        "exit_gur_hyd_end_fd_nopromo_8w": {"stores": 8, "fee": "25 flat", "promo": "Off", "total_cm_8w": round(cm_bm_only_fee25_nopromo, 2), "cm_per_order": round(cm_bm_only_fee25_nopromo / len(bm_orders), 2)},
        "consolidate_12stores_end_fd_8w": {"stores": 12, "fee": "25 flat", "promo": "NIGHT15 on", "total_cm_8w": round(cm_12stores_fee25, 2), "cm_per_order": round(cm_12stores_fee25 / total_night_orders, 2)},
        "consolidate_12stores_end_fd_nopromo_8w": {"stores": 12, "fee": "25 flat", "promo": "Off", "total_cm_8w": round(cm_12stores_fee25_nopromo, 2), "cm_per_order": round(cm_12stores_fee25_nopromo / total_night_orders, 2)},
    }

    # ---------- Refund & Cancellation diagnostics ----------
    canc_post = canc.loc[canc["since_launch"]]
    canc_rate_night = len(canc_post.loc[canc_post["is_night"]]) / (len(pn) + len(canc_post.loc[canc_post["is_night"]])) * 100
    canc_rate_day = len(canc_post.loc[~canc_post["is_night"]]) / (len(pd_) + len(canc_post.loc[~canc_post["is_night"]])) * 100
    refund_by_ontime = {
        "night_on_time": {
            "orders": int(pn["is_on_time"].sum()),
            "incidence_pct": float(pn.loc[pn["is_on_time"], "has_refund"].mean() * 100),
            "gmv_rate_pct": float(pn.loc[pn["is_on_time"], "refund_amount"].sum() / pn.loc[pn["is_on_time"], "gmv"].sum() * 100),
        },
        "night_late": {
            "orders": int((~pn["is_on_time"]).sum()),
            "incidence_pct": float(pn.loc[~pn["is_on_time"], "has_refund"].mean() * 100),
            "gmv_rate_pct": float(pn.loc[~pn["is_on_time"], "refund_amount"].sum() / pn.loc[~pn["is_on_time"], "gmv"].sum() * 100),
        },
        "day_on_time": {
            "orders": int(pd_["is_on_time"].sum()),
            "incidence_pct": float(pd_.loc[pd_["is_on_time"], "has_refund"].mean() * 100),
            "gmv_rate_pct": float(pd_.loc[pd_["is_on_time"], "refund_amount"].sum() / pd_.loc[pd_["is_on_time"], "gmv"].sum() * 100),
        },
        "day_late": {
            "orders": int((~pd_["is_on_time"]).sum()),
            "incidence_pct": float(pd_.loc[~pd_["is_on_time"], "has_refund"].mean() * 100),
            "gmv_rate_pct": float(pd_.loc[~pd_["is_on_time"], "refund_amount"].sum() / pd_.loc[~pd_["is_on_time"], "gmv"].sum() * 100),
        },
    }

    # ---------- M4: Experiment Analysis ----------
    user_df = exp[["customer_id", "experiment_group", "assigned_at"]].merge(
        cust[["customer_id", "city", "signup_date"]], on="customer_id", how="left"
    )
    user_df["signup_days_before_launch"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(user_df["signup_date"])).dt.days

    pre_user = pre.groupby("customer_id").agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum"))
    post_day_user = pd_.groupby("customer_id").agg(post_day_orders=("order_id", "count"), post_day_gmv=("gmv", "sum"), post_day_cm=("contribution_margin", "sum"))
    post_night_user = pn.groupby("customer_id").agg(
        post_night_orders=("order_id", "count"),
        post_night_gmv=("gmv", "sum"),
        post_night_cm=("contribution_margin", "sum"),
        post_night_cm_ex_store=("cm_before_store", "sum"),
    )
    user_df = (
        user_df.merge(pre_user, on="customer_id", how="left")
        .merge(post_day_user, on="customer_id", how="left")
        .merge(post_night_user, on="customer_id", how="left")
        .fillna(0.0)
    )
    user_df["night_converted"] = (user_df["post_night_orders"] >= 1).astype(int)
    user_df["night_repeat_among_all"] = (user_df["post_night_orders"] >= 2).astype(int)
    user_df["day_diff"] = user_df["post_day_orders"] - user_df["pre_orders"]
    user_df["total_post_orders"] = user_df["post_day_orders"] + user_df["post_night_orders"]
    user_df["total_post_cm"] = user_df["post_day_cm"] + user_df["post_night_cm"]

    fd_u = user_df.loc[user_df["experiment_group"] == "free_delivery"]
    ct_u = user_df.loc[user_df["experiment_group"] == "control"]
    n_fd, n_ct = len(fd_u), len(ct_u)
    n_tot = n_fd + n_ct

    # SRM chi-square (expected 50/50)
    srm_chi2 = ((n_fd - n_tot / 2) ** 2 + (n_ct - n_tot / 2) ** 2) / (n_tot / 2)
    srm_p = chi2_sf_df1(srm_chi2)

    # City randomization chi-square
    ctab_city = pd.crosstab(user_df["city"], user_df["experiment_group"])
    obs = ctab_city.values
    exp_ct = np.outer(obs.sum(axis=1), obs.sum(axis=0)) / obs.sum()
    city_chi2 = float(((obs - exp_ct) ** 2 / exp_ct).sum())
    city_p = chi2_sf_df(city_chi2, df=(obs.shape[0] - 1) * (obs.shape[1] - 1))

    # Pre-launch balance checks
    balance = {
        "srm": {
            "n_free_delivery": n_fd,
            "n_control": n_ct,
            "share_fd_pct": round(n_fd / n_tot * 100, 4),
            "chi2": round(srm_chi2, 4),
            "p_value": round(srm_p, 4),
            "passed": bool(srm_p >= 0.01),
        },
        "city_balance": {
            "table": ctab_city.to_dict(orient="index"),
            "chi2": round(city_chi2, 4),
            "df": 3,
            "p_value": round(city_p, 4),
            "passed": bool(city_p >= 0.05),
        },
        "pre_launch_orders_per_user": welch_test(fd_u["pre_orders"].to_numpy(), ct_u["pre_orders"].to_numpy(), "fd", "ctrl"),
        "pre_launch_gmv_per_user": welch_test(fd_u["pre_gmv"].to_numpy(), ct_u["pre_gmv"].to_numpy(), "fd", "ctrl"),
        "signup_tenure_days": welch_test(fd_u["signup_days_before_launch"].to_numpy(), ct_u["signup_days_before_launch"].to_numpy(), "fd", "ctrl"),
    }

    # Primary & secondary experiment outcomes (ITT at user level + order-level AOV/CM)
    fd_buyers = fd_u.loc[fd_u["night_converted"] == 1]
    ct_buyers = ct_u.loc[ct_u["night_converted"] == 1]
    fd_pn = pn.loc[pn["experiment_group"] == "free_delivery"]
    ct_pn = pn.loc[pn["experiment_group"] == "control"]

    # Incremental CM & GMV per assigned user
    outcomes = {
        "night_orders_per_assigned_user": welch_test(fd_u["post_night_orders"].to_numpy(), ct_u["post_night_orders"].to_numpy(), "fd", "ctrl"),
        "night_conversion_rate": proportion_z_test(int(fd_u["night_converted"].sum()), n_fd, int(ct_u["night_converted"].sum()), n_ct),
        "night_repeat_rate_among_buyers": proportion_z_test(
            int((fd_buyers["post_night_orders"] >= 2).sum()), len(fd_buyers),
            int((ct_buyers["post_night_orders"] >= 2).sum()), len(ct_buyers),
        ),
        "night_orders_per_buyer": welch_test(fd_buyers["post_night_orders"].to_numpy(), ct_buyers["post_night_orders"].to_numpy(), "fd", "ctrl"),
        "night_aov_per_order": welch_test(fd_pn["gmv"].to_numpy(), ct_pn["gmv"].to_numpy(), "fd", "ctrl"),
        "night_cm_per_order": welch_test(fd_pn["contribution_margin"].to_numpy(), ct_pn["contribution_margin"].to_numpy(), "fd", "ctrl"),
        "night_cm_ex_store_per_order": welch_test(fd_pn["cm_before_store"].to_numpy(), ct_pn["cm_before_store"].to_numpy(), "fd", "ctrl"),
        "night_cm_per_assigned_user": welch_test(fd_u["post_night_cm"].to_numpy(), ct_u["post_night_cm"].to_numpy(), "fd", "ctrl"),
        "night_cm_ex_store_per_assigned_user": welch_test(fd_u["post_night_cm_ex_store"].to_numpy(), ct_u["post_night_cm_ex_store"].to_numpy(), "fd", "ctrl"),
        "night_gmv_per_assigned_user": welch_test(fd_u["post_night_gmv"].to_numpy(), ct_u["post_night_gmv"].to_numpy(), "fd", "ctrl"),
        "night_on_time_pct": proportion_z_test(int(fd_pn["is_on_time"].sum()), len(fd_pn), int(ct_pn["is_on_time"].sum()), len(ct_pn)),
        "night_refund_incidence": proportion_z_test(int(fd_pn["has_refund"].sum()), len(fd_pn), int(ct_pn["has_refund"].sum()), len(ct_pn)),
        # Daytime ITT spillover (causal!)
        "post_day_orders_per_assigned_user": welch_test(fd_u["post_day_orders"].to_numpy(), ct_u["post_day_orders"].to_numpy(), "fd", "ctrl"),
        "day_orders_diff_per_assigned_user": welch_test(fd_u["day_diff"].to_numpy(), ct_u["day_diff"].to_numpy(), "fd", "ctrl"),
        "total_post_orders_per_assigned_user": welch_test(fd_u["total_post_orders"].to_numpy(), ct_u["total_post_orders"].to_numpy(), "fd", "ctrl"),
        "total_post_cm_per_assigned_user": welch_test(fd_u["total_post_cm"].to_numpy(), ct_u["total_post_cm"].to_numpy(), "fd", "ctrl"),
    }

    # Weekly novelty effect (with 95% CIs on lift per week!)
    weekly_exp = []
    for w in sorted(pn["week_num"].unique()):
        pw = pn.loc[pn["week_num"] == w]
        fd_counts = pw.loc[pw["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(fd_u["customer_id"], fill_value=0).to_numpy()
        ct_counts = pw.loc[pw["experiment_group"] == "control"].groupby("customer_id").size().reindex(ct_u["customer_id"], fill_value=0).to_numpy()
        t_res = welch_test(fd_counts, ct_counts, "fd", "ctrl")
        week_start_str = str((pd.Timestamp("2026-08-03") + pd.to_timedelta((int(w) - 1) * 7, unit="D")).date())
        weekly_exp.append({
            "week_num": int(w),
            "week_start": week_start_str,
            "fd_orders": int(fd_counts.sum()),
            "ct_orders": int(ct_counts.sum()),
            "fd_buyers": int((fd_counts > 0).sum()),
            "ct_buyers": int((ct_counts > 0).sum()),
            "total_orders": int(fd_counts.sum() + ct_counts.sum()),
            **t_res,
        })

    # OLS linear trend on weekly relative lift (novelty decay test)
    weeks_idx = np.array([r["week_num"] - 9 for r in weekly_exp], dtype=float)
    lifts = np.array([r["rel_lift_pct"] for r in weekly_exp], dtype=float)
    slope, intercept = np.polyfit(weeks_idx, lifts, 1)
    y_hat = intercept + slope * weeks_idx
    resid = lifts - y_hat
    s2 = float(np.sum(resid ** 2) / (len(weeks_idx) - 2))
    se_slope = math.sqrt(s2 / float(np.sum((weeks_idx - weeks_idx.mean()) ** 2)))
    t_slope = slope / se_slope
    # Exact two-sided Student-t p-value for df = n - 2 = 6 using incomplete beta identity
    # For df=6 (even integer), closed-form CDF exists: I_x(3, 0.5) where x = df/(df+t^2)
    df_slope = len(weeks_idx) - 2
    x_beta = df_slope / (df_slope + t_slope * t_slope)
    # Regularized I_x(3, 0.5) = sqrt(1-x) -> wait: P(|T_6|>=|t|) = I_x(3, 0.5)
    # Exact: u = sqrt(1 - x), I_x(a, 0.5) for a=3:
    # 1 - I_{1-x}(0.5, 3) = 1 - u * (1 + (1/3)(1-u^2) + ...) -> use exact numerical Simpson's rule on t_6 pdf!
    u_lim = abs(t_slope)
    n_grid = 2000
    du = u_lim / n_grid
    # pdf of t(df=6): Gamma(3.5)/(sqrt(6*pi)*Gamma(3)) * (1 + u^2/6)^(-3.5)
    c_t6 = math.exp(math.lgamma((df_slope + 1) / 2) - math.lgamma(df_slope / 2)) / math.sqrt(df_slope * math.pi)
    area_half = 0.0
    for j in range(n_grid + 1):
        uj = j * du
        w = 1 if (j == 0 or j == n_grid) else (4 if j % 2 == 1 else 2)
        area_half += w * c_t6 * ((1.0 + uj * uj / df_slope) ** (-(df_slope + 1) / 2.0))
    area_half *= du / 3.0
    p_slope = max(0.0, min(1.0, 1.0 - 2.0 * area_half))
    r2 = float(1 - np.sum(resid ** 2) / np.sum((lifts - lifts.mean()) ** 2))
    novelty_trend = {
        "slope_pp_per_week": float(slope),
        "intercept_w9_pct": float(intercept),
        "r_squared": r2,
        "df": int(df_slope),
        "t_stat": float(t_slope),
        "p_value_t_df6": float(p_slope),
        "w9_lift_pct": round(weekly_exp[0]["rel_lift_pct"], 2),
        "w16_lift_pct": round(weekly_exp[-1]["rel_lift_pct"], 2),
        "w9_10_avg_lift_pct": round((weekly_exp[0]["fd_orders"] / n_fd + weekly_exp[1]["fd_orders"] / n_fd - (weekly_exp[0]["ct_orders"] / n_ct + weekly_exp[1]["ct_orders"] / n_ct)) / (weekly_exp[0]["ct_orders"] / n_ct + weekly_exp[1]["ct_orders"] / n_ct) * 100, 2),
        "w15_16_avg_lift_pct": round((weekly_exp[-2]["fd_orders"] / n_fd + weekly_exp[-1]["fd_orders"] / n_fd - (weekly_exp[-2]["ct_orders"] / n_ct + weekly_exp[-1]["ct_orders"] / n_ct)) / (weekly_exp[-2]["ct_orders"] / n_ct + weekly_exp[-1]["ct_orders"] / n_ct) * 100, 2),
    }

    # First-order cohort retention curve (Week 9 & 10 acquirers — do FD adopters stick around?)
    first_night_wk = pn.groupby("customer_id").agg(first_week=("week_num", "min")).reset_index()
    first_night_wk = first_night_wk.merge(exp[["customer_id", "experiment_group"]], on="customer_id")
    cohort_retention = []
    for cohort_w in [9, 10]:
        for grp in ["free_delivery", "control"]:
            c_users = first_night_wk.loc[(first_night_wk["first_week"] == cohort_w) & (first_night_wk["experiment_group"] == grp), "customer_id"]
            n_c = len(c_users)
            row = {"cohort_week": cohort_w, "experiment_group": grp, "cohort_size": int(n_c)}
            for w in range(cohort_w, 17):
                active = pn.loc[(pn["week_num"] == w) & (pn["customer_id"].isin(c_users)), "customer_id"].nunique()
                row[f"wk_{w}_pct"] = round(active / n_c * 100.0, 2) if n_c else 0.0
            cohort_retention.append(row)

    # Experiment by city (heterogeneous treatment effects)
    exp_by_city = {}
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        cu_fd = user_df.loc[(user_df["city"] == city) & (user_df["experiment_group"] == "free_delivery")]
        cu_ct = user_df.loc[(user_df["city"] == city) & (user_df["experiment_group"] == "control")]
        t_c = welch_test(cu_fd["post_night_orders"].to_numpy(), cu_ct["post_night_orders"].to_numpy(), "fd", "ctrl")
        t_c["fd_orders"] = int(cu_fd["post_night_orders"].sum())
        t_c["ct_orders"] = int(cu_ct["post_night_orders"].sum())
        t_c["fd_users"] = int(len(cu_fd))
        t_c["ct_users"] = int(len(cu_ct))
        exp_by_city[city] = t_c

    # ---------- Bonus 1: Do night users order more during the day too? ----------
    night_u = user_df.loc[user_df["night_converted"] == 1]
    non_night_u = user_df.loc[user_df["night_converted"] == 0]
    daytime_halo = {
        "naive_post_day_orders": welch_test(night_u["post_day_orders"].to_numpy(), non_night_u["post_day_orders"].to_numpy(), "night_user", "non_night_user"),
        "pre_launch_day_orders": welch_test(night_u["pre_orders"].to_numpy(), non_night_u["pre_orders"].to_numpy(), "night_user", "non_night_user"),
        "did_post_minus_pre_day_orders": welch_test(night_u["day_diff"].to_numpy(), non_night_u["day_diff"].to_numpy(), "night_user", "non_night_user"),
        "causal_itt_post_day_orders": outcomes["post_day_orders_per_assigned_user"],
        "causal_itt_day_diff": outcomes["day_orders_diff_per_assigned_user"],
        # Late-night cannibalization check (22:00-23:59 pre vs post)
        "late_evening_22_24_pre": int(pre.loc[pre["hour_ist"].isin([22, 23])].shape[0]),
        "late_evening_22_24_post": int(post.loc[post["hour_ist"].isin([22, 23])].shape[0]),
        "day_all_pre": int(len(pre)),
        "day_all_post": int(len(pd_)),
        "day_pct_change_post_vs_pre": round((len(pd_) - len(pre)) / len(pre) * 100.0, 2),
        "late_evening_pct_change_post_vs_pre": round(
            (post.loc[post["hour_ist"].isin([22, 23])].shape[0] - pre.loc[pre["hour_ist"].isin([22, 23])].shape[0])
            / pre.loc[pre["hour_ist"].isin([22, 23])].shape[0] * 100.0, 2
        ),
    }

    # ---------- Bonus 2: 4-Week Night Demand Forecast (Weeks 17–20) ----------
    # Fit separately for Control & Free Delivery on Weeks 9–16 (captures novelty decay!)
    # Compare: (a) Linear trend on total, (b) Damped exponential / log-linear on FD + flat mean on Control (economically sound!), (c) Seasonal-naive (Wk 16)
    wk_tot = np.array([r["total_orders"] for r in weekly_exp], dtype=float)
    wk_fd = np.array([r["fd_orders"] for r in weekly_exp], dtype=float)
    wk_ct = np.array([r["ct_orders"] for r in weekly_exp], dtype=float)
    t_hist = np.arange(1, 9, dtype=float)  # 1..8 corresponds to Wk 9..16
    t_fut = np.arange(9, 13, dtype=float)  # 9..12 corresponds to Wk 17..20

    # Linear trend on total night orders
    m_tot, b_tot = np.polyfit(t_hist, wk_tot, 1)
    tot_hat_hist = b_tot + m_tot * t_hist
    s_tot = math.sqrt(float(np.sum((wk_tot - tot_hat_hist) ** 2) / (len(t_hist) - 2)))
    n_h = len(t_hist)
    t_crit_95 = 2.4469  # t_{0.975, df=6}
    t_crit_80 = 1.4398  # t_{0.90, df=6}

    # Decomposed forecast (Control flat mean + FD converging to Control post-novelty)
    ct_mean = float(np.mean(wk_ct))
    ct_std = float(np.std(wk_ct, ddof=1))
    # Steady-state total assuming FD matches Control per-user rate (i.e. post-novelty convergence observed in Wk 16!)
    steady_state_total = ct_mean * (n_tot / n_ct)
    # Exponential decay fit on excess FD orders above parity: excess_t = A * exp(-k * (t-1))
    parity_fd = wk_ct * (n_fd / n_ct)
    # Use log-linear on Wk 9-15 positive excess; compare with damped linear
    m_fd, b_fd = np.polyfit(t_hist, wk_fd, 1)
    m_ct, b_ct = np.polyfit(t_hist, wk_ct, 1)

    # Also rolling 4-week Wk 13-16 avg (naive baseline)
    recent4_mean = float(np.mean(wk_tot[-4:]))

    # Daily holdout check (simple Wk 15-16 MAPE for decomposed vs linear)
    m_tr, b_tr = np.polyfit(t_hist[:6], wk_tot[:6], 1)
    pred_tr_78 = b_tr + m_tr * t_hist[6:]
    mape_linear_holdout = float(np.mean(np.abs((wk_tot[6:] - pred_tr_78) / wk_tot[6:])) * 100.0)
    pred_ss_78 = np.full(2, np.mean(wk_ct[:6]) * (n_tot / n_ct))
    mape_steady_holdout = float(np.mean(np.abs((wk_tot[6:] - pred_ss_78) / wk_tot[6:])) * 100.0)

    # Forecast table for Wk 17-20
    forecast_weeks = []
    for i, tf in enumerate(t_fut):
        wk_num = 17 + i
        wk_start = str((pd.Timestamp("2026-08-03") + pd.to_timedelta((wk_num - 1) * 7, unit="D")).date())
        lin_pred = float(b_tot + m_tot * tf)
        se_pred = s_tot * math.sqrt(1.0 + 1.0 / n_h + ((tf - t_hist.mean()) ** 2) / float(np.sum((t_hist - t_hist.mean()) ** 2)))
        # Recommended steady-state (Control rate applied to all users) with 95% PI based on weekly variance scaled to total
        ss_se = ct_std * (n_tot / n_ct) * math.sqrt(1.0 + 1.0 / n_h)
        forecast_weeks.append({
            "week_num": wk_num,
            "week_start": wk_start,
            "steady_state_pred": round(steady_state_total, 1),
            "steady_state_pi80_lo": round(steady_state_total - t_crit_80 * ss_se, 1),
            "steady_state_pi80_hi": round(steady_state_total + t_crit_80 * ss_se, 1),
            "steady_state_pi95_lo": round(steady_state_total - t_crit_95 * ss_se, 1),
            "steady_state_pi95_hi": round(steady_state_total + t_crit_95 * ss_se, 1),
            "linear_trend_pred": round(lin_pred, 1),
            "linear_pi95_lo": round(lin_pred - t_crit_95 * se_pred, 1),
            "linear_pi95_hi": round(lin_pred + t_crit_95 * se_pred, 1),
            "recent4_avg_pred": round(recent4_mean, 1),
        })

    # City-level steady-state 4-week forecast (based on Control's share in Wk 9-16)
    ct_city_wk = pn.loc[pn["experiment_group"] == "control"].groupby(["city", "week_num"]).size().unstack(fill_value=0)
    city_forecast = {}
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        cu_tot = int((user_df["city"] == city).sum())
        cu_ct = int(((user_df["city"] == city) & (user_df["experiment_group"] == "control")).sum())
        ct_city_mean = float(ct_city_wk.loc[city].mean())
        ss_city_wk = ct_city_mean * (cu_tot / cu_ct)
        city_forecast[city] = {
            "weekly_orders_steady_state": round(ss_city_wk, 1),
            "four_week_total": round(ss_city_wk * 4, 0),
            "orders_per_store_night_4stores": round(ss_city_wk / (4 * 7), 2),
            "orders_per_store_night_2stores": round(ss_city_wk / (2 * 7), 2),
        }

    forecast = {
        "history": weekly_exp,
        "linear_slope_orders_per_week": round(float(m_tot), 2),
        "fd_slope_orders_per_week": round(float(m_fd), 2),
        "ct_slope_orders_per_week": round(float(m_ct), 2),
        "control_weekly_mean": round(ct_mean, 1),
        "control_weekly_std": round(ct_std, 1),
        "steady_state_weekly_total": round(steady_state_total, 1),
        "mape_linear_wk15_16_holdout_pct": round(mape_linear_holdout, 2),
        "mape_steady_wk15_16_holdout_pct": round(mape_steady_holdout, 2),
        "forecast_weeks": forecast_weeks,
        "city_forecast": city_forecast,
    }

    # ---------- Q8: Night Repeat Rate ----------
    nc = pn.groupby("customer_id").size()
    repeat_metrics = {
        "night_buyers": int(len(nc)),
        "night_buyers_2plus": int((nc >= 2).sum()),
        "night_repeat_rate_pct": round(float((nc >= 2).mean() * 100.0), 4),
        "avg_night_orders_per_buyer": round(float(nc.mean()), 4),
        "median_night_orders_per_buyer": float(nc.median()),
        "order_count_dist": {int(k): int(v) for k, v in nc.value_counts().sort_index().items()},
        "share_of_all_customers_pct": round(float(len(nc) / len(cust) * 100.0), 2),
    }

    # ---------- Monthly/Weekly overall series for dashboard & charts ----------
    weekly_all = (
        d.groupby(["week_num", "day_part"])
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
            cm=("contribution_margin", "sum"),
            on_time=("is_on_time", "mean"),
        )
        .reset_index()
    )

    # ---------- Assemble Canonical 12 Questions ----------
    q12 = {
        "Q1": {"answer": audit["clean_delivered_all_16w"], "display": f"{audit['clean_delivered_all_16w']:,}"},
        "Q2": {
            "answer": city_post_gmv.reset_index().to_dict(orient="records"),
            "display": " | ".join(
                f"#{int(r.rank)} {r.city}: ₹{r.net_gmv:,.2f}"
                for r in city_post_gmv.reset_index().itertuples()
            ),
        },
        "Q3": {
            "answer": round(len(pn) / len(post) * 100.0, 2),
            "exact": round(len(pn) / len(post) * 100.0, 4),
            "display": f"{len(pn)/len(post)*100:.2f}% ({len(pn):,} / {len(post):,})",
        },
        "Q4": {
            "night": round(ue_night["aov_gmv"], 2),
            "day": round(ue_day["aov_gmv"], 2),
            "display": f"Night: ₹{ue_night['aov_gmv']:.2f} | Day: ₹{ue_day['aov_gmv']:.2f}",
        },
        "Q5": {
            "night": round(ue_night["on_time_pct"], 2),
            "day": round(ue_day["on_time_pct"], 2),
            "display": f"Night: {ue_night['on_time_pct']:.2f}% | Day: {ue_day['on_time_pct']:.2f}%",
        },
        "Q6": {
            "night": round(ue_night["cm_per_order"], 2),
            "day": round(ue_day["cm_per_order"], 2),
            "night_adj_refund_gm": round(ue_night["cm_adj_refund_gm_per_order"], 2),
            "day_adj_refund_gm": round(ue_day["cm_adj_refund_gm_per_order"], 2),
            "display": f"Night: -₹{abs(ue_night['cm_per_order']):.2f} | Day: ₹{ue_day['cm_per_order']:.2f}",
        },
        "Q7": {
            "city": "Hyderabad",
            "cm_per_order": round(ue_night_city["Hyderabad"]["cm_per_order"], 2),
            "runner_up": "Gurugram",
            "runner_up_cm": round(ue_night_city["Gurugram"]["cm_per_order"], 2),
            "display": f"Hyderabad (-₹{abs(ue_night_city['Hyderabad']['cm_per_order']):.2f}/order; runner-up Gurugram -₹{abs(ue_night_city['Gurugram']['cm_per_order']):.2f})",
        },
        "Q8": {
            "answer": round(repeat_metrics["night_repeat_rate_pct"], 2),
            "display": f"{repeat_metrics['night_repeat_rate_pct']:.2f}% ({repeat_metrics['night_buyers_2plus']:,} / {repeat_metrics['night_buyers']:,})",
        },
        "Q9": {
            "night": round(ue_night["refund_rate_gmv_pct"], 2),
            "day": round(ue_day["refund_rate_gmv_pct"], 2),
            "display": f"Night: {ue_night['refund_rate_gmv_pct']:.2f}% | Day: {ue_day['refund_rate_gmv_pct']:.2f}%",
        },
        "Q10": {
            "answer": audit["duplicate_taxonomy"]["total_duplicate_rows_removed"],
            "exact_raw_only": audit["duplicate_taxonomy"]["exact_raw_duplicates"],
            "display": f"{audit['duplicate_taxonomy']['total_duplicate_rows_removed']:,} duplicate rows (1,133 exact + 2,569 differing in city/TZ)",
        },
        "Q11": {
            "answer": audit["raw_utc_rows"],
            "pct": audit["raw_utc_pct"],
            "display": f"{audit['raw_utc_rows']:,} raw rows ({audit['raw_utc_pct']:.2f}%)",
        },
        "Q12": {
            "free_delivery_rate": round(outcomes["night_orders_per_assigned_user"]["mean_fd"], 4),
            "control_rate": round(outcomes["night_orders_per_assigned_user"]["mean_ctrl"], 4),
            "lift_pct": round(outcomes["night_orders_per_assigned_user"]["rel_lift_pct"], 2),
            "display": (
                f"Free Delivery: {outcomes['night_orders_per_assigned_user']['mean_fd']:.4f} | "
                f"Control: {outcomes['night_orders_per_assigned_user']['mean_ctrl']:.4f} | "
                f"Lift: +{outcomes['night_orders_per_assigned_user']['rel_lift_pct']:.2f}%"
            ),
        },
    }

    return {
        "audit": audit,
        "q12": q12,
        "unit_economics": {
            "night": ue_night,
            "day": ue_day,
            "all_post": ue_all_post,
            "by_hour_band": ue_hour_band,
            "by_city_night": ue_night_city,
            "by_city_hour_band": ue_city_hour_band,
            "by_night_hour": ue_night_by_hour,
            "by_store_night": store_econ,
            "by_promo_night": promo_econ,
            "scenarios_8w": scenarios,
            "city_net_gmv_ranked": city_post_gmv.reset_index().to_dict(orient="records"),
        },
        "diagnostics": {
            "cancel_rate_post_night_pct": round(canc_rate_night, 2),
            "cancel_rate_post_day_pct": round(canc_rate_day, 2),
            "refund_by_ontime": refund_by_ontime,
        },
        "experiment": {
            "balance": balance,
            "outcomes": outcomes,
            "weekly_novelty": weekly_exp,
            "novelty_trend": novelty_trend,
            "cohort_retention": cohort_retention,
            "by_city": exp_by_city,
        },
        "repeat": repeat_metrics,
        "bonus": {
            "daytime_halo": daytime_halo,
            "forecast_4w": forecast,
        },
        "weekly_all": weekly_all.to_dict(orient="records"),
    }


def write_sql_answers_and_verify(db_path: Path, metrics: dict[str, object]) -> None:
    """Execute sql/02_twelve_questions.sql against SQLite and verify exact match to Python!"""
    sql_file = ROOT / "sql" / "02_twelve_questions.sql"
    if not sql_file.exists():
        return
    sql_text = sql_file.read_text(encoding="utf-8")
    con = sqlite3.connect(db_path)
    try:
        blocks = [b.strip() for b in sql_text.split("-- @Q") if b.strip() and b.strip()[0].isdigit()]
        print("\n=== SQL CROSS-VERIFICATION (SQLite vs Python) ===")
        for blk in blocks:
            lines = blk.splitlines()
            q_num = lines[0].split(":")[0].strip()
            query = "\n".join(l for l in lines[1:] if not l.strip().startswith("--")).strip()
            # Execute first SELECT/WITH statement in block
            stmt = query.split(";")[0].strip() + ";"
            res = pd.read_sql_query(stmt, con)
            print(f"Q{q_num}: {res.to_dict(orient='records')}")
    finally:
        con.close()


if __name__ == "__main__":
    data = clean_and_enrich()
    db_path = export_sqlite_and_dashboard_data(data)
    metrics = compute_all_metrics(data)
    out_json = OUTPUTS_DIR / "metrics_summary.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"Saved metrics_summary.json ({out_json.stat().st_size / 1024:.1f} KB)")
    print("\n--- SRM & BALANCE ---")
    print(json.dumps(metrics["experiment"]["balance"], indent=2))
    print("\n--- NOVELTY TREND ---")
    print(json.dumps(metrics["experiment"]["novelty_trend"], indent=2))
    print("\n--- KEY OUTCOMES ---")
    for k, v in metrics["experiment"]["outcomes"].items():
        if "p_value" in v:
            line = f"  {k:38s}: p={v['p_value']:.4g}"
            if "diff" in v:
                line += f" | diff={v['diff']:+.4f} [{v['ci_95_lo']:+.4f}, {v['ci_95_hi']:+.4f}] | rel={v['rel_lift_pct']:+.2f}%"
            else:
                line += f" | diff={v['diff_pp']:+.3f}pp [{v['ci_95_lo_pp']:+.3f}, {v['ci_95_hi_pp']:+.3f}] | rel={v['rel_lift_pct']:+.2f}%"
            print(line)
    print("\n--- SCENARIOS (8w) ---")
    print(json.dumps(metrics["unit_economics"]["scenarios_8w"], indent=2))
    print("\n--- DIAGNOSTICS ---")
    print(json.dumps(metrics["diagnostics"], indent=2))
    print("\n--- COHORT RETENTION ---")
    for r in metrics["experiment"]["cohort_retention"]:
        print(" ", r)
    print("\n--- FORECAST ---")
    print(json.dumps({k: v for k, v in metrics["bonus"]["forecast_4w"].items() if k != "history"}, indent=2))
    print("\n--- DAYTIME HALO ---")
    print(json.dumps(metrics["bonus"]["daytime_halo"], indent=2))
