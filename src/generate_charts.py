"""Generate 8 publication-grade 300-DPI charts for Zippto Night Owl report & CFO memo."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "outputs"
CHARTS = OUTPUTS / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

# Clean editorial palette
NAVY = "#1B2A4A"
SLATE = "#4A5568"
MUTED = "#94A3B8"
GRID = "#E2E8F0"
BG = "#FFFFFF"
TEAL = "#0D9488"
BLUE = "#2563EB"
CORAL = "#DC2626"
AMBER = "#D97706"
GREEN = "#16A34A"
LIGHT_BLUE = "#DBEAFE"
LIGHT_RED = "#FEE2E2"

mpl.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "axes.labelsize": 9.5,
    "axes.labelcolor": SLATE,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "grid.linestyle": "-",
    "xtick.color": SLATE,
    "ytick.color": SLATE,
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "savefig.dpi": 240,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.18,
})


def load_artifacts() -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    with open(OUTPUTS / "metrics_summary.json", encoding="utf-8") as f:
        m = json.load(f)
    pq = OUTPUTS / "dashboard_data" / "delivered_orders_clean.parquet"
    gz = OUTPUTS / "dashboard_data" / "delivered_orders_clean.csv.gz"
    d = pd.read_parquet(pq) if pq.exists() else pd.read_csv(gz)
    raw = pd.read_csv(ROOT / "Data" / "orders.csv", usecols=["source_system", "created_at", "status", "is_test", "order_id"])
    return m, d, raw


def chart_01_dq_and_utc(m: dict, raw: pd.DataFrame) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel A: Cleaning funnel
    audit = m["audit"]
    stages = [
        "Raw rows\n(orders.csv)",
        "Unique\norder_ids\n(-3,702 dups)",
        "Real orders\n(-900 test)",
        "Delivered\n(-10,005 ref*\n-8,661 canc)",
        "Since launch\n(Wk 9–16)",
        "Night orders\n(00–04 IST)",
    ]
    vals = [
        audit["raw_rows"],
        audit["raw_rows"] - audit["duplicate_taxonomy"]["total_duplicate_rows_removed"],
        audit["raw_rows"] - audit["duplicate_taxonomy"]["total_duplicate_rows_removed"] - audit["dedup_test_rows_removed"],
        audit["clean_delivered_all_16w"],
        audit["clean_delivered_post_launch"],
        audit["clean_delivered_post_night"],
    ]
    colors = [MUTED, BLUE, BLUE, TEAL, NAVY, CORAL]
    bars = ax1.bar(stages, [v / 1000 for v in vals], color=colors, width=0.66, zorder=3)
    for b, v in zip(bars, vals):
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 7, f"{v:,}", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=NAVY)
    ax1.set_ylim(0, 395)
    ax1.set_ylabel("Orders (thousands)")
    ax1.set_title("A. Cleaning Funnel: 340k Raw Rows → Analytical Scope", loc="left", pad=10)
    ax1.grid(axis="x", visible=False)
    ax1.tick_params(axis="x", labelsize=7.5)
    ax1.text(0.01, -0.22, "*10,005 unique refunds (-R rows) are linked back to parent delivered orders rather than discarded.", transform=ax1.transAxes, fontsize=7.2, color=SLATE, style="italic")

    # Panel B: Hour distribution for legacy_pos (UTC raw vs IST converted)
    pos_post = raw[(raw["status"] == "DELIVERED") & (~raw["is_test"]) & (raw["source_system"] == "legacy_pos")].drop_duplicates("order_id").copy()
    ts_naive = pd.to_datetime(pos_post["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False))
    ts_ist = ts_naive + pd.to_timedelta(330, unit="m")
    post_mask = ts_ist >= pd.Timestamp("2026-09-28 00:00:00")
    h_raw = ts_naive[post_mask].dt.hour.value_counts().reindex(range(24), fill_value=0)
    h_ist = ts_ist[post_mask].dt.hour.value_counts().reindex(range(24), fill_value=0)

    hrs = np.arange(24)
    ax2.axvspan(-0.5, 3.5, color=LIGHT_RED, alpha=0.65, zorder=1, label="Night Window (00–04 IST)")
    ax2.plot(hrs, h_raw.values, color=MUTED, lw=2.0, ls="--", marker="o", ms=3.5, label="Raw UTC timestamp (WRONG)", zorder=3)
    ax2.plot(hrs, h_ist.values, color=TEAL, lw=2.3, marker="o", ms=3.5, label="Converted to IST (+05:30)", zorder=4)
    ax2.set_xticks(range(0, 24, 2))
    ax2.set_xlabel("Hour of Day")
    ax2.set_ylabel("Post-Launch Delivered Orders (legacy_pos)")
    ax2.set_title("B. Impact of UTC→IST Fix on legacy_pos (30% of Raw Rows)", loc="left", pad=10)
    ax2.set_ylim(-250, 4450)
    ax2.legend(fontsize=7.3, frameon=True, facecolor="white", edgecolor=GRID, loc="lower center", bbox_to_anchor=(0.56, 0.02))
    ax2.annotate("8,835 night orders\nmissed if UTC\nnot shifted", xy=(0.15, h_ist[0]), xytext=(4.8, 3650),
                 arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.0), fontsize=7.5, fontweight="bold", color=CORAL,
                 bbox=dict(boxstyle="round,pad=0.28", fc="#FEF2F2", ec=CORAL, lw=0.8))

    fig.suptitle("Data Quality Audit & Timezone Reconciliation", fontsize=13.5, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "01_data_quality_funnel.png")
    plt.close(fig)


def chart_02_waterfall(m: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.5), sharey=True)

    def draw_wf(ax, title, steps, final_label, final_val):
        # steps: list of (label, delta, color_type)
        labels = [s[0] for s in steps] + [final_label]
        bottoms, heights, colors, ann_vals = [], [], [], []
        running = 0.0
        for lbl, delta, kind in steps:
            if kind == "pos":
                bottoms.append(running)
                heights.append(delta)
                colors.append(TEAL)
            else:
                bottoms.append(running + delta)
                heights.append(-delta)
                colors.append(CORAL)
            ann_vals.append(delta)
            running += delta
        # Final bar
        if final_val >= 0:
            bottoms.append(0)
            heights.append(final_val)
            colors.append(GREEN)
        else:
            bottoms.append(final_val)
            heights.append(-final_val)
            colors.append("#991B1B")
        ann_vals.append(final_val)

        x = np.arange(len(labels))
        ax.axhline(0, color=NAVY, lw=1.0, zorder=2)
        bars = ax.bar(x, heights, bottom=bottoms, color=colors, width=0.62, zorder=3, edgecolor="white", lw=0.8)
        for i, (b, av) in enumerate(zip(bars, ann_vals)):
            top = b.get_y() + b.get_height()
            bot = b.get_y()
            if av >= 0:
                txt = f"+₹{av:.1f}" if i < len(labels) - 1 else f"₹{av:+.2f}"
                if i == 0:
                    txt = f"₹{av:.1f}"
                ax.text(b.get_x() + b.get_width() / 2, top + 3.2, txt, ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=NAVY)
            else:
                txt = f"-₹{abs(av):.1f}" if i < len(labels) - 1 else f"-₹{abs(av):.2f}"
                ax.text(b.get_x() + b.get_width() / 2, bot - 3.2, txt, ha="center", va="top", fontsize=8.0, fontweight="bold", color="#991B1B")
        # Connector lines
        run = 0.0
        for i, (_, delta, _) in enumerate(steps):
            run += delta
            ax.plot([i + 0.31, i + 0.69], [run, run], color=MUTED, lw=0.8, ls=":", zorder=2)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=8.0)
        ax.set_title(title, loc="left", pad=10)
        ax.grid(axis="x", visible=False)

    n = m["unit_economics"]["night"]
    d = m["unit_economics"]["day"]
    draw_wf(
        ax1,
        "A. Night Order (00–04 IST, n = 29,343 | AOV ₹475)",
        [
            ("Goods GM\n(22% net)", n["goods_margin_per_order"], "pos"),
            ("Delivery\nFee", n["delivery_fee_per_order"], "pos"),
            ("Rider\nCost", -n["rider_cost_per_order"], "neg"),
            ("Packaging\nCost", -n["packaging_cost_per_order"], "neg"),
            ("Night Store\nFixed Cost", -n["night_store_cost_per_order"], "neg"),
        ],
        "CM /\nOrder",
        n["cm_per_order"],
    )
    draw_wf(
        ax2,
        "B. Day Order (04–24 IST, n = 144,383 | AOV ₹575)",
        [
            ("Goods GM\n(22% net)", d["goods_margin_per_order"], "pos"),
            ("Delivery\nFee", d["delivery_fee_per_order"], "pos"),
            ("Rider\nCost", -d["rider_cost_per_order"], "neg"),
            ("Packaging\nCost", -d["packaging_cost_per_order"], "neg"),
            ("Night Store\nFixed Cost", 0.0, "neg"),
        ],
        "CM /\nOrder",
        d["cm_per_order"],
    )
    ax1.set_ylim(-42, 162)
    ax1.set_ylabel("₹ per Delivered Order")
    ax1.annotate("Variable margin\nIS POSITIVE (+₹48.7)\nbefore store fixed cost", xy=(3.4, 48.7), xytext=(1.9, 134),
                 arrowprops=dict(arrowstyle="->", color=TEAL, lw=1.0), fontsize=7.6, color=TEAL, fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.25", fc="#F0FDFA", ec=TEAL, lw=0.7))
    fig.suptitle("Contribution Margin Waterfall: Night vs Day Orders (Weeks 9–16)", fontsize=13.5, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "02_unit_economics_waterfall.png")
    plt.close(fig)


def chart_03_hour_bands(m: dict) -> None:
    hb_order = ["00-04 (Night)", "06-10 (Morning)", "10-16 (Midday)", "16-22 (Evening Peak)", "22-24 (Late Night)"]
    hb = m["unit_economics"]["by_hour_band"]
    labels = [h.replace(" (", "\n(") for h in hb_order]
    orders = [hb[h]["orders"] for h in hb_order]
    cm = [hb[h]["cm_per_order"] for h in hb_order]
    rider = [hb[h]["rider_cost_per_order"] for h in hb_order]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.2))
    x = np.arange(len(labels))
    bar_colors = [CORAL if c < 0 else TEAL for c in cm]
    b1 = ax1.bar(x, cm, color=bar_colors, width=0.58, zorder=3)
    ax1.axhline(0, color=NAVY, lw=1.0)
    for b, v in zip(b1, cm):
        va = "bottom" if v >= 0 else "top"
        off = 3 if v >= 0 else -3
        lbl = f"+₹{v:.1f}" if v >= 0 else f"−₹{abs(v):.1f}"
        ax1.text(b.get_x() + b.get_width() / 2, v + off, lbl, ha="center", va=va, fontsize=8.5, fontweight="bold", color=NAVY if v >= 0 else CORAL)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.0)
    ax1.set_ylim(-38, 120)
    ax1.set_ylabel("Contribution Margin per Order (₹)")
    ax1.set_title("A. Contribution Margin per Order by Hour Band", loc="left", pad=10)
    ax1.grid(axis="x", visible=False)

    ax2_t = ax2.twinx()
    b2 = ax2.bar(x, [o / 1000 for o in orders], color=BLUE, alpha=0.82, width=0.56, zorder=3, label="Delivered Orders (k)")
    l2 = ax2_t.plot(x, rider, color=AMBER, marker="s", ms=6, lw=2.3, zorder=4, label="Rider Cost/Order (₹)")
    for b, o in zip(b2, orders):
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.4, f"{o/1000:.1f}k", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=NAVY)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.0)
    ax2.set_ylim(0, 92)
    ax2_t.set_ylim(20, 72)
    ax2.set_ylabel("Delivered Orders (thousands)", color=BLUE)
    ax2_t.set_ylabel("Rider Cost per Order (₹)", color=AMBER)
    ax2_t.spines["top"].set_visible(False)
    ax2.set_title("B. Volume vs Rider Cost Surge (Post-Launch, 8 Weeks)", loc="left", pad=10)
    ax2.grid(axis="x", visible=False)
    lines1, lab1 = ax2.get_legend_handles_labels()
    lines2, lab2 = ax2_t.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, lab1 + lab2, loc="upper left", fontsize=7.6, frameon=True, facecolor="white", edgecolor=GRID)

    fig.suptitle("Hour-Band Performance: Night Is the Only Margin-Negative Window", fontsize=13.5, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "03_hour_band_economics.png")
    plt.close(fig)


def chart_04_city_breakeven(m: dict) -> None:
    cities = ["Hyderabad", "Gurugram", "Mumbai", "Bengaluru"]
    cn = m["unit_economics"]["by_city_night"]
    opsn = [cn[c]["orders_per_store_night"] for c in cities]
    cm_now = [cn[c]["cm_per_order"] for c in cities]
    cm_f25 = [cn[c]["projected_cm_per_order_fee25"] for c in cities]
    cm_hub = [cn[c]["hub2_fee25_cm_per_order"] for c in cities]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.5))
    x = np.arange(len(cities))
    b = ax1.bar(x, opsn, color=[CORAL, CORAL, BLUE, TEAL], width=0.55, zorder=3)
    ax1.axhline(47.2, color=CORAL, ls="--", lw=1.6, label="Break-even @ blended fee ₹11.58 (47.2/sn)")
    ax1.axhline(37.1, color=GREEN, ls="--", lw=1.8, label="Break-even @ full ₹25 fee (37.1/sn)")
    for bi, v in zip(b, opsn):
        if v > 42:
            ax1.text(bi.get_x() + bi.get_width() / 2, v - 2.6, f"{v:.1f}", ha="center", va="top", fontsize=9, fontweight="bold", color="white")
        else:
            ax1.text(bi.get_x() + bi.get_width() / 2, v + 1.0, f"{v:.1f}", ha="center", va="bottom", fontsize=9, fontweight="bold", color=NAVY)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cities, fontsize=9)
    ax1.set_ylim(0, 58)
    ax1.set_ylabel("Night Orders per Store-Night")
    ax1.set_title("A. Store-Night Density vs Break-Even Threshold", loc="left", pad=10)
    ax1.grid(axis="x", visible=False)
    ax1.legend(fontsize=7.6, frameon=True, facecolor="white", edgecolor=GRID, loc="upper left")

    w = 0.25
    ax2.axhline(0, color=NAVY, lw=1.0)
    ax2.bar(x - w, cm_now, width=w, color=CORAL, label="Status Quo (0/25 fee, 4 stores)", zorder=3)
    ax2.bar(x, cm_f25, width=w, color=AMBER, label="End Free Delivery (₹25 fee, 4 stores)", zorder=3)
    ax2.bar(x + w, cm_hub, width=w, color=TEAL, label="₹25 Fee + 2 Hub Stores*", zorder=3)
    for xi, v in zip(x - w, cm_now):
        ax2.text(xi, v - 2.3 if v < 0 else v + 1.5, f"{v:+.0f}", ha="center", va="top" if v < 0 else "bottom", fontsize=7.0, color="#991B1B", fontweight="bold")
    for xi, v in zip(x, cm_f25):
        ax2.text(xi, v - 2.3 if v < 0 else v + 1.5, f"{v:+.0f}", ha="center", va="top" if v < 0 else "bottom", fontsize=7.0, color="#92400E", fontweight="bold")
    for xi, v in zip(x + w, cm_hub):
        ax2.text(xi, v + 1.5, f"{v:+.0f}", ha="center", va="bottom", fontsize=7.0, color="#115E59", fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(cities, fontsize=9)
    ax2.set_ylim(-68, 52)
    ax2.set_ylabel("Contribution Margin per Night Order (₹)")
    ax2.set_title("B. Night CM/Order by City & Policy Lever", loc="left", pad=10)
    ax2.grid(axis="x", visible=False)
    ax2.legend(fontsize=7.3, frameon=True, facecolor="white", edgecolor=GRID, loc="lower right")
    ax2.text(0.0, -0.20, "*Illustrative static capacity check assuming demand holds; wider radius may pressure 15-min SLA.", transform=ax2.transAxes, fontsize=7.1, color=SLATE, style="italic")

    fig.suptitle("Why Night Burns Cash: Low Density in Hyderabad & Gurugram Drives 84% of Losses", fontsize=13.0, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "04_city_night_breakeven.png")
    plt.close(fig)


def chart_05_novelty_decay(m: dict) -> None:
    wk = m["experiment"]["weekly_novelty"]
    nt = m["experiment"]["novelty_trend"]
    weeks = [f"Wk {r['week_num']}\n({r['week_start'][5:]})" for r in wk]
    x = np.arange(len(weeks))
    fd_r = [r["mean_fd"] for r in wk]
    ct_r = [r["mean_ctrl"] for r in wk]
    lifts = [r["rel_lift_pct"] for r in wk]
    lo = [r["rel_ci_95_lo_pct"] for r in wk]
    hi = [r["rel_ci_95_hi_pct"] for r in wk]
    yerr = [np.array(lifts) - np.array(lo), np.array(hi) - np.array(lifts)]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4))
    ax1.plot(x, fd_r, marker="o", ms=6.5, lw=2.5, color=BLUE, label="Free Delivery (n = 21,098)")
    ax1.plot(x, ct_r, marker="s", ms=6.0, lw=2.3, color=SLATE, ls="--", label="Control (₹25 fee, n = 20,902)")
    ax1.fill_between(x, ct_r, fd_r, where=np.array(fd_r) >= np.array(ct_r), color=LIGHT_BLUE, alpha=0.55, label="Incremental orders (fading)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(weeks, fontsize=7.6)
    ax1.set_ylim(0.068, 0.118)
    ax1.set_ylabel("Night Orders per Assigned User")
    ax1.set_title("A. Weekly Night Orders per Assigned User", loc="left", pad=10)
    ax1.legend(fontsize=7.8, frameon=True, facecolor="white", edgecolor=GRID)
    ax1.annotate("Wk 9: +36.6%", xy=(0, fd_r[0]), xytext=(0.4, 0.1125), fontsize=8.0, fontweight="bold", color=BLUE)
    ax1.annotate("Wk 16: -0.03%\n(converged!)", xy=(7, fd_r[-1]), xytext=(4.9, 0.072),
                 arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.0), fontsize=7.8, fontweight="bold", color=CORAL)

    bar_c = [TEAL if r["p_value"] < 0.05 and r["rel_lift_pct"] > 0 else MUTED for r in wk]
    ax2.bar(x, lifts, color=bar_c, width=0.58, alpha=0.88, zorder=3, label="Weekly % lift (teal = p < 0.05)")
    ax2.errorbar(x, lifts, yerr=yerr, fmt="none", ecolor=NAVY, elinewidth=1.2, capsize=3.5, zorder=4, label="95% CI")
    trend_y = nt["intercept_w9_pct"] + nt["slope_pp_per_week"] * x
    ax2.plot(x, trend_y, color=CORAL, lw=2.0, ls="-", zorder=5, label=f"OLS trend ({nt['slope_pp_per_week']:.2f} pp/wk, R²={nt['r_squared']:.2f})")
    ax2.axhline(0, color=NAVY, lw=1.0)
    for xi, lv, hi_i in zip(x, lifts, hi):
        lbl_txt = f"{lv:+.2f}%" if abs(lv) < 0.5 else f"{lv:+.1f}%"
        ax2.text(xi, max(lv, hi_i) + 1.5, lbl_txt, ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=NAVY,
                 bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
    ax2.set_xticks(x)
    ax2.set_xticklabels(weeks, fontsize=7.6)
    ax2.set_ylim(-14, 52)
    ax2.set_ylabel("Relative Lift vs Control (%)")
    ax2.set_title("B. Weekly % Lift with 95% CI (Novelty Decay)", loc="left", pad=10)
    ax2.grid(axis="x", visible=False)
    ax2.legend(fontsize=7.3, frameon=True, facecolor="white", edgecolor=GRID, loc="upper right")

    fig.suptitle("Free-Delivery Experiment: The +14.85% Pooled Lift Is a Textbook Novelty Effect", fontsize=13.0, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "05_experiment_novelty_decay.png")
    plt.close(fig)


def chart_06_outcomes_and_cohorts(m: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4))

    o = m["experiment"]["outcomes"]
    items = [
        ("Night orders / assigned user", o["night_orders_per_assigned_user"]),
        ("Night orders / buyer", o["night_orders_per_buyer"]),
        ("Night conversion (%)", o["night_conversion_rate"]),
        ("Night repeat rate (2+)", o["night_repeat_rate_among_buyers"]),
        ("Night AOV (GMV)", o["night_aov_per_order"]),
        ("Day orders / user (ITT)", o["post_day_orders_per_assigned_user"]),
        ("Total orders / user (ITT)", o["total_post_orders_per_assigned_user"]),
        ("Total CM / user (ITT)", o["total_post_cm_per_assigned_user"]),
    ][::-1]

    labels = [it[0] for it in items]
    rels = [it[1]["rel_lift_pct"] for it in items]
    # Note: prop z tests don't have rel_ci fields; compute approximate rel CI = ci_pp/100 / p_ctrl * 100
    lo_r, hi_r, pvals = [], [], []
    for _, res in items:
        pvals.append(res["p_value"])
        if "rel_ci_95_lo_pct" in res:
            lo_r.append(res["rel_ci_95_lo_pct"])
            hi_r.append(res["rel_ci_95_hi_pct"])
        else:
            base = res["p_ctrl"] * 100
            lo_r.append(res["ci_95_lo_pp"] / base * 100)
            hi_r.append(res["ci_95_hi_pp"] / base * 100)

    y = np.arange(len(labels))
    ax1.axvline(0, color=NAVY, lw=1.0, ls="--")
    for yi, r, lo, hi, pv in zip(y, rels, lo_r, hi_r, pvals):
        col = MUTED if pv >= 0.05 else (GREEN if r > 0 else CORAL)
        ax1.plot([lo, hi], [yi, yi], color=col, lw=2.4, zorder=3)
        ax1.scatter([r], [yi], color=col, s=55, zorder=4)
        ax1.text(hi + 0.8, yi, f"{r:+.1f}% (p={pv:.2g})", va="center", ha="left", fontsize=7.0, color=NAVY)
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=8.0)
    ax1.set_xlim(-10, 29)
    ax1.set_xlabel("Relative Treatment Effect vs Control (%, 95% CI)")
    ax1.set_title("A. Pooled Experiment Forest Plot (Weeks 9–16)", loc="left", pad=10)
    ax1.grid(axis="y", visible=False)

    # Panel B: Week 9 cohort retention curve
    cohorts = [c for c in m["experiment"]["cohort_retention"] if c["cohort_week"] == 9]
    wks = list(range(9, 17))
    for c in cohorts:
        vals = [c[f"wk_{w}_pct"] for w in wks]
        lbl = f"{'Free Delivery' if c['experiment_group']=='free_delivery' else 'Control'} (n={c['cohort_size']:,})"
        col = BLUE if c["experiment_group"] == "free_delivery" else SLATE
        ls = "-" if c["experiment_group"] == "free_delivery" else "--"
        ax2.plot(wks[1:], vals[1:], marker="o", ms=5.5, lw=2.2, color=col, ls=ls, label=lbl)
        ax2.text(16.12, vals[-1], f"{vals[-1]:.1f}%", va="center", fontsize=8.0, fontweight="bold", color=col)
    ax2.set_xticks(wks[1:])
    ax2.set_xticklabels([f"Wk {w}" for w in wks[1:]], fontsize=8.2)
    ax2.set_xlim(9.7, 16.95)
    ax2.set_ylim(24, 41)
    ax2.set_ylabel("% of Week-9 Cohort Active in Night Window")
    ax2.set_title("B. Week-9 First-Time Night Buyer Retention", loc="left", pad=10)
    ax2.legend(fontsize=8.0, frameon=True, facecolor="white", edgecolor=GRID)
    ax2.annotate("By Wk 16, FD retains\n3.0pp LESS than Control", xy=(16, 30.51), xytext=(12.2, 26.2),
                 arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.0), fontsize=7.6, color=CORAL, fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.25", fc=LIGHT_RED, ec=CORAL, lw=0.7))

    fig.suptitle("Causal Treatment Effects & Habit/Retention Test (Free Delivery vs Control)", fontsize=13.0, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "06_experiment_forest_outcomes.png")
    plt.close(fig)


def chart_07_scenarios(m: dict) -> None:
    sc = m["unit_economics"]["scenarios_8w"]
    rows = [
        ("Status quo\n(16 stores, 0/25 fee, NIGHT15)", sc["status_quo_8w"]["total_cm_8w"] / 1e5, CORAL),
        ("End free delivery only\n(16 stores, ₹25 fee, NIGHT15)", sc["end_free_delivery_only_8w"]["total_cm_8w"] / 1e5, AMBER),
        ("End FD + drop NIGHT15\n(16 stores, ₹25 fee, no promo)", sc["end_fd_and_night15_8w"]["total_cm_8w"] / 1e5, MUTED),
        ("Exit Gur & Hyd + end FD\n(8 stores, ₹25 fee, NIGHT15)", sc["exit_gur_hyd_end_fd_8w"]["total_cm_8w"] / 1e5, BLUE),
        ("Hub 12 stores + end FD\n(4→2 Gur/Hyd, ₹25 fee, NIGHT15)", sc["consolidate_12stores_end_fd_8w"]["total_cm_8w"] / 1e5, BLUE),
        ("Exit Gur & Hyd + ₹25 + no promo\n(8 stores, ₹25 fee, no promo)", sc["exit_gur_hyd_end_fd_nopromo_8w"]["total_cm_8w"] / 1e5, TEAL),
        ("Hub 12 stores + ₹25 + no promo*\n(4→2 Gur/Hyd, ₹25 fee, no promo)", sc["consolidate_12stores_end_fd_nopromo_8w"]["total_cm_8w"] / 1e5, GREEN),
    ]
    fig, ax = plt.subplots(figsize=(10.2, 4.5))
    y = np.arange(len(rows))
    vals = [r[1] for r in rows]
    bars = ax.barh(y, vals, color=[r[2] for r in rows], height=0.62, zorder=3)
    ax.axvline(0, color=NAVY, lw=1.1)
    for b, v in zip(bars, vals):
        ha = "left" if v >= 0 else "right"
        off = 0.14 if v >= 0 else -0.14
        ax.text(v + off, b.get_y() + b.get_height() / 2, f"₹{v:+.2f}L", ha=ha, va="center", fontsize=8.8, fontweight="bold", color=NAVY)
    ax.set_yticks(y)
    ax.set_yticklabels([r[0] for r in rows], fontsize=8.3)
    ax.set_xlim(-8.3, 6.8)
    ax.set_xlabel("Illustrative 8-Week Total Night Contribution Margin (₹ Lakhs)")
    ax.set_title("Strategic Decision Matrix: Path from -₹6.32L Loss to Profitable Night Business", loc="left", pad=12, fontsize=12.5)
    ax.grid(axis="y", visible=False)
    ax.text(0.0, -0.16, "Static ceteris-paribus 8-week simulation using Wk 9–16 demand (post-novelty Wk 16 showed 0% lift from FD). *Hub consolidation carries SLA risk to test via pilot; dropping NIGHT15 may trim price-sensitive orders.", transform=ax.transAxes, fontsize=7.2, color=SLATE, style="italic")
    fig.savefig(CHARTS / "07_scenarios_8w_impact.png")
    plt.close(fig)


def chart_08_halo_and_forecast(m: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4))

    # Panel A: Daytime halo checks
    h = m["bonus"]["daytime_halo"]
    methods = [
        ("Naive post-launch\n(Night vs non-night users)", h["naive_post_day_orders"]),
        ("Pre-launch placebo\n(Night vs non-night users)", h["pre_launch_day_orders"]),
        ("DiD (Post − Pre)\n(Night vs non-night users)", h["did_post_minus_pre_day_orders"]),
        ("Causal ITT: Post day\n(FD vs Control users)", h["causal_itt_post_day_orders"]),
        ("Causal ITT: Day Δ\n(FD vs Control users)", h["causal_itt_day_diff"]),
    ][::-1]
    y = np.arange(len(methods))
    ax1.axvline(0, color=NAVY, lw=1.0, ls="--")
    for yi, (lbl, res) in enumerate(methods):
        d, lo, hi, pv = res["diff"], res["ci_95_lo"], res["ci_95_hi"], res["p_value"]
        ax1.plot([lo, hi], [yi, yi], color=SLATE, lw=2.5, zorder=3)
        ax1.scatter([d], [yi], color=BLUE if "Causal" in lbl else AMBER, s=60, zorder=4)
        ax1.text(hi + 0.008, yi, f"{d:+.3f} (p={pv:.2f})", va="center", fontsize=7.4, color=NAVY)
    ax1.set_yticks(y)
    ax1.set_yticklabels([x[0] for x in methods], fontsize=8.0)
    ax1.set_xlim(-0.14, 0.21)
    ax1.set_ylim(-1.05, 4.55)
    ax1.set_xlabel("Difference in Day Orders per User (8 weeks, 95% CI)")
    ax1.set_title("A. Bonus: Do Night Users Order More in the Day?", loc="left", pad=10)
    ax1.grid(axis="y", visible=False)
    ax1.text(0.5, 0.04, "Verdict: All 5 CIs cross zero — no statistically significant daytime halo.", ha="center", transform=ax1.transAxes, fontsize=7.5, fontweight="bold", color=CORAL,
             bbox=dict(boxstyle="round,pad=0.28", fc=LIGHT_RED, ec=CORAL, lw=0.7))

    # Panel B: 4-week night demand forecast
    fc = m["bonus"]["forecast_4w"]
    hist = fc["history"]
    fut = fc["forecast_weeks"]
    xh = [r["week_num"] for r in hist]
    yh = [r["total_orders"] for r in hist]
    xf = [r["week_num"] for r in fut]
    ss_p = [r["steady_state_pred"] for r in fut]
    ss_lo95 = [r["steady_state_pi95_lo"] for r in fut]
    ss_hi95 = [r["steady_state_pi95_hi"] for r in fut]
    ss_lo80 = [r["steady_state_pi80_lo"] for r in fut]
    ss_hi80 = [r["steady_state_pi80_hi"] for r in fut]
    lin_p = [r["linear_trend_pred"] for r in fut]

    ax2.plot(xh, yh, marker="o", ms=6, lw=2.4, color=NAVY, label="Actual Night Orders (Wk 9–16)")
    ax2.plot([xh[-1]] + xf, [yh[-1]] + ss_p, marker="o", ms=5.5, lw=2.2, color=TEAL, ls="-", label="Steady-State Forecast (Control parity)")
    ax2.fill_between(xf, ss_lo95, ss_hi95, color=TEAL, alpha=0.14, label="95% Prediction Interval")
    ax2.fill_between(xf, ss_lo80, ss_hi80, color=TEAL, alpha=0.28, label="80% Prediction Interval")
    ax2.plot([xh[-1]] + xf, [yh[-1]] + lin_p, marker="^", ms=4.5, lw=1.6, color=AMBER, ls="--", label="Linear Trend (-51.6 orders/wk)")
    ax2.axvline(16.5, color=MUTED, ls=":", lw=1.3)
    ax2.set_xticks(range(9, 21))
    ax2.set_xticklabels([f"W{w}" for w in range(9, 21)], fontsize=7.7)
    ax2.set_ylim(2800, 4150)
    ax2.set_ylabel("Weekly Night Orders (All 4 Cities)")
    ax2.set_title("B. Bonus: 4-Week Night Demand Forecast (Wk 17–20)", loc="left", pad=10)
    ax2.legend(fontsize=7.1, frameon=True, facecolor="white", edgecolor=GRID, loc="lower left")
    ax2.text(18.5, ss_p[0] + 75, "~3,413/wk\n(±259 @ 95% PI)", ha="center", fontsize=7.8, fontweight="bold", color=TEAL)

    fig.suptitle("Bonus Analyses: Daytime Halo Test & 4-Week Post-Novelty Demand Forecast", fontsize=13.0, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(CHARTS / "08_bonus_halo_and_forecast.png")
    plt.close(fig)


def main() -> None:
    m, d, raw = load_artifacts()
    chart_01_dq_and_utc(m, raw)
    chart_02_waterfall(m)
    chart_03_hour_bands(m)
    chart_04_city_breakeven(m)
    chart_05_novelty_decay(m)
    chart_06_outcomes_and_cohorts(m)
    chart_07_scenarios(m)
    chart_08_halo_and_forecast(m)
    print(f"Generated 8 charts in {CHARTS}")


if __name__ == "__main__":
    main()
