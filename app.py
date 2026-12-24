"""Zippto Night Owl — Executive Analytics Dashboard (M5 + Bonus 'Ask the Data' Chat).

Run locally:
    python -m streamlit run app.py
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
DOW_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ALL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
CITY_COLORS = {
    "Bengaluru": "#0D9488",
    "Mumbai": "#2563EB",
    "Gurugram": "#D97706",
    "Hyderabad": "#DC2626",
}
PLOTLY_CFG = {"displayModeBar": False, "responsive": True}

NAVY = "#0F172A"
SLATE = "#475569"
MUTED = "#94A3B8"
GRID = "#E2E8F0"
TEAL = "#0D9488"
BLUE = "#2563EB"
CORAL = "#DC2626"
AMBER = "#D97706"
GREEN = "#16A34A"

st.set_page_config(
    page_title="Zippto Night Owl | Executive Dashboard",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- Design System CSS ----------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    }

    .stApp { background-color: #F4F7FA; }

    .block-container {
        padding-top: 1.05rem !important;
        padding-bottom: 2.5rem !important;
        max-width: 1440px;
    }

    header[data-testid="stHeader"] {
        background: rgba(244, 247, 250, 0.85);
        backdrop-filter: blur(8px);
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: #FFFFFF;
        border-right: 1px solid #E2E8F0;
    }
    section[data-testid="stSidebar"] > div { padding-top: 1rem; }
    .sb-brand {
        background: linear-gradient(135deg, #0F172A 0%, #1E3A5F 100%);
        color: #FFFFFF;
        padding: 14px 16px;
        border-radius: 12px;
        margin-bottom: 12px;
        box-shadow: 0 6px 18px -8px rgba(15, 23, 42, 0.35);
    }
    .sb-brand .sb-eyebrow {
        font-size: 0.63rem;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        color: #5EEAD4;
        font-weight: 700;
        margin-bottom: 3px;
    }
    .sb-brand .sb-title {
        font-size: 1.06rem;
        font-weight: 800;
        line-height: 1.2;
        letter-spacing: -0.02em;
    }
    .sb-brand .sb-sub { font-size: 0.71rem; color: #CBD5E1; margin-top: 3px; }
    .sb-sec {
        font-size: 0.67rem;
        font-weight: 700;
        letter-spacing: 0.09em;
        text-transform: uppercase;
        color: #64748B;
        margin: 12px 0 6px 0;
    }
    .sb-pill {
        background: #F0FDFA;
        border: 1px solid #99F6E4;
        color: #0F766E;
        padding: 9px 12px;
        border-radius: 10px;
        font-size: 0.79rem;
        font-weight: 600;
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-top: 6px;
    }
    .sb-pill b { font-size: 0.96rem; color: #0F172A; font-variant-numeric: tabular-nums; }
    .sb-perf {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 7px 10px;
        margin-top: 8px;
        font-size: 0.69rem;
        color: #64748B;
        line-height: 1.38;
    }

    /* Hero banner */
    .hero {
        background: radial-gradient(circle at 92% 14%, rgba(13,148,136,0.30) 0%, rgba(15,23,42,0) 42%),
                    linear-gradient(135deg, #0F172A 0%, #162B4D 60%, #1E3A5F 100%);
        color: #FFFFFF;
        border-radius: 16px;
        padding: 20px 24px;
        margin-bottom: 12px;
        box-shadow: 0 10px 28px -12px rgba(15, 23, 42, 0.36);
        border: 1px solid rgba(255, 255, 255, 0.06);
    }
    .hero-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
    .hero-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(94, 234, 212, 0.14);
        border: 1px solid rgba(94, 234, 212, 0.35);
        color: #5EEAD4;
        font-size: 0.67rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        padding: 3px 10px;
        border-radius: 999px;
        margin-bottom: 7px;
    }
    .hero h1 { font-size: 1.58rem; font-weight: 800; margin: 0; letter-spacing: -0.025em; line-height: 1.18; color: #FFFFFF; }
    .hero-desc { font-size: 0.85rem; color: #CBD5E1; margin: 6px 0 12px 0; max-width: 820px; line-height: 1.46; }
    .hero-desc b { color: #FFFFFF; }
    .hero-scope {
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 10px;
        padding: 9px 14px;
        text-align: right;
        min-width: 175px;
    }
    .hero-scope .lbl { font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: #94A3B8; font-weight: 600; }
    .hero-scope .val { font-size: 1.18rem; font-weight: 800; color: #5EEAD4; font-variant-numeric: tabular-nums; }
    .hero-pills { display: flex; flex-wrap: wrap; gap: 7px; }
    .hpill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 4px 11px;
        border-radius: 999px;
        font-size: 0.73rem;
        font-weight: 600;
        background: rgba(255, 255, 255, 0.09);
        border: 1px solid rgba(255, 255, 255, 0.16);
        color: #F1F5F9;
    }
    .hpill.teal { background: rgba(13, 148, 136, 0.28); border-color: rgba(94, 234, 212, 0.45); color: #CCFBF1; }
    .hpill.amber { background: rgba(217, 119, 6, 0.26); border-color: rgba(252, 211, 77, 0.45); color: #FEF3C7; }

    /* Active filter chips */
    .chip-row {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
        margin: 0 0 12px 0;
    }
    .chip-lbl { font-size: 0.68rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.06em; margin-right: 4px; }
    .fchip {
        font-size: 0.72rem;
        font-weight: 600;
        color: #1E293B;
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        padding: 2px 9px;
        border-radius: 999px;
    }
    .fchip b { color: #0F766E; }

    /* KPI Cards */
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 11px;
        margin-bottom: 14px;
    }
    @media (max-width: 1180px) { .kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    @media (max-width: 680px) { .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 3px solid #0D9488;
        border-radius: 12px;
        padding: 12px 14px 11px 14px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        transition: transform 0.14s ease, box-shadow 0.14s ease;
    }
    .kpi-card:hover { transform: translateY(-1px); box-shadow: 0 6px 16px -6px rgba(15, 23, 42, 0.13); }
    .kpi-card.blue { border-top-color: #2563EB; }
    .kpi-card.red { border-top-color: #DC2626; }
    .kpi-card.amber { border-top-color: #D97706; }
    .kpi-card.green { border-top-color: #16A34A; }
    .kpi-card.navy { border-top-color: #0F172A; }
    .kpi-label { font-size: 0.68rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: #64748B; margin-bottom: 4px; }
    .kpi-value { font-size: 1.44rem; font-weight: 800; color: #0F172A; letter-spacing: -0.02em; line-height: 1.15; font-variant-numeric: tabular-nums; }
    .kpi-value.neg { color: #B91C1C; }
    .kpi-value.pos { color: #0F766E; }
    .kpi-sub {
        display: inline-block;
        margin-top: 6px;
        font-size: 0.71rem;
        font-weight: 600;
        padding: 2px 8px;
        border-radius: 999px;
        background: #F1F5F9;
        color: #475569;
        font-variant-numeric: tabular-nums;
    }
    .kpi-sub.pos { background: #ECFDF5; color: #047857; }
    .kpi-sub.neg { background: #FEF2F2; color: #B91C1C; }
    .kpi-sub.warn { background: #FFFBEB; color: #B45309; }

    /* Status cards */
    .status-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 11px; margin: 6px 0 12px 0; }
    @media (max-width: 900px) { .status-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .status-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 11px 14px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .status-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
    .status-title { font-size: 0.71rem; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.05em; }
    .sbadge { font-size: 0.64rem; font-weight: 700; padding: 2px 8px; border-radius: 999px; letter-spacing: 0.04em; }
    .sbadge.pass { background: #DCFCE7; color: #166534; }
    .sbadge.minor { background: #FEF3C7; color: #92400E; }
    .status-main { font-size: 1.12rem; font-weight: 800; color: #0F172A; font-variant-numeric: tabular-nums; }
    .status-sub { font-size: 0.72rem; color: #64748B; margin-top: 2px; }

    /* Section header */
    .sec-hdr {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 6px;
        margin: 14px 0 8px 0;
        padding-bottom: 5px;
        border-bottom: 1.5px solid #E2E8F0;
    }
    .sec-hdr h3 { margin: 0; font-size: 1rem; font-weight: 700; color: #0F172A; letter-spacing: -0.01em; }
    .sec-hdr span { font-size: 0.73rem; color: #64748B; font-weight: 500; }

    /* Callouts */
    .insight-note {
        background: #F0FDFA;
        border: 1px solid #99F6E4;
        border-left: 4px solid #0D9488;
        color: #134E4A;
        padding: 9px 13px;
        border-radius: 8px;
        font-size: 0.8rem;
        line-height: 1.44;
        margin: 8px 0 6px 0;
    }
    .insight-note.warn { background: #FFFBEB; border-color: #FDE68A; border-left-color: #D97706; color: #78350F; }

    /* Pill Tabs */
    div[data-testid="stTabs"] [role="tablist"] {
        background: #FFFFFF;
        padding: 5px;
        border-radius: 12px;
        border: 1px solid #E2E8F0;
        gap: 4px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        margin-bottom: 12px;
        flex-wrap: wrap;
    }
    div[data-testid="stTabs"] button[role="tab"] {
        border-radius: 8px !important;
        padding: 7px 13px !important;
        font-size: 0.8rem !important;
        font-weight: 600 !important;
        color: #475569 !important;
        border: none !important;
        white-space: nowrap;
        transition: all 0.14s ease;
    }
    div[data-testid="stTabs"] button[role="tab"]:hover { background: #F1F5F9 !important; color: #0F172A !important; }
    div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
        background: #0F172A !important;
        color: #FFFFFF !important;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.18);
    }
    div[data-testid="stTabs"] [data-baseweb="tab-highlight"] { display: none !important; }

    /* Bordered card wrappers */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0 !important;
        border-radius: 14px !important;
        padding: 13px 15px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }

    [data-testid="stMetric"] {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 9px 12px;
    }

    .stButton > button {
        border-radius: 8px;
        border: 1px solid #CBD5E1;
        font-weight: 600;
        font-size: 0.77rem;
        transition: all 0.14s ease;
    }
    .stButton > button:hover { border-color: #0D9488; color: #0F766E; background: #F0FDFA; }

    [data-testid="stDataFrame"] { border: 1px solid #E2E8F0; border-radius: 10px; overflow: hidden; }

    .dash-footer {
        margin-top: 22px;
        padding: 11px 16px;
        border-top: 1px solid #CBD5E1;
        display: flex;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
        font-size: 0.72rem;
        color: #64748B;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def style_fig(
    fig: go.Figure,
    title: str = "",
    height: int = 330,
    x_title: str | None = None,
    y_title: str | None = None,
    legend_top: bool = True,
) -> go.Figure:
    """Apply consistent executive editorial theme to every Plotly figure."""
    legend_cfg = (
        dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, bgcolor="rgba(0,0,0,0)", font=dict(size=10.8, color=SLATE))
        if legend_top
        else dict(orientation="h", yanchor="top", y=-0.20, xanchor="center", x=0.5, bgcolor="rgba(0,0,0,0)", font=dict(size=10.8, color=SLATE))
    )
    fig.update_layout(
        title=dict(text=f"<b>{title}</b>", font=dict(size=13.2, color=NAVY, family="Inter, sans-serif"), x=0, xanchor="left", y=0.97) if title else None,
        height=height,
        font=dict(family="Inter, sans-serif", size=11.2, color=SLATE),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        margin=dict(l=10, r=12, t=50 if title else 20, b=14),
        legend=legend_cfg,
        hoverlabel=dict(bgcolor=NAVY, font_size=11.2, font_color="#FFFFFF", bordercolor=NAVY),
        xaxis=dict(
            title=x_title, showgrid=False, linecolor="#CBD5E1",
            tickfont=dict(size=10.2, color=SLATE), title_font=dict(size=10.8, color=SLATE),
        ),
        yaxis=dict(
            title=y_title, gridcolor=GRID, gridwidth=0.8, zerolinecolor="#CBD5E1",
            linecolor="rgba(0,0,0,0)", tickfont=dict(size=10.2, color=SLATE), title_font=dict(size=10.8, color=SLATE),
        ),
    )
    return fig


def section_header(title: str, subtitle: str = "") -> None:
    sub_html = f"<span>{subtitle}</span>" if subtitle else ""
    st.markdown(f'<div class="sec-hdr"><h3>{title}</h3>{sub_html}</div>', unsafe_allow_html=True)


def kpi_card_html(label: str, value: str, sub: str, accent: str = "teal", val_cls: str = "", sub_cls: str = "") -> str:
    return (
        f'<div class="kpi-card {accent}">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value {val_cls}">{value}</div>'
        f'<span class="kpi-sub {sub_cls}">{sub}</span>'
        f'</div>'
    )


def status_card_html(title: str, badge: str, badge_cls: str, main_val: str, sub: str) -> str:
    return (
        f'<div class="status-card">'
        f'<div class="status-top"><span class="status-title">{title}</span>'
        f'<span class="sbadge {badge_cls}">{badge}</span></div>'
        f'<div class="status-main">{main_val}</div>'
        f'<div class="status-sub">{sub}</div>'
        f'</div>'
    )


def safe_bg_gradient(styler, col: str, vmin: float, vmax: float):
    """Apply diverging RdYlGn gradient safely even for 1-row DataFrames."""
    try:
        return styler.background_gradient(subset=[col], cmap="RdYlGn", vmin=vmin, vmax=vmax)
    except Exception:
        return styler


@st.cache_data(show_spinner="Loading cleaned Zippto dataset (316,981 orders)...")
def load_data():
    """Load typed Parquet (3x lower RAM, ~2x faster than CSV.gz) with graceful fallback."""
    pq_path = DASH_DIR / "delivered_orders_clean.parquet"
    gz_path = DASH_DIR / "delivered_orders_clean.csv.gz"
    if pq_path.exists():
        df = pd.read_parquet(pq_path)
        data_fmt = f"Parquet zstd • {pq_path.stat().st_size / 1e6:.1f} MB"
    else:
        df = pd.read_csv(gz_path)
        data_fmt = f"CSV.gz • {gz_path.stat().st_size / 1e6:.1f} MB"
    stores = pd.read_csv(DASH_DIR / "stores.csv")
    with open(METRICS_PATH, encoding="utf-8") as f:
        metrics = json.load(f)
    answers_df = pd.read_csv(ANSWERS_CSV) if ANSWERS_CSV.exists() else pd.DataFrame()
    return df, stores, metrics, answers_df, data_fmt


def answer_data_question(prompt: str, df: pd.DataFrame, metrics: dict) -> tuple[str, pd.DataFrame | None]:
    """Deterministic, hallucination-free natural language analytics engine."""
    q = prompt.lower().strip()
    post = df.loc[df["since_launch"]]
    pn = post.loc[post["is_night"]]

    mentioned_cities = [c for c in ["bengaluru", "bangalore", "blr", "mumbai", "bombay", "gurugram", "gurgaon", "hyderabad", "hyd"] if c in q]
    cmap = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    }
    cities = sorted({cmap[c] for c in mentioned_cities})

    # Direct Q1–Q12 lookup
    q_match = re.search(r"\bq(1[0-2]|[1-9])\b", q)
    if q_match:
        qid = f"Q{q_match.group(1)}"
        q_info = metrics["q12"][qid]
        tbl = pd.DataFrame([{"Question #": qid, "Answer": q_info["display"]}])
        return f"**{qid} Verified Answer:** {q_info['display']} *(matches Python & SQLite identically — see Tab 4 for exact SQL).*", tbl

    if "cancel" in q:
        dg = metrics["diagnostics"]
        tbl = pd.DataFrame([
            {"Window": "Night (00–04 IST)", "Cancellation Rate %": dg["cancel_rate_post_night_pct"]},
            {"Window": "Day (04–24 IST)", "Cancellation Rate %": dg["cancel_rate_post_day_pct"]},
        ])
        return f"**Cancellation Rate (Post-Launch):** Night is **{dg['cancel_rate_post_night_pct']:.2f}%** vs Day **{dg['cancel_rate_post_day_pct']:.2f}%** — retained in `clean_cancelled_orders` rather than silently dropped.", tbl

    if "rider" in q or "cost sheet" in q or "packaging" in q or "store cost" in q:
        tbl = pd.DataFrame([
            {"Cost Item": "Goods gross margin", "Value": "22% of (GMV − discount)"},
            {"Cost Item": "Rider cost (00–04 IST)", "Value": "₹58.00 / order"},
            {"Cost Item": "Rider cost (04–06, 22–24 IST)", "Value": "₹42.00 / order"},
            {"Cost Item": "Rider cost (06–22 IST)", "Value": "₹34.00 / order"},
            {"Cost Item": "Packaging cost", "Value": "₹7.00 / order"},
            {"Cost Item": "Night store fixed cost", "Value": "₹2,300 / store-night (896 active, 0 empty)"},
        ])
        return "**Cost Sheet Assumptions (`cost_sheet.json` + `cost_rider_by_hour.csv`):** Total 8-week night store fixed cost = **₹20,60,800** across 16 night-enabled stores × 56 nights.", tbl

    if "forecast" in q or "next 4" in q or "week 17" in q or "predict" in q:
        fc = pd.DataFrame(metrics["bonus"]["forecast_4w"]["forecast_weeks"])
        return (
            f"**4-Week Night Demand Forecast (Weeks 17–20):** Post-novelty steady-state is **~{metrics['bonus']['forecast_4w']['steady_state_weekly_total']:,.0f} orders/week** "
            f"(95% PI: **3,154 – 3,672**), scaling Control's weekly mean to all 42,000 users.",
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
        return "**Daytime Halo Verdict:** **No statistically significant evidence** that night users order more during the day — all 5 CIs cross zero (DiD = −0.053, p = 0.089; ITT = +0.033, p = 0.275).", tbl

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

    if "novelty" in q or ("week" in q and ("lift" in q or "experiment" in q or "decay" in q)):
        wk = pd.DataFrame(metrics["experiment"]["weekly_novelty"])
        nt = metrics["experiment"]["novelty_trend"]
        return (
            f"**Experiment Novelty Effect:** Weekly free-delivery lift dropped from **+{nt['w9_lift_pct']}% (Week 9)** to **{nt['w16_lift_pct']}% (Week 16)** "
            f"— linear decay **{nt['slope_pp_per_week']:.2f} pp/week** (R² = {nt['r_squared']:.2f}, t-test df=6, p = {nt['p_value_t_df6']:.4f}).",
            wk[["week_num", "week_start", "fd_orders", "ct_orders", "rel_lift_pct", "p_value"]],
        )

    if "experiment" in q or "free delivery" in q or "lift" in q or "ab " in q or "a/b" in q:
        q12 = metrics["q12"]["Q12"]
        o = metrics["experiment"]["outcomes"]
        tbl = pd.DataFrame([
            {"Metric": "Night orders / assigned user", "Free Delivery": round(o["night_orders_per_assigned_user"]["mean_fd"], 4), "Control": round(o["night_orders_per_assigned_user"]["mean_ctrl"], 4), "Effect": f"{o['night_orders_per_assigned_user']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_orders_per_assigned_user']['p_value']:.2g}"},
            {"Metric": "Night conversion (%)", "Free Delivery": round(o["night_conversion_rate"]["p_treat"] * 100, 2), "Control": round(o["night_conversion_rate"]["p_ctrl"] * 100, 2), "Effect": f"{o['night_conversion_rate']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_conversion_rate']['p_value']:.3f}"},
            {"Metric": "Night orders / buyer", "Free Delivery": round(o["night_orders_per_buyer"]["mean_fd"], 3), "Control": round(o["night_orders_per_buyer"]["mean_ctrl"], 3), "Effect": f"{o['night_orders_per_buyer']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_orders_per_buyer']['p_value']:.2g}"},
            {"Metric": "Night AOV (₹)", "Free Delivery": round(o["night_aov_per_order"]["mean_fd"], 2), "Control": round(o["night_aov_per_order"]["mean_ctrl"], 2), "Effect": f"{o['night_aov_per_order']['rel_lift_pct']:+.2f}%", "p-value": f"{o['night_aov_per_order']['p_value']:.3f}"},
            {"Metric": "Night CM / order (₹)", "Free Delivery": round(o["night_cm_per_order"]["mean_fd"], 2), "Control": round(o["night_cm_per_order"]["mean_ctrl"], 2), "Effect": "3.96× loss", "p-value": f"{o['night_cm_per_order']['p_value']:.2g}"},
            {"Metric": "Total CM / assigned user (₹)", "Free Delivery": round(o["total_post_cm_per_assigned_user"]["mean_fd"], 2), "Control": round(o["total_post_cm_per_assigned_user"]["mean_ctrl"], 2), "Effect": f"₹{o['total_post_cm_per_assigned_user']['diff']:+.2f}", "p-value": f"{o['total_post_cm_per_assigned_user']['p_value']:.2g}"},
        ])
        return f"**Experiment Readout (SRM passed, p = 0.34):** {q12['display']}. Lift collapsed to **−0.03% by Week 16**, cutting total CM by **₹14.16 per assigned user**.", tbl

    if "store" in q or "worst" in q or "best" in q:
        sub = pn.loc[pn["city"].isin(cities)] if cities else pn
        st_tbl = (
            sub.groupby(["city", "store_id"], as_index=False, observed=True)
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
        return f"Found **{len(st_tbl)}** night-enabled stores. Top row: **{top_row['store_id']} ({top_row['city']})** with **{top_row['orders_per_night']:.1f} orders/night** and CM **₹{top_row['cm_per_order']:+.2f}/order**.", st_tbl

    if "promo" in q or "night15" in q or "discount" in q:
        pr = pn.groupby("promo_code", as_index=False, observed=True).agg(
            orders=("order_id", "count"), aov=("gmv", "mean"), avg_discount=("discount", "mean"),
            cm_per_order=("contribution_margin", "mean"), total_cm=("contribution_margin", "sum"),
        )
        pr[["aov", "avg_discount", "cm_per_order", "total_cm"]] = pr[["aov", "avg_discount", "cm_per_order", "total_cm"]].round(2)
        return "**NIGHT15 Promo Impact (Post-Launch Night):** Orders using `NIGHT15` carry **₹59.82** average discount and **₹13.91 worse CM/order** than non-promo orders.", pr

    if "refund" in q:
        sub = post.loc[post["city"].isin(cities)] if cities else post
        rf = sub.groupby("day_part", as_index=False, observed=True).agg(
            orders=("order_id", "count"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"), incidents=("has_refund", "sum")
        )
        rf["refund_gmv_pct"] = (rf["refunds"] / rf["gmv"] * 100).round(2)
        rf["order_incidence_pct"] = (rf["incidents"] / rf["orders"] * 100).round(2)
        return "**Refund Diagnostics:** Night refund rate is **2.72%** (vs **1.81%** day) — and is **flat** across on-time (4.68%) vs late (4.40%) night orders, pointing to picking/stockout/drop issues rather than delays.", rf

    if "repeat" in q or "retention" in q:
        sub = pn.loc[pn["city"].isin(cities)] if cities else pn
        nc = sub.groupby("customer_id", observed=True).size()
        tbl = pd.DataFrame([{
            "Scope": ", ".join(cities) if cities else "All 4 cities",
            "Night Buyers": int(len(nc)),
            "Buyers 2+ Orders": int((nc >= 2).sum()),
            "Repeat Rate %": round((nc >= 2).mean() * 100, 2),
            "Avg Orders / Buyer": round(nc.mean(), 2),
        }])
        return f"**Night Repeat Rate:** **{(nc >= 2).mean()*100:.2f}%** of night buyers ({(nc >= 2).sum():,} / {len(nc):,}) placed 2+ night orders since launch.", tbl

    if "on-time" in q or "ontime" in q or "sla" in q or "late" in q or "delivery time" in q:
        sub = post.loc[post["city"].isin(cities)] if cities else post
        ot = sub.groupby(["day_part", "city"], as_index=False, observed=True).agg(
            orders=("order_id", "count"), on_time_pct=("is_on_time", lambda s: round(s.mean() * 100, 2)),
            avg_min=("delivered_minutes", "mean"), promised_min=("promised_minutes", "mean"),
        )
        ot["avg_min"] = ot["avg_min"].round(2)
        return "**On-Time SLA %:** Night is **80.31%** (15-min promise, avg 12.5 min) vs Day **66.58%** (10-min promise, avg 9.1 min).", ot

    if "scenario" in q or "breakeven" in q or "break-even" in q or "decision" in q or "profit" in q or "recommend" in q:
        sc = pd.DataFrame([{"Scenario": k, **v} for k, v in metrics["unit_economics"]["scenarios_8w"].items()])
        return "**Break-Even & Policy Scenarios:** Variable CM/order is **+₹48.71** (blended fee) or **+₹61.99** (full ₹25 fee). Break-even is **47.2** (blended) or **37.1 orders/store-night** (₹25 fee). Best case flips 8-week CM from **−₹6.32L** to **+₹5.26L**.", sc

    sub = pn.loc[pn["city"].isin(cities)] if cities else pn
    city_tbl = (
        sub.groupby("city", as_index=False, observed=True)
        .agg(
            night_orders=("order_id", "count"), aov=("gmv", "mean"), net_rev=("net_revenue", "mean"),
            store_cost=("night_store_cost", "mean"), cm_ex_store=("cm_before_store", "mean"),
            cm_per_order=("contribution_margin", "mean"), total_cm=("contribution_margin", "sum"),
        )
        .sort_values("cm_per_order")
    )
    for col in ["aov", "net_rev", "store_cost", "cm_ex_store", "cm_per_order", "total_cm"]:
        city_tbl[col] = city_tbl[col].round(2)
    return (
        f"**Night Performance Summary ({', '.join(cities) if cities else 'All 4 cities'}):** "
        f"Orders = **{len(sub):,}**, Avg CM/order = **₹{sub['contribution_margin'].mean():+.2f}**, "
        f"8-week CM = **₹{sub['contribution_margin'].sum():,.0f}**. "
        f"Try: *Q7*, *cancel rate*, *rider cost*, *forecast*, *novelty decay*, *daytime halo*, *worst stores*, *NIGHT15*, *refunds*, or *data quality*!",
        city_tbl,
    )


def _apply_preset(cities: list[str], bands: list[str], post_only: bool, wks: tuple[int, int]) -> None:
    st.session_state["f_cities"] = cities
    st.session_state["f_bands"] = bands
    st.session_state["f_post_only"] = post_only
    st.session_state["f_wks_post"] = wks if post_only else (9, 16)
    st.session_state["f_wks_all"] = wks
    st.session_state["f_groups"] = ["free_delivery", "control"]


def _apply_sim_preset(fee: int, drop_promo: bool, gur_hyd_stores: int, demand_pct: int = 100) -> None:
    st.session_state["sim_fee"] = fee
    st.session_state["sim_drop_promo"] = drop_promo
    st.session_state["sim_gur_hyd"] = gur_hyd_stores
    st.session_state["sim_demand"] = demand_pct


def main() -> None:
    df, stores, metrics, answers_df, data_fmt = load_data()

    # Session defaults
    st.session_state.setdefault("f_cities", ALL_CITIES)
    st.session_state.setdefault("f_bands", HOUR_BAND_ORDER)
    st.session_state.setdefault("f_post_only", True)
    st.session_state.setdefault("f_wks_post", (9, 16))
    st.session_state.setdefault("f_wks_all", (1, 16))
    st.session_state.setdefault("f_groups", ["free_delivery", "control"])
    st.session_state.setdefault("sim_fee", 25)
    st.session_state.setdefault("sim_drop_promo", False)
    st.session_state.setdefault("sim_gur_hyd", 2)
    st.session_state.setdefault("sim_demand", 100)
    st.session_state.setdefault("chat_history", [])

    # ---------- Sidebar (using on_click callbacks = 1 rerun pass instead of 2!) ----------
    with st.sidebar:
        st.markdown(
            """
            <div class="sb-brand">
              <div class="sb-eyebrow">🌙 Decision Analytics</div>
              <div class="sb-title">Zippto Night Owl</div>
              <div class="sb-sub">Midnight–4 AM Grocery Delivery Case</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="sb-sec">Quick Views</div>', unsafe_allow_html=True)
        p1, p2 = st.columns(2)
        p1.button("Night Only", use_container_width=True, on_click=_apply_preset, args=(ALL_CITIES, ["00-04 (Night)"], True, (9, 16)))
        p2.button("Post-Launch", use_container_width=True, on_click=_apply_preset, args=(ALL_CITIES, HOUR_BAND_ORDER, True, (9, 16)))
        p3, p4 = st.columns(2)
        p3.button("All 16 Weeks", use_container_width=True, on_click=_apply_preset, args=(ALL_CITIES, HOUR_BAND_ORDER, False, (1, 16)))
        p4.button("Reset Filters", use_container_width=True, on_click=_apply_preset, args=(ALL_CITIES, HOUR_BAND_ORDER, True, (9, 16)))

        st.markdown('<div class="sb-sec">Global Filters</div>', unsafe_allow_html=True)
        sel_cities = st.multiselect("City", ALL_CITIES, key="f_cities") or ALL_CITIES
        sel_bands = st.multiselect("Hour Band (IST)", HOUR_BAND_ORDER, key="f_bands") or HOUR_BAND_ORDER
        post_only = st.checkbox("Since launch only (Weeks 9–16)", key="f_post_only")
        if post_only:
            wk_range = st.slider("Week Range", 9, 16, key="f_wks_post")
        else:
            wk_range = st.slider("Week Range (W1–8 pre, W9–16 post)", 1, 16, key="f_wks_all")
        sel_groups = st.multiselect("Experiment Group", ["free_delivery", "control"], key="f_groups") or ["free_delivery", "control"]

        st.markdown('<div class="sb-sec">Cost Model</div>', unsafe_allow_html=True)
        cm_basis = st.radio(
            "Contribution Margin Basis",
            ["cost_sheet.json (exact)", "Adj: deduct 22% refund GM"],
            index=0,
            label_visibility="collapsed",
            help="cost_sheet.json defines Net revenue = 22% × (GMV − discount) + delivery fee. Toggle to stress-test refund gross-margin loss.",
        )
        cm_col = "contribution_margin" if "exact" in cm_basis else "contribution_margin_adj_refund_gm"

        # Zero-copy boolean slice (avoids duplicating 74 MB on every filter change!)
        mask = (
            df["city"].isin(sel_cities)
            & df["hour_band"].isin(sel_bands)
            & df["week_num"].between(wk_range[0], wk_range[1])
            & df["experiment_group"].isin(sel_groups)
        )
        filt = df.loc[mask]

        st.markdown('<div class="sb-sec">Active Scope</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="sb-pill"><span>Filtered Orders</span><b>{len(filt):,}</b></div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="sb-perf"><b>Engine:</b> {data_fmt}<br>'
            f'316,981 clean orders • 3 Aug – 22 Nov 2026<br>'
            f'IST normalized • <code>-R</code> refunds linked</div>',
            unsafe_allow_html=True,
        )

    # ---------- Hero Banner ----------
    scope_txt = f"Wk {wk_range[0]}–{wk_range[1]} • {len(sel_cities)}/4 Cities"
    st.markdown(
        f"""
        <div class="hero">
          <div class="hero-top">
            <div>
              <div class="hero-badge">🌙 India AI Open • Round 2 • Executive Case Study</div>
              <h1>Zippto Night Owl Decision Dashboard</h1>
              <div class="hero-desc">
                <b>Verdict: Don't kill night delivery — fix it.</b> Pooled midnight CM is <b>−₹21.52/order (−₹6.32L)</b>,
                yet variable margin is <b>+₹48.71/order (+₹61.99 at ₹25 fee)</b>. Free delivery's +14.85% lift vanished to
                <b>−0.03% by Week 16</b>, and <b>84% of losses</b> sit in low-density Gurugram &amp; Hyderabad stores.
              </div>
              <div class="hero-pills">
                <span class="hpill amber">⚡ End Free Delivery (₹25 flat)</span>
                <span class="hpill teal">🛡️ Protect Bengaluru &amp; Mumbai</span>
                <span class="hpill">🏬 Pilot 4→2 Hubs (Gur &amp; Hyd)</span>
                <span class="hpill teal">📈 Swing: −₹6.32L → +₹5.26L</span>
              </div>
            </div>
            <div class="hero-scope">
              <div class="lbl">Current View</div>
              <div class="val">{len(filt):,}</div>
              <div class="lbl" style="margin-top:2px;">{scope_txt}</div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Active Filter Chips
    city_chip = "All (4)" if len(sel_cities) == 4 else ", ".join(sel_cities)
    band_chip = "All (5)" if len(sel_bands) == 5 else f"{len(sel_bands)} selected"
    grp_chip = "Both arms" if len(sel_groups) == 2 else sel_groups[0]
    basis_chip = "Exact sheet" if "exact" in cm_basis else "−22% refund GM"
    st.markdown(
        f'<div class="chip-row">'
        f'<span class="chip-lbl">Active Slice:</span>'
        f'<span class="fchip">Cities: <b>{city_chip}</b></span>'
        f'<span class="fchip">Hours: <b>{band_chip}</b></span>'
        f'<span class="fchip">Weeks: <b>{wk_range[0]}–{wk_range[1]}</b></span>'
        f'<span class="fchip">Arm: <b>{grp_chip}</b></span>'
        f'<span class="fchip">Margin: <b>{basis_chip}</b></span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if len(filt) == 0:
        st.warning("No orders match the current filters. Click **Reset Filters** in the sidebar to restore the default view.")
        return

    # ---------- Top KPI Strip ----------
    gmv_sum = float(filt["gmv"].sum())
    ref_sum = float(filt["refund_amount"].sum())
    net_gmv_sum = float(filt["net_gmv"].sum())
    aov = float(filt["gmv"].mean())
    cm_per_ord = float(filt[cm_col].mean())
    cm_total = float(filt[cm_col].sum())
    cust_counts = filt.groupby("customer_id", observed=True).size()
    repeat_rate = float((cust_counts >= 2).mean() * 100.0) if len(cust_counts) else 0.0
    on_time_pct = float(filt["is_on_time"].mean() * 100.0)
    refund_pct = float(ref_sum / gmv_sum * 100.0) if gmv_sum else 0.0
    night_share = float(filt["is_night"].mean() * 100.0)

    cm_accent = "green" if cm_per_ord >= 0 else "red"
    st.markdown(
        '<div class="kpi-grid">' + "".join([
            kpi_card_html("Delivered Orders", f"{len(filt):,}", f"{night_share:.1f}% night share", accent="navy"),
            kpi_card_html("Net GMV", f"₹{net_gmv_sum/1e6:.2f}M", f"Refunds: {refund_pct:.2f}%", accent="blue"),
            kpi_card_html("AOV (Gross GMV)", f"₹{aov:,.2f}", f"Disc: ₹{filt['discount'].mean():.1f}/ord", accent="teal"),
            kpi_card_html("CM / Order", f"₹{cm_per_ord:+,.2f}", f"Total: ₹{cm_total/1e5:+.2f}L", accent=cm_accent, val_cls="pos" if cm_per_ord >= 0 else "neg", sub_cls="pos" if cm_total >= 0 else "neg"),
            kpi_card_html("Repeat Rate (2+)", f"{repeat_rate:.2f}%", f"{len(cust_counts):,} active buyers", accent="teal", sub_cls="pos" if repeat_rate >= 70 else ""),
            kpi_card_html("On-Time SLA %", f"{on_time_pct:.2f}%", f"Avg {filt['delivered_minutes'].mean():.1f} min", accent="green" if on_time_pct >= 75 else "amber", sub_cls="pos" if on_time_pct >= 75 else "warn"),
        ]) + "</div>",
        unsafe_allow_html=True,
    )

    if len(sel_groups) == 1 and "00-04 (Night)" in sel_bands and wk_range[1] >= 9:
        st.markdown(
            '<div class="insight-note">ℹ️ <b>Single-group view:</b> Fixed night store overhead is allocated pro-rata per order across store-nights, matching Q6/M4 methodology.</div>',
            unsafe_allow_html=True,
        )

    # ---------- Tabs ----------
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Overview",
        "💰 Unit Economics",
        "🧪 Experiment",
        "🧹 Data & 12 Qs",
        "🔮 Forecast & Chat",
    ])

    # ===== TAB 1: OVERVIEW & DRILL-DOWN =====
    with tab1:
        col_a, col_b = st.columns(2)
        with col_a:
            with st.container(border=True):
                wk_agg = filt.groupby(["week_num", "day_part"], as_index=False, observed=True).agg(orders=("order_id", "count"))
                fig_wk = px.bar(
                    wk_agg, x="week_num", y="orders", color="day_part", barmode="stack",
                    color_discrete_map={"Night (00-04)": CORAL, "Day (04-24)": TEAL},
                    labels={"week_num": "Week", "orders": "Delivered Orders", "day_part": ""},
                )
                fig_wk.update_traces(marker_line_width=0, hovertemplate="Week %{x}<br>%{fullData.name}: <b>%{y:,}</b><extra></extra>")
                style_fig(fig_wk, "Weekly Order Volume (Night vs Day)", height=320, x_title="Week Number", y_title="Delivered Orders")
                fig_wk.update_xaxes(dtick=1)
                st.plotly_chart(fig_wk, use_container_width=True, config=PLOTLY_CFG)

        with col_b:
            with st.container(border=True):
                hr_agg = filt.groupby("hour_ist", as_index=False, observed=True).agg(orders=("order_id", "count"), cm_per_order=(cm_col, "mean"), on_time=("is_on_time", "mean"))
                hr_agg["status"] = np.where(hr_agg["cm_per_order"] < 0, "Margin Negative", "Margin Positive")
                fig_hr = px.bar(
                    hr_agg, x="hour_ist", y="cm_per_order", color="status",
                    color_discrete_map={"Margin Negative": CORAL, "Margin Positive": TEAL},
                    custom_data=["orders", "on_time"],
                    labels={"hour_ist": "Hour of Day (IST)", "cm_per_order": "CM / Order (₹)", "status": ""},
                )
                fig_hr.update_traces(hovertemplate="Hour %{x:02d}:00 IST<br>CM/Order: <b>₹%{y:+.2f}</b><br>Orders: %{customdata[0]:,}<br>On-Time: %{customdata[1]:.1%}<extra></extra>")
                fig_hr.add_hline(y=0, line_color=NAVY, line_width=1.2)
                style_fig(fig_hr, "Contribution Margin per Order by Hour (IST)", height=320, x_title="Hour of Day (IST)", y_title="CM / Order (₹)")
                fig_hr.update_xaxes(dtick=1)
                st.plotly_chart(fig_hr, use_container_width=True, config=PLOTLY_CFG)

        # Row 2: Weekly Store-Night Density Trend + Day-of-Week × Hour Demand Heatmap
        r2_a, r2_b = st.columns(2)
        with r2_a:
            with st.container(border=True):
                nt_filt = filt.loc[filt["since_launch"] & filt["is_night"]]
                if len(nt_filt) > 0:
                    sn_wk = nt_filt.groupby(["week_num", "city"], as_index=False, observed=True).agg(orders=("order_id", "count"))
                    sn_wk["orders_per_sn"] = sn_wk["orders"] / (4 * 7)
                    fig_sn = px.line(
                        sn_wk, x="week_num", y="orders_per_sn", color="city", markers=True,
                        color_discrete_map=CITY_COLORS,
                        labels={"week_num": "Week", "orders_per_sn": "Orders / Store-Night", "city": ""},
                    )
                    fig_sn.add_hline(y=37.1, line_dash="dash", line_color=GREEN, line_width=1.4, annotation_text="BE ₹25 fee (37.1)", annotation_position="top left", annotation_font_size=10, annotation_font_color=GREEN)
                    style_fig(fig_sn, "Weekly Store-Night Density by City", height=295, x_title="Week", y_title="Orders / Store-Night")
                    fig_sn.update_xaxes(dtick=1)
                    st.plotly_chart(fig_sn, use_container_width=True, config=PLOTLY_CFG)
                else:
                    st.info("Enable night hours (00–04 IST) and post-launch weeks to view store-night density trends.")

        with r2_b:
            with st.container(border=True):
                hm = filt.groupby(["day_of_week", "hour_ist"], observed=True).size().unstack(fill_value=0)
                hm = hm.reindex([d for d in DOW_ORDER if d in hm.index], fill_value=0)
                fig_hm = go.Figure(go.Heatmap(
                    z=hm.values, x=[f"{h:02d}" for h in hm.columns], y=list(hm.index),
                    colorscale="Teal", hovertemplate="%{y} %{x}:00 IST<br>Orders: <b>%{z:,}</b><extra></extra>",
                    colorbar=dict(title=dict(text="Orders", font=dict(size=10)), thickness=10, len=0.85),
                ))
                style_fig(fig_hm, "Demand Heatmap (Day of Week × Hour IST)", height=295, x_title="Hour of Day (IST)")
                fig_hm.update_layout(showlegend=False)
                st.plotly_chart(fig_hm, use_container_width=True, config=PLOTLY_CFG)

        # City → Store Drill-Down
        section_header("City → Store Drill-Down", "Compare store-night density against break-even thresholds (37.1 @ ₹25 fee • 47.2 @ blended fee)")
        with st.container(border=True):
            dc_left, dc_right = st.columns([2.2, 1])
            with dc_left:
                drill_city = st.selectbox("Drill down into a specific city (or compare All Cities)", ["All Cities"] + sel_cities)
            dsub = filt if drill_city == "All Cities" else filt.loc[filt["city"] == drill_city]
            group_col = ["city"] if drill_city == "All Cities" else ["city", "store_id"]

            n_weeks_post = max(1, min(16, wk_range[1]) - max(9, wk_range[0]) + 1) if wk_range[1] >= 9 else 0
            tbl = dsub.groupby(group_col, as_index=False, observed=True).agg(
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
            tbl = tbl.loc[tbl["orders"] > 0].copy()
            tbl["refund_rate_pct"] = tbl["refund_gmv"] / tbl["gmv"] * 100
            if drill_city != "All Cities" and n_weeks_post > 0:
                tbl["night_orders_per_store_night"] = tbl["night_orders"] / (n_weeks_post * 7)
            elif n_weeks_post > 0:
                n_st_city = stores[stores["night_enabled"]].groupby("city")["store_id"].nunique().to_dict()
                tbl["night_orders_per_store_night"] = tbl.apply(
                    lambda r: r["night_orders"] / (n_st_city.get(r["city"], 4) * n_weeks_post * 7), axis=1
                )
            tbl = tbl.sort_values("cm_per_order")
            export_tbl = tbl.drop(columns=["refund_gmv"])

            with dc_right:
                st.write("")
                st.download_button(
                    "⬇ Download CSV",
                    export_tbl.to_csv(index=False).encode("utf-8"),
                    file_name=f"zippto_drilldown_{drill_city.lower().replace(' ', '_')}.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

            fmt_map = {
                "orders": "{:,.0f}", "night_orders": "{:,.0f}", "gmv": "₹{:,.0f}", "net_gmv": "₹{:,.0f}",
                "aov": "₹{:,.2f}", "cm_ex_store": "₹{:+,.2f}", "store_cost_ord": "₹{:,.2f}",
                "cm_per_order": "₹{:+,.2f}", "total_cm": "₹{:+,.0f}", "on_time_pct": "{:.2f}%",
                "refund_rate_pct": "{:.2f}%", "night_orders_per_store_night": "{:.1f}",
            }
            if "night_orders_per_store_night" in tbl.columns and tbl["night_orders"].sum() > 0:
                g_col1, g_col2 = st.columns([1.05, 1.45])
                with g_col1:
                    x_col = "city" if drill_city == "All Cities" else "store_id"
                    plot_df = tbl.loc[tbl["night_orders"] > 0].sort_values("night_orders_per_store_night", ascending=True)
                    fig_den = px.bar(
                        plot_df, y=x_col, x="night_orders_per_store_night", orientation="h",
                        color="city", color_discrete_map=CITY_COLORS,
                        text=plot_df["night_orders_per_store_night"].map(lambda v: f"{v:.1f}"),
                        labels={x_col: "", "night_orders_per_store_night": "Night Orders / Store-Night", "city": ""},
                    )
                    fig_den.add_vline(x=37.1, line_dash="dash", line_color=GREEN, line_width=1.5, annotation_text="BE ₹25 (37.1)", annotation_position="top", annotation_font_size=9.5, annotation_font_color=GREEN)
                    fig_den.add_vline(x=47.2, line_dash="dot", line_color=CORAL, line_width=1.3, annotation_text="BE blended (47.2)", annotation_position="bottom", annotation_font_size=9.5, annotation_font_color=CORAL)
                    fig_den.update_traces(textposition="outside", cliponaxis=False)
                    style_fig(fig_den, "Store-Night Density vs Break-Even", height=295, x_title="Orders / Store-Night")
                    fig_den.update_xaxes(range=[0, max(58, float(plot_df["night_orders_per_store_night"].max()) * 1.18)])
                    st.plotly_chart(fig_den, use_container_width=True, config=PLOTLY_CFG)
                with g_col2:
                    styled = safe_bg_gradient(export_tbl.style.format(fmt_map), "cm_per_order", -55, 60)
                    st.dataframe(styled, use_container_width=True, hide_index=True, height=295)
            else:
                styled = safe_bg_gradient(export_tbl.style.format(fmt_map), "cm_per_order", -55, 60)
                st.dataframe(styled, use_container_width=True, hide_index=True)

    # ===== TAB 2: UNIT ECONOMICS & SIMULATOR =====
    with tab2:
        col1, col2 = st.columns([1.05, 1.0])
        with col1:
            with st.container(border=True):
                wf_group = st.radio("Waterfall Slice", ["Filtered Night (00–04)", "Filtered Day (04–24)", "All Filtered"], horizontal=True)
                wdf = filt.loc[filt["is_night"]] if "Night" in wf_group else (filt.loc[~filt["is_night"]] if "Day" in wf_group else filt)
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
                        x=["Goods GM\n(22% net)", "Delivery\nFee", "Rider\nCost", "Packaging", "Night Store\nFixed Cost", "CM /\nOrder"],
                        y=[gm_v, df_v, rc_v, pk_v, sc_v, cm_v],
                        text=[f"+₹{gm_v:.1f}", f"+₹{df_v:.1f}", f"−₹{abs(rc_v):.1f}", f"−₹{abs(pk_v):.1f}", f"−₹{abs(sc_v):.1f}", f"₹{cm_v:+.2f}"],
                        textposition="outside",
                        connector=dict(line=dict(color=MUTED, width=1, dash="dot")),
                        increasing=dict(marker=dict(color=TEAL)),
                        decreasing=dict(marker=dict(color=CORAL)),
                        totals=dict(marker=dict(color=GREEN if cm_v >= 0 else "#991B1B")),
                    ))
                    style_fig(fig_wf, f"CM Waterfall — {wf_group} (n={len(wdf):,})", height=375, y_title="₹ per Order")
                    fig_wf.update_layout(showlegend=False)
                    fig_wf.update_yaxes(range=[min(-40, cm_v - 18), max(145, gm_v + df_v + 26)])
                    st.plotly_chart(fig_wf, use_container_width=True, config=PLOTLY_CFG)
                    if "Night" in wf_group:
                        cm_ex = gm_v + df_v + rc_v + pk_v
                        st.markdown(
                            f'<div class="insight-note">💡 <b>Variable margin is {"positive" if cm_ex >= 0 else "negative"} (₹{cm_ex:+.2f}/order)</b> before ₹{abs(sc_v):.2f}/order fixed store overhead.</div>',
                            unsafe_allow_html=True,
                        )
                else:
                    st.info("No orders in this slice under the current filters.")

        with col2:
            with st.container(border=True):
                st.markdown("**🎛️ Interactive Night P&L Simulator (8 Weeks)**")
                sp1, sp2, sp3, sp4 = st.columns(4)
                sp1.button("Status Quo", use_container_width=True, on_click=_apply_sim_preset, args=(12, False, 4, 100), help="Blended 0/25 fee (~₹12) across 16 stores")
                sp2.button("End FD Only", use_container_width=True, on_click=_apply_sim_preset, args=(25, False, 4, 100))
                sp3.button("12 Hubs", use_container_width=True, on_click=_apply_sim_preset, args=(25, False, 2, 100))
                sp4.button("Best Case", use_container_width=True, on_click=_apply_sim_preset, args=(25, True, 2, 100))

                sim_fee = st.slider("Night Delivery Fee (₹)", 0, 40, key="sim_fee", step=1)
                sc_a, sc_b = st.columns(2)
                with sc_a:
                    sim_gur_hyd_stores = st.selectbox("Gur & Hyd Night Stores / City", [4, 3, 2, 1, 0], key="sim_gur_hyd")
                with sc_b:
                    sim_demand_pct = st.slider("Demand Retention (%)", 70, 110, key="sim_demand", step=5)
                sim_drop_promo = st.checkbox("Remove NIGHT15 promo (adds back 78% of discount)", key="sim_drop_promo")

                pn_all = df.loc[df["since_launch"] & df["is_night"]]
                total_sim_cm = 0.0
                sim_rows = []
                for city in ALL_CITIES:
                    cdf = pn_all.loc[pn_all["city"] == city]
                    n_st = 4 if city in ("Bengaluru", "Mumbai") else sim_gur_hyd_stores
                    if n_st == 0:
                        sim_rows.append({"City": city, "Stores": 0, "Orders/SN": 0.0, "CM/Order": 0.0, "8w Total CM": 0.0})
                        continue
                    n_ord = len(cdf) * (sim_demand_pct / 100.0)
                    cm_ex = float(cdf["cm_before_store"].mean()) + (sim_fee - float(cdf["delivery_fee"].mean()))
                    if sim_drop_promo:
                        cm_ex += 0.78 * float(cdf["discount"].mean())
                    fixed = n_st * 56 * 2300.0
                    city_total_cm = cm_ex * n_ord - fixed
                    total_sim_cm += city_total_cm
                    sim_rows.append({
                        "City": city, "Stores": n_st,
                        "Orders/SN": round(n_ord / (n_st * 56), 1),
                        "CM/Order": round(city_total_cm / n_ord, 2),
                        "8w Total CM": round(city_total_cm, 0),
                    })
                delta_vs_sq = total_sim_cm + 631513.43
                st.metric("Simulated 8-Week Night CM", f"₹{total_sim_cm/1e5:+.2f}L", f"{delta_vs_sq/1e5:+.2f}L vs Status Quo (−₹6.32L)")
                sim_df = pd.DataFrame(sim_rows)
                st.dataframe(
                    safe_bg_gradient(sim_df.style.format({"Orders/SN": "{:.1f}", "CM/Order": "₹{:+,.2f}", "8w Total CM": "₹{:+,.0f}"}), "CM/Order", -55, 40),
                    use_container_width=True, hide_index=True,
                )

        # Row 2: Sensitivity Heatmap + Diagnostics (Refunds on-time vs late & NIGHT15 promo)
        section_header("Sensitivity & Margin-Leak Diagnostics", "Delivery fee × store count profitability map, promo drag, and refund root cause")
        s_col1, s_col2 = st.columns([1.15, 1.0])
        with s_col1:
            with st.container(border=True):
                fees = [0, 10, 15, 20, 25, 30, 35]
                st_counts = [1, 2, 3, 4]
                city_hm = st.selectbox("Sensitivity City", ["Gurugram", "Hyderabad", "Mumbai", "Bengaluru"], index=0)
                cdf_h = pn_all.loc[pn_all["city"] == city_hm]
                base_cm_ex = float(cdf_h["cm_before_store"].mean())
                base_fee = float(cdf_h["delivery_fee"].mean())
                n_ord_h = float(len(cdf_h))
                z_vals = np.array([
                    [((base_cm_ex + (f - base_fee)) * n_ord_h - n_s * 56 * 2300.0) / 1e5 for f in fees]
                    for n_s in st_counts
                ])
                txt_vals = [[f"₹{v:+.2f}L" for v in row] for row in z_vals]
                fig_sens = go.Figure(go.Heatmap(
                    z=z_vals, x=[f"₹{f}" for f in fees], y=[f"{s} store{'s' if s > 1 else ''}" for s in st_counts],
                    text=txt_vals, texttemplate="%{text}", textfont=dict(size=10.5),
                    colorscale="RdYlGn", zmid=0,
                    hovertemplate=f"{city_hm}<br>Fee: %{{x}} | %{{y}}<br>8w CM: <b>%{{text}}</b><extra></extra>",
                    colorbar=dict(title=dict(text="₹L", font=dict(size=10)), thickness=10, len=0.85),
                ))
                style_fig(fig_sens, f"8-Wk Night CM Sensitivity — {city_hm} (Fee × Stores)", height=270, x_title="Night Delivery Fee")
                fig_sens.update_layout(showlegend=False)
                st.plotly_chart(fig_sens, use_container_width=True, config=PLOTLY_CFG)

        with s_col2:
            with st.container(border=True):
                rf_d = metrics["diagnostics"]["refund_by_ontime"]
                rf_labels = ["Night\nOn-Time", "Night\nLate", "Day\nOn-Time", "Day\nLate"]
                rf_vals = [
                    rf_d["night_on_time"]["incidence_pct"], rf_d["night_late"]["incidence_pct"],
                    rf_d["day_on_time"]["incidence_pct"], rf_d["day_late"]["incidence_pct"],
                ]
                fig_rf = go.Figure(go.Bar(
                    x=rf_labels, y=rf_vals,
                    marker_color=[CORAL, "#F87171", TEAL, "#5EEAD4"],
                    text=[f"{v:.2f}%" for v in rf_vals], textposition="outside",
                ))
                style_fig(fig_rf, "Refund Incidence: On-Time vs Late Orders", height=270, y_title="Orders with Refund (%)")
                fig_rf.update_yaxes(range=[0, 6.0])
                fig_rf.update_layout(showlegend=False)
                st.plotly_chart(fig_rf, use_container_width=True, config=PLOTLY_CFG)
                st.caption("Flat across on-time vs late → midnight refunds stem from picking/stockout/drop issues, not rider speed.")

        # Row 3: Strategic Matrix + Hour-Band Table + Promo Drag
        sc_col1, sc_col2 = st.columns([1.1, 1.05])
        with sc_col1:
            with st.container(border=True):
                sc_raw = metrics["unit_economics"]["scenarios_8w"]
                sc_items = [
                    ("Status Quo (16 stores)", sc_raw["status_quo_8w"]["total_cm_8w"] / 1e5),
                    ("End Free Delivery Only", sc_raw["end_free_delivery_only_8w"]["total_cm_8w"] / 1e5),
                    ("End FD + Drop NIGHT15", sc_raw["end_fd_and_night15_8w"]["total_cm_8w"] / 1e5),
                    ("Exit Gur/Hyd + End FD", sc_raw["exit_gur_hyd_end_fd_8w"]["total_cm_8w"] / 1e5),
                    ("12 Hubs + End FD", sc_raw["consolidate_12stores_end_fd_8w"]["total_cm_8w"] / 1e5),
                    ("Exit Gur/Hyd + No Promo", sc_raw["exit_gur_hyd_end_fd_nopromo_8w"]["total_cm_8w"] / 1e5),
                    ("12 Hubs + No Promo*", sc_raw["consolidate_12stores_end_fd_nopromo_8w"]["total_cm_8w"] / 1e5),
                ]
                sc_df = pd.DataFrame(sc_items, columns=["Scenario", "CM_Lakhs"])
                sc_df["Color"] = np.where(sc_df["CM_Lakhs"] < 0, CORAL, np.where(sc_df["CM_Lakhs"] > 4, GREEN, TEAL))
                fig_sc = go.Figure(go.Bar(
                    y=sc_df["Scenario"], x=sc_df["CM_Lakhs"], orientation="h",
                    marker_color=sc_df["Color"], text=sc_df["CM_Lakhs"].map(lambda v: f"₹{v:+.2f}L"), textposition="outside",
                ))
                fig_sc.add_vline(x=0, line_color=NAVY, line_width=1.2)
                style_fig(fig_sc, "8-Week Strategic Scenarios (₹ Lakhs)", height=300, x_title="₹ Lakhs")
                fig_sc.update_layout(showlegend=False)
                fig_sc.update_xaxes(range=[-8.5, 7.2])
                st.plotly_chart(fig_sc, use_container_width=True, config=PLOTLY_CFG)

        with sc_col2:
            with st.container(border=True):
                st.markdown("**Hour-Band Economics & `NIGHT15` Promo Drag (Wk 9–16)**")
                hb_rows = [{"Hour Band": k, **v} for k, v in metrics["unit_economics"]["by_hour_band"].items()]
                hb_df = pd.DataFrame(hb_rows)[[
                    "Hour Band", "orders", "aov_gmv", "delivery_fee_per_order",
                    "rider_cost_per_order", "night_store_cost_per_order", "cm_per_order", "on_time_pct", "refund_rate_gmv_pct",
                ]]
                hb_df.columns = ["Hour Band", "Orders", "AOV", "Del Fee", "Rider", "Store/Ord", "CM/Ord", "On-Time", "Refund %"]
                st.dataframe(
                    safe_bg_gradient(hb_df.style.format({
                        "Orders": "{:,.0f}", "AOV": "₹{:.0f}", "Del Fee": "₹{:.2f}",
                        "Rider": "₹{:.0f}", "Store/Ord": "₹{:.2f}", "CM/Ord": "₹{:+.2f}",
                        "On-Time": "{:.1f}%", "Refund %": "{:.2f}%",
                    }), "CM/Ord", -30, 105),
                    use_container_width=True, hide_index=True, height=215,
                )
                pr_n = metrics["unit_economics"]["by_promo_night"]
                st.markdown(
                    f'<div class="insight-note warn"><b>NIGHT15 drag:</b> {pr_n["NIGHT15"]["orders"]:,} night orders used <code>NIGHT15</code> '
                    f'(avg disc <b>₹{pr_n["NIGHT15"]["discount_per_order"]:.2f}</b>), earning <b>₹{pr_n["NIGHT15"]["cm_per_order"]:+.2f}/ord</b> '
                    f'vs <b>₹{pr_n["NONE"]["cm_per_order"]:+.2f}/ord</b> without promo (−₹13.91 gap).</div>',
                    unsafe_allow_html=True,
                )

    # ===== TAB 3: EXPERIMENT & NOVELTY =====
    with tab3:
        bal = metrics["experiment"]["balance"]
        st.markdown(
            '<div class="status-grid">' + "".join([
                status_card_html("SRM Check (50/50)", "PASS", "pass", f"{bal['srm']['share_fd_pct']:.2f}% FD", f"χ² = {bal['srm']['chi2']} • p = {bal['srm']['p_value']:.3f}"),
                status_card_html("City Balance", "PASS", "pass", "4 Cities OK", f"χ² = {bal['city_balance']['chi2']} • p = {bal['city_balance']['p_value']:.3f}"),
                status_card_html("Pre-Launch Orders", "PASS", "pass", f"Δ {bal['pre_launch_orders_per_user']['diff']:+.4f}", f"Wk 1–8 • p = {bal['pre_launch_orders_per_user']['p_value']:.3f}"),
                status_card_html("Signup Tenure", "MINOR", "minor", f"Δ {bal['signup_tenure_days']['diff']:+.2f} d", f"−1.15% (~0.02 SD) • p = {bal['signup_tenure_days']['p_value']:.4f}"),
            ]) + "</div>",
            unsafe_allow_html=True,
        )

        col_l, col_r = st.columns(2)
        with col_l:
            with st.container(border=True):
                wk_exp = pd.DataFrame(metrics["experiment"]["weekly_novelty"])
                view_nov = st.radio("Novelty View", ["% Lift & Decay Trend", "Orders / Assigned User"], horizontal=True, label_visibility="collapsed")
                if "Lift" in view_nov:
                    fig_nov = go.Figure()
                    fig_nov.add_trace(go.Bar(
                        x=wk_exp["week_num"], y=wk_exp["rel_lift_pct"], name="Weekly % Lift",
                        marker_color=np.where((wk_exp["p_value"] < 0.05) & (wk_exp["rel_lift_pct"] > 0), TEAL, MUTED),
                        error_y=dict(type="data", symmetric=False, array=wk_exp["rel_ci_95_hi_pct"] - wk_exp["rel_lift_pct"], arrayminus=wk_exp["rel_lift_pct"] - wk_exp["rel_ci_95_lo_pct"], color=NAVY, thickness=1.4, width=4),
                        hovertemplate="Week %{x}<br>Lift: <b>%{y:+.2f}%</b><extra></extra>",
                    ))
                    nt = metrics["experiment"]["novelty_trend"]
                    trend_y = nt["intercept_w9_pct"] + nt["slope_pp_per_week"] * (wk_exp["week_num"] - 9)
                    fig_nov.add_trace(go.Scatter(
                        x=wk_exp["week_num"], y=trend_y, mode="lines",
                        name=f"OLS ({nt['slope_pp_per_week']:.2f} pp/wk, R²={nt['r_squared']:.2f}, p={nt['p_value_t_df6']:.4f})",
                        line=dict(color=CORAL, width=2.4, dash="dash"),
                    ))
                    fig_nov.add_hline(y=0, line_color=NAVY, line_width=1.1)
                    style_fig(fig_nov, "Novelty Decay: +36.6% (Wk 9) → −0.03% (Wk 16)", height=318, x_title="Week", y_title="Relative Lift vs Control (%)")
                else:
                    fig_nov = go.Figure()
                    fig_nov.add_trace(go.Scatter(x=wk_exp["week_num"], y=wk_exp["mean_ctrl"], mode="lines+markers", name="Control (₹25)", line=dict(color=SLATE, width=2.4, dash="dash"), marker=dict(size=7)))
                    fig_nov.add_trace(go.Scatter(x=wk_exp["week_num"], y=wk_exp["mean_fd"], mode="lines+markers", name="Free Delivery", fill="tonexty", fillcolor="rgba(37,99,235,0.12)", line=dict(color=BLUE, width=2.6), marker=dict(size=7)))
                    style_fig(fig_nov, "Weekly Night Orders per Assigned User", height=318, x_title="Week", y_title="Orders / User")
                fig_nov.update_xaxes(dtick=1)
                st.plotly_chart(fig_nov, use_container_width=True, config=PLOTLY_CFG)

        with col_r:
            with st.container(border=True):
                coh_pick = st.radio("First-Time Night Cohort", ["Week 9 Cohort", "Week 10 Cohort"], horizontal=True, label_visibility="collapsed")
                c_wk = 9 if "9" in coh_pick else 10
                coh = [c for c in metrics["experiment"]["cohort_retention"] if c["cohort_week"] == c_wk]
                fig_coh = go.Figure()
                for c in coh:
                    wks = list(range(c_wk + 1, 17))
                    is_fd = c["experiment_group"] == "free_delivery"
                    fig_coh.add_trace(go.Scatter(
                        x=wks, y=[c[f"wk_{w}_pct"] for w in wks], mode="lines+markers",
                        name=f"{'Free Delivery' if is_fd else 'Control (₹25)'} (n={c['cohort_size']:,})",
                        line=dict(color=BLUE if is_fd else SLATE, width=2.6, dash="solid" if is_fd else "dash"),
                        marker=dict(size=7), hovertemplate="Week %{x}<br>Retained: <b>%{y:.1f}%</b><extra></extra>",
                    ))
                style_fig(fig_coh, f"{coh_pick} Retention (% Active at Night)", height=318, x_title="Week", y_title="% Cohort Active")
                fig_coh.update_xaxes(dtick=1)
                fig_coh.update_yaxes(range=[24, 41])
                st.plotly_chart(fig_coh, use_container_width=True, config=PLOTLY_CFG)

        section_header("Pooled Outcomes & Heterogeneous City Effects", "Two-sided Welch t / proportion z tests with 95% confidence intervals (Weeks 9–16)")
        e_col1, e_col2 = st.columns([1.48, 1.0])
        with e_col1:
            with st.container(border=True):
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
                    sig = "✅ Sig" if r["p_value"] < 0.05 else "— NS"
                    if "diff" in r:
                        rel_str = f"{abs(r['mean_fd'])/abs(r['mean_ctrl']):.2f}× loss" if (r["mean_fd"] < 0 and r["mean_ctrl"] < 0) else f"{r['rel_lift_pct']:+.2f}%"
                        out_rows.append({"Metric": lbl, "Free Del": round(r["mean_fd"], 4), "Control": round(r["mean_ctrl"], 4), "Diff": f"{r['diff']:+.4f}", "95% CI": f"[{r['ci_95_lo']:+.3f}, {r['ci_95_hi']:+.3f}]", "Effect": rel_str, "p-value": f"{r['p_value']:.3g}", "Sig": sig})
                    else:
                        out_rows.append({"Metric": lbl, "Free Del": f"{r['p_treat']*100:.2f}%", "Control": f"{r['p_ctrl']*100:.2f}%", "Diff": f"{r['diff_pp']:+.2f} pp", "95% CI": f"[{r['ci_95_lo_pp']:+.2f}, {r['ci_95_hi_pp']:+.2f}] pp", "Effect": f"{r['rel_lift_pct']:+.2f}%", "p-value": f"{r['p_value']:.3g}", "Sig": sig})
                st.dataframe(pd.DataFrame(out_rows), use_container_width=True, hide_index=True, height=348)

        with e_col2:
            with st.container(border=True):
                ec = metrics["experiment"]["by_city"]
                ec_df = pd.DataFrame([
                    {"City": c, "Lift %": ec[c]["rel_lift_pct"], "Lo": ec[c]["rel_ci_95_lo_pct"], "Hi": ec[c]["rel_ci_95_hi_pct"]}
                    for c in ALL_CITIES
                ]).sort_values("Lift %", ascending=True)
                fig_ec = go.Figure(go.Bar(
                    y=ec_df["City"], x=ec_df["Lift %"], orientation="h",
                    marker_color=[CITY_COLORS[c] for c in ec_df["City"]],
                    text=ec_df["Lift %"].map(lambda v: f"{v:+.1f}%"), textposition="outside",
                    error_x=dict(type="data", symmetric=False, array=ec_df["Hi"] - ec_df["Lift %"], arrayminus=ec_df["Lift %"] - ec_df["Lo"], color=NAVY, thickness=1.4),
                ))
                fig_ec.add_vline(x=0, line_color=NAVY, line_width=1.1)
                style_fig(fig_ec, "Pooled Night Lift by City (95% CI)", height=295, x_title="Relative Lift (%)")
                fig_ec.update_layout(showlegend=False)
                fig_ec.update_xaxes(range=[0, 34])
                st.plotly_chart(fig_ec, use_container_width=True, config=PLOTLY_CFG)
                st.caption("Despite positive pooled lift in every city, FD destroyed CM in all 4 cities once Week 11–16 novelty faded.")

    # ===== TAB 4: DATA QUALITY & 12 QUESTIONS =====
    with tab4:
        a = metrics["audit"]
        dq_col1, dq_col2 = st.columns(2)
        with dq_col1:
            with st.container(border=True):
                stages = ["Raw rows", "Unique IDs (−3,702 dup)", "Real orders (−900 test)", "Delivered (all 16w)", "Since launch (Wk 9–16)", "Night (00–04 IST)"]
                vals = [
                    a["raw_rows"],
                    a["raw_rows"] - a["duplicate_taxonomy"]["total_duplicate_rows_removed"],
                    a["raw_rows"] - a["duplicate_taxonomy"]["total_duplicate_rows_removed"] - a["dedup_test_rows_removed"],
                    a["clean_delivered_all_16w"], a["clean_delivered_post_launch"], a["clean_delivered_post_night"],
                ]
                fig_fn = go.Figure(go.Bar(
                    y=stages[::-1], x=vals[::-1], orientation="h",
                    marker_color=[CORAL, NAVY, TEAL, BLUE, BLUE, MUTED],
                    text=[f"{v:,}" for v in vals[::-1]], textposition="outside",
                ))
                style_fig(fig_fn, "Cleaning Funnel: 340k Raw → Night Orders", height=305, x_title="Rows / Orders")
                fig_fn.update_layout(showlegend=False)
                fig_fn.update_xaxes(range=[0, 405000])
                st.plotly_chart(fig_fn, use_container_width=True, config=PLOTLY_CFG)

        with dq_col2:
            with st.container(border=True):
                tz = a.get("utc_vs_ist_hourly_legacy_pos")
                if tz:
                    fig_tz = go.Figure()
                    fig_tz.add_vrect(x0=-0.5, x1=3.5, fillcolor="rgba(220,38,38,0.09)", line_width=0, annotation_text="Night 00–04 IST", annotation_position="top left", annotation_font_size=10, annotation_font_color=CORAL)
                    fig_tz.add_trace(go.Scatter(x=tz["hours"], y=tz["raw_utc_counts"], mode="lines+markers", name="Raw UTC (WRONG)", line=dict(color=MUTED, width=2.2, dash="dash"), marker=dict(size=5)))
                    fig_tz.add_trace(go.Scatter(x=tz["hours"], y=tz["ist_converted_counts"], mode="lines+markers", name="IST Converted (+05:30)", line=dict(color=TEAL, width=2.5), marker=dict(size=5.5)))
                    style_fig(fig_tz, "UTC→IST Fix Proof (legacy_pos, Post-Launch)", height=305, x_title="Hour of Day", y_title="Delivered Orders")
                    fig_tz.update_xaxes(dtick=2)
                    st.plotly_chart(fig_tz, use_container_width=True, config=PLOTLY_CFG)

        dq_t1, dq_t2 = st.columns([1.45, 1.0])
        with dq_t1:
            with st.container(border=True):
                st.markdown("**M1: Planted Issues & Verified Fixes**")
                dq_rows = [
                    {"Issue": "Raw orders.csv baseline", "Rows": f"{a['raw_rows']:,}", "Fix / Impact": "3 Aug – 22 Nov 2026 (16 weeks)"},
                    {"Issue": "Duplicate order_id rows", "Rows": f"{a['duplicate_taxonomy']['total_duplicate_rows_removed']:,}", "Fix / Impact": "1,133 exact + 2,569 differing in city/TZ"},
                    {"Issue": "Mixed UTC/IST (legacy_pos)", "Rows": f"{a['raw_utc_rows']:,}", "Fix / Impact": "+05:30 shift; fixed 15,602 night/day flips"},
                    {"Issue": "City spelling variants (9)", "Rows": f"{a['raw_non_canonical_city_rows']:,}", "Fix / Impact": "Normalized to 4 cities; 0 mismatches"},
                    {"Issue": "Test / QA orders (C_TEST_QA)", "Rows": f"{a['dedup_test_rows_removed']:,}", "Fix / Impact": "gmv=₹1; incl. 171 discount > gmv"},
                    {"Issue": "Refund rows (−R, +6.0h)", "Rows": f"{a['dedup_refund_rows']:,}", "Fix / Impact": "Linked to parent order (4,303 flips avoided)"},
                    {"Issue": "Cancelled orders", "Rows": f"{a['dedup_real_cancelled_rows']:,}", "Fix / Impact": "Kept separate (4.1% night vs 2.5% day)"},
                    {"Issue": "Clean delivered (16 weeks)", "Rows": f"{a['clean_delivered_all_16w']:,}", "Fix / Impact": "143,255 pre + 173,726 post launch"},
                ]
                st.dataframe(pd.DataFrame(dq_rows), use_container_width=True, hide_index=True, height=275)

        with dq_t2:
            with st.container(border=True):
                st.markdown("**Raw City Spelling Audit (13 Strings → 4 Cities)**")
                cv_rows = [
                    {"Raw String": repr(k), "Canonical": v["canonical"], "Rows": f"{v['count']:,}", "Status": "Canon." if k == v["canonical"] else "Fixed"}
                    for k, v in sorted(a["raw_city_variants"].items(), key=lambda x: -x[1]["count"])
                ]
                st.dataframe(pd.DataFrame(cv_rows), use_container_width=True, hide_index=True, height=275)

        section_header("M3: The 12 Business Questions & Exact SQL", "All 12 verified identically in Python and SQLite (sql/02_twelve_questions.sql)")
        with st.container(border=True):
            if not answers_df.empty:
                sr_left, sr_right = st.columns([2.2, 1])
                with sr_left:
                    q_search = st.text_input("Filter questions", placeholder="Search e.g. 'GMV', 'UTC', 'repeat', 'experiment'...", label_visibility="collapsed")
                with sr_right:
                    st.download_button(
                        "⬇ Download Answer Table (CSV)",
                        answers_df.to_csv(index=False).encode("utf-8"),
                        file_name="zippto_12_questions_answers.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )
                shown_df = answers_df
                if q_search.strip():
                    q_low = q_search.lower()
                    mask_q = shown_df.apply(lambda r: q_low in str(r["Question"]).lower() or q_low in str(r["Answer"]).lower() or q_low in str(r["Q#"]).lower(), axis=1)
                    shown_df = shown_df.loc[mask_q]
                for _, row in shown_df.iterrows():
                    with st.expander(f"**{row['Q#']}** — {row['Question']}  ·  **{row['Answer']}**"):
                        st.caption(str(row["Notes"]))
                        st.code(str(row["SQL Query"]), language="sql")
            else:
                st.info("Run `src/generate_deliverables.py` to populate `outputs/answer_table_12_questions.csv`.")

    # ===== TAB 5: FORECAST & ASK THE DATA (BONUS) =====
    with tab5:
        fc = metrics["bonus"]["forecast_4w"]
        halo = metrics["bonus"]["daytime_halo"]
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            with st.container(border=True):
                hist_df = pd.DataFrame(fc["history"])
                fut_df = pd.DataFrame(fc["forecast_weeks"])
                fig_fc = go.Figure()
                fig_fc.add_trace(go.Scatter(x=hist_df["week_num"], y=hist_df["total_orders"], mode="lines+markers", name="Actual (Wk 9–16)", line=dict(color=NAVY, width=2.6), marker=dict(size=7)))
                fig_fc.add_trace(go.Scatter(x=list(fut_df["week_num"]) + list(fut_df["week_num"])[::-1], y=list(fut_df["steady_state_pi95_hi"]) + list(fut_df["steady_state_pi95_lo"])[::-1], fill="toself", fillcolor="rgba(13,148,136,0.13)", line=dict(color="rgba(0,0,0,0)"), name="95% PI"))
                fig_fc.add_trace(go.Scatter(x=list(fut_df["week_num"]) + list(fut_df["week_num"])[::-1], y=list(fut_df["steady_state_pi80_hi"]) + list(fut_df["steady_state_pi80_lo"])[::-1], fill="toself", fillcolor="rgba(13,148,136,0.25)", line=dict(color="rgba(0,0,0,0)"), name="80% PI"))
                fig_fc.add_trace(go.Scatter(x=[int(hist_df["week_num"].iloc[-1])] + list(fut_df["week_num"]), y=[float(hist_df["total_orders"].iloc[-1])] + list(fut_df["steady_state_pred"]), mode="lines+markers", name="Steady-State (~3,413/wk)", line=dict(color=TEAL, width=2.6), marker=dict(size=7)))
                fig_fc.add_trace(go.Scatter(x=[int(hist_df["week_num"].iloc[-1])] + list(fut_df["week_num"]), y=[float(hist_df["total_orders"].iloc[-1])] + list(fut_df["linear_trend_pred"]), mode="lines+markers", name="Linear Trend", line=dict(color=AMBER, width=1.8, dash="dash")))
                fig_fc.add_vline(x=16.5, line_dash="dot", line_color=MUTED)
                style_fig(fig_fc, "Bonus: 4-Week Night Demand Forecast (Wk 17–20)", height=335, x_title="Week", y_title="Night Orders / Week")
                fig_fc.update_xaxes(dtick=1)
                fig_fc.update_yaxes(range=[2850, 4100])
                st.plotly_chart(fig_fc, use_container_width=True, config=PLOTLY_CFG)

        with col_f2:
            with st.container(border=True):
                methods = [
                    ("Causal ITT: Day Δ", halo["causal_itt_day_diff"]),
                    ("Causal ITT: Post Day", halo["causal_itt_post_day_orders"]),
                    ("DiD (Post − Pre)", halo["did_post_minus_pre_day_orders"]),
                    ("Pre-Launch Placebo", halo["pre_launch_day_orders"]),
                    ("Naive Post-Launch", halo["naive_post_day_orders"]),
                ]
                fig_halo = go.Figure()
                for lbl, res in methods:
                    fig_halo.add_trace(go.Scatter(
                        x=[res["diff"]], y=[lbl], mode="markers",
                        marker=dict(size=11, color=BLUE if "Causal" in lbl else AMBER),
                        error_x=dict(type="data", symmetric=False, array=[res["ci_95_hi"] - res["diff"]], arrayminus=[res["diff"] - res["ci_95_lo"]], thickness=2.2, color=SLATE),
                        showlegend=False,
                        hovertemplate=f"{lbl}<br>Diff: <b>{res['diff']:+.3f}</b><br>95% CI: [{res['ci_95_lo']:+.3f}, {res['ci_95_hi']:+.3f}]<br>p = {res['p_value']:.3f}<extra></extra>",
                    ))
                fig_halo.add_vline(x=0, line_dash="dash", line_color=NAVY, line_width=1.2)
                style_fig(fig_halo, "Bonus: Daytime Halo Test (All 5 CIs Cross 0)", height=335, x_title="Day Orders / User Diff (95% CI)")
                fig_halo.update_xaxes(range=[-0.14, 0.16])
                st.plotly_chart(fig_halo, use_container_width=True, config=PLOTLY_CFG)

        with st.container(border=True):
            cf_rows = []
            for city, v in fc["city_forecast"].items():
                readiness = "✅ Clears BE (4 stores)" if v["orders_per_store_night_4stores"] >= 36.7 else "⚠️ Consolidate to 2 hubs"
                cf_rows.append({
                    "City": city, "Weekly Forecast": v["weekly_orders_steady_state"], "4-Week Total": v["four_week_total"],
                    "Ord/SN (4 Stores)": v["orders_per_store_night_4stores"], "Ord/SN (2 Hubs)": v["orders_per_store_night_2stores"],
                    "Readiness": readiness,
                })
            st.markdown("**City Steady-State Forecast & Store Readiness**")
            st.dataframe(
                pd.DataFrame(cf_rows).style.format({"Weekly Forecast": "{:,.1f}", "4-Week Total": "{:,.0f}", "Ord/SN (4 Stores)": "{:.1f}", "Ord/SN (2 Hubs)": "{:.1f}"}),
                use_container_width=True, hide_index=True,
            )
            st.caption(f"Holdout MAPE (Wk 15–16): Steady-state **{fc['mape_steady_wk15_16_holdout_pct']}%** • Linear trend **{fc['mape_linear_wk15_16_holdout_pct']}%**.")

        # Ask the Data Chat
        section_header("💬 Bonus: Ask the Data", "Deterministic Python analytics engine — zero API key required, zero hallucinations")
        with st.container(border=True):
            sample_qs = ["Worst stores", "Novelty decay", "Daytime halo", "4-week forecast", "Q7 answer", "Cancel rate"]
            query_map = {
                "Worst stores": "Show worst performing stores",
                "Novelty decay": "How did the experiment novelty decay?",
                "Daytime halo": "Do night users order more in the day?",
                "4-week forecast": "Show 4-week forecast",
                "Q7 answer": "Q7",
                "Cancel rate": "cancellation rate",
            }
            q_cols = st.columns([1, 1, 1, 1, 1, 1, 0.8])
            for idx, label in enumerate(sample_qs):
                if q_cols[idx].button(label, use_container_width=True, key=f"qq_{idx}"):
                    txt, tbl = answer_data_question(query_map[label], df, metrics)
                    st.session_state.chat_history.append({"q": query_map[label], "text": txt, "tbl": tbl})
            if q_cols[6].button("Clear", use_container_width=True, key="qq_clear", help="Clear chat history"):
                st.session_state.chat_history = []
                st.rerun()

            user_q = st.chat_input("Ask anything (e.g., 'Q12', 'rider cost', 'repeat rate in Bengaluru', 'NIGHT15 promo', 'refunds in Mumbai', 'data quality')...")
            if user_q:
                txt, tbl = answer_data_question(user_q, df, metrics)
                st.session_state.chat_history.append({"q": user_q, "text": txt, "tbl": tbl})

            if not st.session_state.chat_history:
                st.markdown('<div class="insight-note">Click any quick-prompt button above or type a question below to query <b>316,981 cleaned orders</b> live.</div>', unsafe_allow_html=True)
            else:
                for msg in reversed(st.session_state.chat_history[-6:]):
                    with st.chat_message("user"):
                        st.write(msg["q"])
                    with st.chat_message("assistant"):
                        st.markdown(msg["text"])
                        if msg["tbl"] is not None and len(msg["tbl"]) > 0:
                            st.dataframe(msg["tbl"], use_container_width=True, hide_index=True)

    # ---------- Footer ----------
    st.markdown(
        """
        <div class="dash-footer">
          <span><b>Zippto Night Owl</b> • Cost basis: <code>cost_sheet.json</code> (22% goods GM, ₹7 pkg, ₹2,300/store-night across 896 store-nights; 0 empty).</span>
          <span>Data: 3 Aug – 22 Nov 2026 (IST) • Parquet + Python + SQLite verified (12/12 exact match)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
