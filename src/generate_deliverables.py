"""Build answer table CSV/MD, Jupyter notebook, 1-page CFO memo PDF, and full report PDF."""

from __future__ import annotations

import base64
import csv
import html
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "outputs"
CHARTS = OUTPUTS / "charts"
REPORTS = ROOT / "reports"
NOTEBOOKS = ROOT / "notebooks"
REPORTS.mkdir(parents=True, exist_ok=True)
NOTEBOOKS.mkdir(parents=True, exist_ok=True)

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


def load_metrics() -> dict:
    with open(OUTPUTS / "metrics_summary.json", encoding="utf-8") as f:
        return json.load(f)


def parse_sql_blocks() -> dict[str, str]:
    sql_text = (ROOT / "sql" / "02_twelve_questions.sql").read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for blk in sql_text.split("-- @Q"):
        blk = blk.strip()
        if not blk or not blk[0].isdigit():
            continue
        lines = blk.splitlines()
        q_num = lines[0].split(":")[0].strip()
        q_sql = "\n".join(l for l in lines[1:] if not l.strip().startswith("--")).strip()
        out[f"Q{q_num}"] = q_sql
    return out


def build_answer_table(m: dict) -> list[dict[str, str]]:
    sqls = parse_sql_blocks()
    q_meta = [
        ("Q1", "How many delivered orders are there after cleaning (all 16 weeks)?", m["q12"]["Q1"]["display"], "Excludes 3,702 dup rows, 900 unique test orders, 8,661 cancelled; links 10,005 refunds."),
        ("Q2", "Net GMV (GMV minus refunds) by city since launch, ranked.", m["q12"]["Q2"]["display"], "Refunds linked to parent order_id via '-R' suffix; IST launch >= 2026-09-28 00:00."),
        ("Q3", "Share of orders since launch that are night orders (%).", m["q12"]["Q3"]["display"], "Night = 00:00–03:59:59 IST after shifting 102,224 UTC rows (+05:30)."),
        ("Q4", "Average order value (GMV) of night and day orders since launch.", m["q12"]["Q4"]["display"], "Night baskets are ₹100.22 (-17.4%) smaller than day baskets."),
        ("Q5", "On-time % (delivered <= promised minutes) for night and day orders since launch.", m["q12"]["Q5"]["display"], "Night has a 15-min SLA (avg 12.5m) vs Day's 10-min SLA (avg 9.1m)."),
        ("Q6", "Contribution margin per order for night and day orders since launch.", m["q12"]["Q6"]["display"], "cost_sheet.json formula; 896/896 store-nights active (0 empty), ₹20.61L total fixed store cost. Adj. for 22% refund GM: Night −₹24.36 | Day ₹94.88."),
        ("Q7", "Which city has the most negative contribution margin per night order?", m["q12"]["Q7"]["display"], "Low store-night density: Hyderabad 22.6/sn (−₹101.80 store cost/ord), Gurugram 23.4/sn (−₹98.34/ord)."),
        ("Q8", "Night repeat rate: % of night customers with 2+ night orders since launch.", m["q12"]["Q8"]["display"], "High repeat among the 21.4% of customers who adopt night (avg 3.27 orders/buyer)."),
        ("Q9", "Refund rate (refunded GMV as % of GMV) for night and day orders since launch.", m["q12"]["Q9"]["display"], "Order incidence: Night 4.62% vs Day 2.99%. Flat across on-time vs late orders."),
        ("Q10", "How many duplicate order rows did you remove?", m["q12"]["Q10"]["display"], "3,461 real delivered + 16 test delivered + 123 refunded + 101 real cancelled + 1 test cancelled. Naive drop_duplicates() catches only 1,133!"),
        ("Q11", "How many raw rows have timestamps in UTC?", m["q12"]["Q11"]["display"], "100% 1-to-1 with source_system='legacy_pos' and trailing 'Z'."),
        ("Q12", "Experiment: night orders per assigned user (free delivery vs control) & % lift.", m["q12"]["Q12"]["display"], "Pooled 8w lift (p=1.6e-10), but decayed +36.6% (Wk 9) → −0.03% (Wk 16)!"),
    ]
    rows = []
    for qid, question, answer, notes in q_meta:
        rows.append({"Q#": qid, "Question": question, "Answer": answer, "Notes": notes, "SQL Query": sqls.get(qid, "")})

    # Write CSV
    with open(OUTPUTS / "answer_table_12_questions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Q#", "Question", "Answer", "Notes", "SQL Query"])
        w.writeheader()
        w.writerows(rows)

    # Write Markdown
    md_lines = [
        "# Zippto Night Owl — M3: The 12 Business Questions (Answer Table & SQL)",
        "",
        "All answers computed on cleaned, delivered orders (IST timestamps, duplicates & test orders removed, refunds linked via `-R` suffix). Every query verified 1-to-1 in SQLite (`outputs/zippto_night_owl.db`) via `sql/02_twelve_questions.sql`.",
        "",
        "| Q# | Business Question | Verified Answer | Key Context / Trap Avoided |",
        "|---|---|---|---|",
    ]
    for r in rows:
        md_lines.append(f"| **{r['Q#']}** | {r['Question']} | **{r['Answer']}** | {r['Notes']} |")
    md_lines += ["", "## Exact SQL Queries (`sql/02_twelve_questions.sql`)", ""]
    for r in rows:
        md_lines += [f"### {r['Q#']}: {r['Question']}", "```sql", r["SQL Query"], "```", ""]
    (OUTPUTS / "answer_table_12_questions.md").write_text("\n".join(md_lines), encoding="utf-8")
    return rows


def build_notebook(m: dict) -> None:
    """Create a clean, reproducible Jupyter notebook covering M1–M7 + Bonus."""
    cells = [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "# Zippto Night Owl — Midnight Delivery Business Case Analysis\n",
                "\n",
                "**Decision:** Do *not* shut down midnight-to-4 AM delivery — **fix its pricing, promos, and low-density store footprint.**\n",
                "\n",
                "This notebook executes the end-to-end pipeline from raw CSVs through:\n",
                "- **M1** Data quality audit & cleaning (duplicates, UTC/IST, city spellings, test orders, `-R` refunds)\n",
                "- **M2** Unit economics waterfall, hour bands, city break-even, and policy scenarios\n",
                "- **M3** All 12 mandatory business questions (cross-verified in SQLite)\n",
                "- **M4** Free-delivery A/B experiment readout (SRM, balance, ITT, CIs, novelty decay, cohort retention)\n",
                "- **M6** Executive CFO memo summary\n",
                "- **M7** AI judgment log (where AI helped, how we verified it, one place it was wrong)\n",
                "- **Bonus** Daytime halo test (naive vs DiD vs causal ITT) & 4-week night demand forecast\n",
            ],
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "import sys, json, sqlite3\n",
                "from pathlib import Path\n",
                "import pandas as pd\n",
                "import numpy as np\n",
                "import matplotlib.pyplot as plt\n",
                "\n",
                "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n",
                "sys.path.insert(0, str(ROOT / 'src'))\n",
                "from pipeline import clean_and_enrich, export_sqlite_and_dashboard_data\n",
                "from analytics import compute_all_metrics\n",
                "\n",
                "data = clean_and_enrich()\n",
                "db_path = export_sqlite_and_dashboard_data(data)\n",
                "metrics = compute_all_metrics(data)\n",
                "print('Clean delivered orders (16w):', f\"{len(data['delivered']):,}\")\n",
                "print('SQLite DB built at:', db_path)\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## M1: Data Quality Audit & Cleaning Summary\n", "Checks raw counts before and after every fix, including the hidden duplicate trap (only 1,133 exact raw duplicates vs 3,702 true `order_id` duplicates) and the +5:30 UTC→IST shift impacting 15,602 orders across the night/day boundary.\n"],
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "a = metrics['audit']\n",
                "dq_df = pd.DataFrame([\n",
                "    ('Raw orders.csv rows', a['raw_rows'], 'Baseline (3 Aug – 22 Nov 2026)'),\n",
                "    ('Duplicate order_id rows removed', -a['duplicate_taxonomy']['total_duplicate_rows_removed'], '1,133 exact + 1,022 city-diff + 775 TZ-diff + 772 both'),\n",
                "    ('Test/QA orders removed (post-dedup)', -a['dedup_test_rows_removed'], 'C_TEST_QA, gmv=1, incl. 171 discount > gmv'),\n",
                "    ('Refund rows linked (-R suffix)', a['dedup_refund_rows'], 'Shifted +6.0h; joined to parent order_id'),\n",
                "    ('Cancelled orders excluded from KPIs', -a['dedup_real_cancelled_rows'], 'Retained in clean_cancelled_orders (4.1% night vs 2.5% day)'),\n",
                "    ('Clean delivered orders (16 weeks)', a['clean_delivered_all_16w'], '143,255 pre-launch + 173,726 post-launch'),\n",
                "    ('UTC raw rows converted (+05:30)', a['raw_utc_rows'], f\"{a['utc_impact_total_night_day_flips']:,} night/day flips avoided\"),\n",
                "    ('Non-canonical city spellings fixed', a['raw_non_canonical_city_rows'], '9 variants -> 4 canonical cities (0 mismatches)'),\n",
                "], columns=['Check / Step', 'Rows', 'Detail'])\n",
                "display(dq_df)\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## M2: Unit Economics — Waterfall, Hour Bands & City Break-Even\n"],
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "hb_df = pd.DataFrame([{'Hour Band': k, **v} for k, v in metrics['unit_economics']['by_hour_band'].items()])\n",
                "display(hb_df[['Hour Band', 'orders', 'aov_gmv', 'discount_per_order', 'delivery_fee_per_order', 'net_rev_per_order', 'rider_cost_per_order', 'packaging_cost_per_order', 'night_store_cost_per_order', 'cm_per_order', 'on_time_pct', 'refund_rate_gmv_pct']].round(2))\n",
                "\n",
                "city_df = pd.DataFrame([{'City': k, **v} for k, v in metrics['unit_economics']['by_city_night'].items()])\n",
                "display(city_df[['City', 'orders', 'orders_per_store_night', 'cm_ex_store_per_order', 'night_store_cost_per_order', 'cm_per_order', 'cm_total', 'breakeven_orders_per_sn_current_fee', 'breakeven_orders_per_sn_fee25', 'projected_cm_per_order_fee25', 'hub2_fee25_cm_per_order']].round(2))\n",
                "\n",
                "display(pd.DataFrame([{'Scenario': k, **v} for k, v in metrics['unit_economics']['scenarios_8w'].items()]))\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## M3: The 12 Business Questions (Verified via SQLite)\n"],
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "ans_df = pd.read_csv(ROOT / 'outputs' / 'answer_table_12_questions.csv')\n",
                "display(ans_df[['Q#', 'Question', 'Answer', 'Notes']])\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## M4: Free-Delivery Experiment Readout & Novelty Effect\n"],
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "print('SRM:', metrics['experiment']['balance']['srm'])\n",
                "print('City balance p-value:', metrics['experiment']['balance']['city_balance']['p_value'])\n",
                "print('Novelty trend:', metrics['experiment']['novelty_trend'])\n",
                "display(pd.DataFrame(metrics['experiment']['weekly_novelty'])[['week_num', 'week_start', 'fd_orders', 'ct_orders', 'mean_fd', 'mean_ctrl', 'rel_lift_pct', 'rel_ci_95_lo_pct', 'rel_ci_95_hi_pct', 'p_value']].round(4))\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## Bonus: Daytime Halo Test & 4-Week Night Demand Forecast\n"],
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "halo = metrics['bonus']['daytime_halo']\n",
                "display(pd.DataFrame({\n",
                "    'Method': ['Naive post-launch', 'Pre-launch placebo', 'DiD (post - pre)', 'Causal ITT post day', 'Causal ITT day diff'],\n",
                "    'Diff (orders/user)': [halo[k]['diff'] for k in ['naive_post_day_orders', 'pre_launch_day_orders', 'did_post_minus_pre_day_orders', 'causal_itt_post_day_orders', 'causal_itt_day_diff']],\n",
                "    'p_value': [halo[k]['p_value'] for k in ['naive_post_day_orders', 'pre_launch_day_orders', 'did_post_minus_pre_day_orders', 'causal_itt_post_day_orders', 'causal_itt_day_diff']],\n",
                "}).round(4))\n",
                "display(pd.DataFrame(metrics['bonus']['forecast_4w']['forecast_weeks']))\n",
                "display(pd.DataFrame([{'City': k, **v} for k, v in metrics['bonus']['forecast_4w']['city_forecast'].items()]))\n",
            ],
        },
    ]
    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.13"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    with open(NOTEBOOKS / "zippto_night_owl_analysis.ipynb", "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=2)


def img_data_uri(filename: str) -> str:
    p = CHARTS / filename
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    import tempfile
    browser = next((p for p in EDGE_CANDIDATES if Path(p).exists()), None)
    if not browser:
        raise RuntimeError("Neither Edge nor Chrome found for HTML->PDF rendering.")
    with tempfile.TemporaryDirectory() as tmp_profile:
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--disable-background-networking",
            f"--user-data-dir={tmp_profile}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
    print(f"Rendered PDF: {pdf_path} ({pdf_path.stat().st_size / 1024:.1f} KB)")


def build_cfo_memo(m: dict, skip_pdf: bool = False) -> None:
    md = f"""# CFO Decision Memo — Zippto Night Owl (00:00–04:00 IST)

**To:** CFO & Leadership Team | **From:** Data Analytics | **Date:** 23 November 2026 | **Subject:** Fix Midnight Delivery, Don't Kill It

## Decision
**Keep Night Owl running in Bengaluru and Mumbai, immediately end free night delivery across all cities, sunset/cap `NIGHT15`, and pilot 4→2 hub-store consolidation in Gurugram and Hyderabad.**

On the surface, the CFO is right: midnight-to-4 AM orders lost **−₹21.52/order (−₹6.32 Lakh over 8 weeks)**. But shutting down nights everywhere would destroy a **margin-positive variable business (+₹48.71/order ex-store; +₹61.99 at the ₹25 delivery fee)**. **84% of losses (−₹5.29L)** come from under-utilized stores in Gurugram and Hyderabad, and **82% of losses (−₹5.19L)** sit inside the free-delivery cohort—whose lift completely vanished by Week 16.

## Three Pieces of Evidence

1. **Unit economics fail on *store density & subsidies*, not core demand.**
   Every night order earns **+₹48.71** before the ₹2,300/store-night fixed cost (**+₹61.99** with Control's ₹25 delivery fee). Break-even density at ₹25 fee is **37.1 orders/store-night**. Bengaluru (**45.0/sn**) and Mumbai (**40.1/sn**) clear break-even comfortably once free delivery ends (projected **+₹11.49/order** and **+₹4.26/order**), whereas Hyderabad (**22.6/sn**, **−₹52.14/ord**) and Gurugram (**23.4/sn**, **−₹50.65/ord**) carry ~₹100/order of fixed store overhead. Meanwhile `NIGHT15` adds **₹59.82** average discount (**−₹13.91** worse CM/order).

2. **Free delivery's +14.85% lift is a dead novelty effect — and it destroyed ₹4.05L of incremental margin.**
   Randomization passed SRM (50.23% FD, p = 0.34), city (p = 0.49), and pre-launch order balance (p = 0.83). Pooled lift was +14.85% (0.7467 vs 0.6501 orders/user, p = 1.6e-10), driven purely by higher order frequency among existing adopters—not new buyer conversion (+0.35 pp, p = 0.38). Worse, **weekly lift decayed linearly at −4.26 pp/week (R² = 0.81, p = 0.0022)**: from **+36.6% in Week 9** down to **−0.03% in Week 16**. Free delivery cut net company CM by **−₹14.16 per assigned user** (p = 8.4e-6).

3. **Night creates real repeat habits *within* night—but zero proven daytime halo.**
   **85.7%** of night buyers (7,687 / 8,968) placed 2+ night orders in 8 weeks (steady-state demand ~**3,413 orders/wk**, 95% PI 3,154–3,672). However, Growth's daytime-habit thesis fails causal testing: post-launch daytime order change is statistically flat for both DiD (**−0.053**, p = 0.089) and randomized ITT (**+0.033**, p = 0.275). Night must stand on its own P&L.

## 8-Week Action Plan & Impact (Illustrative, Post-Novelty)

| Option | Stores | Fee / Promo | Projected 8-Wk CM | CM / Order |
|---|---:|---|---:|---:|
| Status Quo | 16 | 0/25 split + NIGHT15 | **−₹6.32L** | −₹21.52 |
| End free delivery only | 16 | ₹25 flat + NIGHT15 | −₹2.38L | −₹8.10 |
| End FD + drop NIGHT15 | 16 | ₹25 flat, no promo | +₹0.10L | +₹0.36 |
| Exit Gur/Hyd + end FD (fallback) | 8 | ₹25 flat + NIGHT15 | +₹1.54L | +₹8.08 |
| **Recommended: 12 hubs + end FD** | **12** | **₹25 flat + NIGHT15** | **+₹2.78L** | **+₹9.46** |
| Recommended + sunset NIGHT15* | 12 | ₹25 flat, no promo | **+₹5.26L** | **+₹17.91** |

*Immediate Day-1 move: remove free delivery (saves ~₹3.9L/8w with zero observed Week-16 volume loss) and audit midnight refunds (**2.72% vs 1.81% day**, flat across on-time vs late—indicating picking/stockout/unattended-drop issues, not rider speed).*

## Key Risks & Mitigations
- **Hub-consolidation SLA risk:** Halving Gurugram/Hyderabad stores (4→2) lifts projected density to ~42–43/store-night at steady state but widens delivery radius; **pilot 1 city for 4 weeks** and revert/exit if on-time % drops below 70% (currently 80.3% on 15-min SLA).
- **Demand elasticity to ending FD / NIGHT15:** Re-imposing ₹25 on FD users may trim ~0–5% volume given Week-16 convergence; monitor Week 17–20 retention. Sunset `NIGHT15` via A/B holdout before full removal.
- **Hidden refund & cancellation drag:** Deducting 22% gross margin on refunded GMV lowers Night CM by another **₹2.84/order** (to −₹24.36); cancellations are **4.1% night vs 2.5% day**. Add photo-verified doorstep delivery + tighter midnight SKU picking.
"""
    (REPORTS / "CFO_Memo_1Page.md").write_text(md, encoding="utf-8")

    c04_uri = img_data_uri("04_city_night_breakeven.png")
    c05_uri = img_data_uri("05_experiment_novelty_decay.png")
    memo_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zippto Night Owl — CFO Memo</title>
<style>
  @page {{ size: A4; margin: 11mm 12mm 10mm 12mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1E293B; margin: 0; font-size: 8.1pt; line-height: 1.32; }}
  .header {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2.5px solid #0F172A; padding-bottom: 5px; margin-bottom: 7px; }}
  .header h1 {{ margin: 0; font-size: 14.5pt; color: #0F172A; letter-spacing: -0.2px; }}
  .header .sub {{ font-size: 7.4pt; color: #475569; text-transform: uppercase; letter-spacing: 0.6px; font-weight: 700; }}
  .meta {{ font-size: 7.5pt; color: #475569; text-align: right; line-height: 1.35; }}
  .decision {{ background: #0F172A; color: #FFFFFF; padding: 8px 11px; border-radius: 5px; margin-bottom: 7px; }}
  .decision .tag {{ color: #5EEAD4; font-size: 7.2pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.7px; }}
  .decision p {{ margin: 2px 0 0 0; font-size: 8.6pt; line-height: 1.34; }}
  .kpis {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin-bottom: 7px; }}
  .kpi {{ background: #F8FAFC; border: 1px solid #CBD5E1; border-top: 3px solid #0D9488; border-radius: 4px; padding: 5px 6px; text-align: center; }}
  .kpi.red {{ border-top-color: #DC2626; }}
  .kpi .v {{ font-size: 11.2pt; font-weight: 800; color: #0F172A; }}
  .kpi .l {{ font-size: 6.5pt; color: #475569; text-transform: uppercase; letter-spacing: 0.3px; margin-top: 1px; }}
  h2 {{ font-size: 9.2pt; color: #0F172A; border-bottom: 1px solid #E2E8F0; padding-bottom: 2px; margin: 7px 0 4px 0; text-transform: uppercase; letter-spacing: 0.4px; }}
  .evidence {{ margin: 0 0 6px 0; padding-left: 14px; }}
  .evidence li {{ margin-bottom: 3.5px; }}
  .charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin: 5px 0 6px 0; }}
  .chart-card {{ border: 1px solid #E2E8F0; border-radius: 4px; padding: 3px; background: #FFF; }}
  .chart-card img {{ width: 100%; height: auto; display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 7.4pt; margin: 3px 0 5px 0; }}
  th {{ background: #1E293B; color: #FFF; padding: 3.5px 5px; text-align: left; font-weight: 600; }}
  td {{ padding: 3px 5px; border-bottom: 1px solid #E2E8F0; }}
  tr.hl {{ background: #F0FDFA; font-weight: 700; }}
  .num {{ text-align: right; }}
  .neg {{ color: #B91C1C; font-weight: 700; }}
  .pos {{ color: #0F766E; font-weight: 700; }}
  .risks {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 6px; margin-top: 3px; }}
  .risk {{ background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3px solid #D97706; border-radius: 3px; padding: 4.5px 6px; font-size: 7.2pt; line-height: 1.28; }}
  .risk b {{ color: #92400E; }}
  .foot {{ margin-top: 6px; padding-top: 4px; border-top: 1px solid #CBD5E1; font-size: 6.6pt; color: #64748B; display: flex; justify-content: space-between; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="sub">Executive Decision Memorandum • M6</div>
      <h1>Zippto Night Owl (00:00–04:00 IST)</h1>
    </div>
    <div class="meta"><b>To:</b> CFO &amp; Growth Lead<br><b>From:</b> Data Analytics | <b>Date:</b> 23 Nov 2026<br><b>Scope:</b> 316,981 clean orders (Wk 1–16)</div>
  </div>

  <div class="decision">
    <div class="tag">Recommended Decision</div>
    <p><b>Do NOT shut down midnight delivery — fix it.</b> Immediately <b>end free night delivery</b> (revert all users to ₹25), <b>protect Bengaluru &amp; Mumbai</b> (4 stores each), <b>pilot 4→2 hub consolidation in Gurugram &amp; Hyderabad</b>, and <b>A/B-test retiring <code>NIGHT15</code></b>. Projected swing: <b>−₹6.32L → +₹2.78L to +₹5.26L per 8 weeks</b>.</p>
  </div>

  <div class="kpis">
    <div class="kpi red"><div class="v">−₹21.52</div><div class="l">Night CM / Order (8w)</div></div>
    <div class="kpi"><div class="v">+₹48.71</div><div class="l">Variable CM ex-Store</div></div>
    <div class="kpi red"><div class="v">−0.03%</div><div class="l">FD Lift by Week 16</div></div>
    <div class="kpi"><div class="v">85.7%</div><div class="l">Night Repeat Rate (2+)</div></div>
    <div class="kpi red"><div class="v">84%</div><div class="l">Loss in Gur + Hyd</div></div>
  </div>

  <h2>Three Pieces of Evidence</h2>
  <ol class="evidence">
    <li><b>Night is variable-margin positive; fixed store density + subsidies drive the red ink.</b> Night earns <b>+₹48.71/order</b> before ₹2,300/store-night fixed cost (<b>+₹61.99</b> at Control's ₹25 fee). Break-even density at ₹25 fee is <b>37.1 orders/store-night</b>: Bengaluru (<b>45.0/sn</b>) and Mumbai (<b>40.1/sn</b>) turn profitable (+₹11.49 and +₹4.26/order) once FD ends. Hyderabad (22.6/sn, <b>−₹52.14/ord</b>) and Gurugram (23.4/sn, <b>−₹50.65/ord</b>) drive <b>₹5.29L of ₹6.32L</b> total losses. <code>NIGHT15</code> cuts CM by a further ₹13.91/order.</li>
    <li><b>Free delivery's +14.85% lift is a vanished novelty effect (−₹4.05L incremental cost).</b> Randomization passed SRM (p=0.34), city (p=0.49), and pre-launch order balance (p=0.83). Pooled lift (0.7467 vs 0.6501 orders/user, p=1.6e-10) came solely from order frequency, not new buyer conversion (+0.35 pp, p=0.38), and <b>decayed −4.26 pp/week (R²=0.81, p=0.0022)</b> from <b>+36.6% (Wk 9) to −0.03% (Wk 16)</b>. Free delivery destroyed <b>−₹14.16/assigned user</b> in total company CM (p=8.4e-6); Wk-9 FD buyers retained 3.0 pp <i>worse</i> by Wk 16 (30.5% vs 33.5%).</li>
    <li><b>Strong night repeat habit (85.7%), zero proven daytime halo.</b> 7,687 of 8,968 night buyers reordered at night (steady-state ~<b>3,413 orders/wk</b>, 95% PI 3,154–3,672). However, Growth's daytime-habit claim fails causal tests: DiD = <b>−0.053 day orders/user</b> (p=0.089) and randomized ITT = <b>+0.033</b> (p=0.275). Night cannot be subsidized by an unproven daytime spillover — it must pay for itself.</li>
  </ol>

  <div class="charts">
    <div class="chart-card"><img src="{c04_uri}" alt="City break-even"></div>
    <div class="chart-card"><img src="{c05_uri}" alt="Experiment novelty decay"></div>
  </div>

  <h2>8-Week Action Scenarios (Static Post-Novelty Simulation)</h2>
  <table>
    <thead><tr><th>Strategic Option</th><th class="num">Stores</th><th>Fee &amp; Promo</th><th class="num">8-Wk Night CM</th><th class="num">CM / Order</th><th>Operational Note</th></tr></thead>
    <tbody>
      <tr><td>Status quo (baseline)</td><td class="num">16</td><td>0/25 split + NIGHT15</td><td class="num neg">−₹6.32L</td><td class="num neg">−₹21.52</td><td>Unsustainable subsidy + low density</td></tr>
      <tr><td>End free delivery only</td><td class="num">16</td><td>₹25 flat + NIGHT15</td><td class="num neg">−₹2.38L</td><td class="num neg">−₹8.10</td><td>Recovers ₹3.94L immediately</td></tr>
      <tr><td>End FD + sunset NIGHT15</td><td class="num">16</td><td>₹25 flat, no promo</td><td class="num pos">+₹0.10L</td><td class="num pos">+₹0.36</td><td>Barely breaks even overall</td></tr>
      <tr><td>Exit Gur &amp; Hyd + end FD (fallback)</td><td class="num">8</td><td>₹25 flat + NIGHT15</td><td class="num pos">+₹1.54L</td><td class="num pos">+₹8.08</td><td>Fastest de-risk if hub SLA fails</td></tr>
      <tr class="hl"><td>Recommended: 12 hubs + end FD</td><td class="num">12</td><td>₹25 flat + NIGHT15</td><td class="num pos">+₹2.78L</td><td class="num pos">+₹9.46</td><td>Gur/Hyd 4→2 hubs (~42–43/sn steady state)</td></tr>
      <tr class="hl"><td>Recommended + sunset NIGHT15</td><td class="num">12</td><td>₹25 flat, no promo</td><td class="num pos">+₹5.26L</td><td class="num pos">+₹17.91</td><td>A/B-test NIGHT15 removal before rollout</td></tr>
    </tbody>
  </table>

  <h2>Key Risks &amp; Mitigations</h2>
  <div class="risks">
    <div class="risk"><b>Hub SLA &amp; Radius Risk:</b> Consolidating 4→2 stores widens radius and may erode 15-min on-time % (80.3% today). <i>Mitigation:</i> Pilot 2-hub model in <b>Hyderabad first</b> for 4 weeks; exit city if on-time &lt;70%.</div>
    <div class="risk"><b>Price / Promo Elasticity:</b> Re-imposing ₹25 fee or cutting <code>NIGHT15</code> may dent volume 5–10% vs static model. <i>Mitigation:</i> Revert FD immediately (Wk 16 showed 0% lift), holdback-test <code>NIGHT15</code> sunset.</div>
    <div class="risk"><b>Refunds &amp; Hidden Costs:</b> Night refund rate is <b>2.72% vs 1.81% day</b> (flat on-time vs late → picking/drop issue); deducting 22% refund GM cuts CM by ₹2.84/ord. <i>Mitigation:</i> Photo proof + SKU audit.</div>
  </div>

  <div class="foot">
    <span><b>Cost basis:</b> cost_sheet.json (22% goods GM, ₹7 pkg, ₹2,300/store-night across 896 store-nights; 0 empty).</span>
    <span><b>Next Review:</b> 21 Dec 2026 (end of Wk 20) — check post-FD volume vs 3,413/wk forecast &amp; hub SLA.</span>
  </div>
</body>
</html>"""
    memo_html_path = REPORTS / "Zippto_CFO_Memo_1Page.html"
    memo_html_path.write_text(memo_html, encoding="utf-8")
    if not skip_pdf:
        render_pdf(memo_html_path, REPORTS / "Zippto_CFO_Memo_1Page.pdf")


def build_full_report(m: dict, answer_rows: list[dict[str, str]], skip_pdf: bool = False) -> None:
    a = m["audit"]
    ue_n = m["unit_economics"]["night"]
    ue_d = m["unit_economics"]["day"]
    nt = m["experiment"]["novelty_trend"]
    bal = m["experiment"]["balance"]
    o = m["experiment"]["outcomes"]
    fc = m["bonus"]["forecast_4w"]
    halo = m["bonus"]["daytime_halo"]

    # Embed all 8 charts cleanly
    uris = {f"c{i}": img_data_uri(name) for i, name in enumerate([
        "01_data_quality_funnel.png",
        "02_unit_economics_waterfall.png",
        "03_hour_band_economics.png",
        "04_city_night_breakeven.png",
        "05_experiment_novelty_decay.png",
        "06_experiment_forest_outcomes.png",
        "07_scenarios_8w_impact.png",
        "08_bonus_halo_and_forecast.png",
    ], start=1)}

    # Build 2-col compact city spelling rows (saves an entire half-empty page!)
    cv_sorted = sorted(a["raw_city_variants"].items(), key=lambda x: -x[1]["count"])
    cv_left = cv_sorted[:7]
    cv_right = cv_sorted[7:]
    city_var_rows = ""
    for i in range(len(cv_left)):
        k1, v1 = cv_left[i]
        s1 = "Canon." if k1 == v1["canonical"] else "Fixed"
        row = f"<td><code>{html.escape(repr(k1))}</code></td><td>{v1['canonical']}</td><td class='num'>{v1['count']:,}</td><td>{s1}</td>"
        if i < len(cv_right):
            k2, v2 = cv_right[i]
            s2 = "Canon." if k2 == v2["canonical"] else "Fixed"
            row += f"<td style='border-left:1.5px solid #CBD5E1;'><code>{html.escape(repr(k2))}</code></td><td>{v2['canonical']}</td><td class='num'>{v2['count']:,}</td><td>{s2}</td>"
        else:
            row += "<td style='border-left:1.5px solid #CBD5E1;' colspan='4'></td>"
        city_var_rows += f"<tr>{row}</tr>"

    # Build 12 Q rows
    q_table_rows = "".join(
        f"<tr><td><b>{r['Q#']}</b></td><td>{html.escape(r['Question'])}</td><td><b>{html.escape(r['Answer'])}</b></td><td class='small'>{html.escape(r['Notes'])}</td></tr>"
        for r in answer_rows
    )

    # Hour band rows
    hb_rows_html = ""
    for hb in ["00-04 (Night)", "06-10 (Morning)", "10-16 (Midday)", "16-22 (Evening Peak)", "22-24 (Late Night)"]:
        r = m["unit_economics"]["by_hour_band"][hb]
        cls = " class='hl-red'" if r["cm_per_order"] < 0 else ""
        hb_rows_html += (
            f"<tr{cls}><td>{hb}</td><td class='num'>{r['orders']:,}</td><td class='num'>₹{r['aov_gmv']:.2f}</td>"
            f"<td class='num'>₹{r['discount_per_order']:.2f}</td><td class='num'>₹{r['delivery_fee_per_order']:.2f}</td>"
            f"<td class='num'>₹{r['net_rev_per_order']:.2f}</td><td class='num'>₹{r['rider_cost_per_order']:.2f}</td>"
            f"<td class='num'>₹{r['night_store_cost_per_order']:.2f}</td><td class='num'><b>₹{r['cm_per_order']:+.2f}</b></td>"
            f"<td class='num'>{r['on_time_pct']:.1f}%</td><td class='num'>{r['refund_rate_gmv_pct']:.2f}%</td></tr>"
        )

    # City night rows
    city_night_html = ""
    for city in ["Hyderabad", "Gurugram", "Mumbai", "Bengaluru"]:
        r = m["unit_economics"]["by_city_night"][city]
        city_night_html += (
            f"<tr><td><b>{city}</b></td><td class='num'>{r['orders']:,}</td><td class='num'>{r['orders_per_store_night']:.1f}</td>"
            f"<td class='num'>₹{r['cm_ex_store_per_order']:+.2f}</td><td class='num'>₹{r['night_store_cost_per_order']:.2f}</td>"
            f"<td class='num neg'>₹{r['cm_per_order']:+.2f}</td><td class='num'>₹{r['cm_total']/1e5:+.2f}L</td>"
            f"<td class='num'>{r['breakeven_orders_per_sn_fee25']:.1f}</td><td class='num pos'>₹{r['projected_cm_per_order_fee25']:+.2f}</td>"
            f"<td class='num pos'>₹{r['hub2_fee25_cm_per_order']:+.2f}</td></tr>"
        )

    # Experiment outcomes rows
    exp_rows = ""
    for lbl, key in [
        ("Night orders / assigned user (Q12)", "night_orders_per_assigned_user"),
        ("Night orders / buyer (frequency)", "night_orders_per_buyer"),
        ("Night conversion rate (% users)", "night_conversion_rate"),
        ("Night repeat rate (2+ among buyers)", "night_repeat_rate_among_buyers"),
        ("Night AOV (GMV / order)", "night_aov_per_order"),
        ("Night CM / order (₹)", "night_cm_per_order"),
        ("Night CM / assigned user (₹)", "night_cm_per_assigned_user"),
        ("Night on-time %", "night_on_time_pct"),
        ("Night refund incidence (%)", "night_refund_incidence"),
        ("Post-launch Day orders / user (ITT)", "post_day_orders_per_assigned_user"),
        ("Total post orders / user (ITT)", "total_post_orders_per_assigned_user"),
        ("Total post CM / user (₹, ITT)", "total_post_cm_per_assigned_user"),
    ]:
        r = o[key]
        if "diff" in r:
            if r["mean_fd"] < 0 and r["mean_ctrl"] < 0:
                rel_disp = f"{abs(r['mean_fd'])/abs(r['mean_ctrl']):.2f}× loss"
            else:
                rel_disp = f"{r['rel_lift_pct']:+.2f}%"
            exp_rows += f"<tr><td>{lbl}</td><td class='num'>{r['mean_fd']:.4f}</td><td class='num'>{r['mean_ctrl']:.4f}</td><td class='num'>{r['diff']:+.4f}</td><td class='num'>[{r['ci_95_lo']:+.3f}, {r['ci_95_hi']:+.3f}]</td><td class='num'>{rel_disp}</td><td class='num'>{r['p_value']:.3g}</td></tr>"
        else:
            exp_rows += f"<tr><td>{lbl}</td><td class='num'>{r['p_treat']*100:.2f}%</td><td class='num'>{r['p_ctrl']*100:.2f}%</td><td class='num'>{r['diff_pp']:+.2f} pp</td><td class='num'>[{r['ci_95_lo_pp']:+.2f}, {r['ci_95_hi_pp']:+.2f}] pp</td><td class='num'>{r['rel_lift_pct']:+.2f}%</td><td class='num'>{r['p_value']:.3g}</td></tr>"

    # Weekly novelty rows
    wk_rows = "".join(
        f"<tr><td>Week {r['week_num']} ({r['week_start']})</td><td class='num'>{r['fd_orders']:,}</td><td class='num'>{r['ct_orders']:,}</td>"
        f"<td class='num'>{r['mean_fd']:.4f}</td><td class='num'>{r['mean_ctrl']:.4f}</td>"
        f"<td class='num'><b>{r['rel_lift_pct']:+.2f}%</b></td><td class='num'>[{r['rel_ci_95_lo_pct']:+.1f}%, {r['rel_ci_95_hi_pct']:+.1f}%]</td><td class='num'>{r['p_value']:.3g}</td></tr>"
        for r in m["experiment"]["weekly_novelty"]
    )

    # Forecast rows
    fc_rows = "".join(
        f"<tr><td>Week {r['week_num']} ({r['week_start']})</td><td class='num'><b>{r['steady_state_pred']:,.0f}</b></td>"
        f"<td class='num'>{r['steady_state_pi80_lo']:,.0f} – {r['steady_state_pi80_hi']:,.0f}</td>"
        f"<td class='num'>{r['steady_state_pi95_lo']:,.0f} – {r['steady_state_pi95_hi']:,.0f}</td>"
        f"<td class='num'>{r['linear_trend_pred']:,.0f}</td><td class='num'>{r['recent4_avg_pred']:,.0f}</td></tr>"
        for r in fc["forecast_weeks"]
    )

    # SQL appendix
    sql_appendix = "".join(
        f"<div class='sql-block'><div class='sql-title'>{r['Q#']}: {html.escape(r['Question'])}</div><pre>{html.escape(r['SQL Query'])}</pre></div>"
        for r in answer_rows
    )

    report_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zippto Night Owl — Full Data Analyst Report</title>
<style>
  @page {{ size: A4; margin: 13mm 14mm 14mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1E293B; margin: 0; font-size: 8.8pt; line-height: 1.42; }}
  .cover {{ background: linear-gradient(135deg, #0F172A 0%, #1E3A5F 100%); color: #FFF; padding: 34px 32px; border-radius: 8px; margin-bottom: 18px; page-break-after: always; min-height: 255mm; display: flex; flex-direction: column; justify-content: space-between; }}
  .cover .eyebrow {{ color: #5EEAD4; font-size: 9pt; letter-spacing: 1.6px; text-transform: uppercase; font-weight: 700; }}
  .cover h1 {{ font-size: 30pt; line-height: 1.12; margin: 14px 0 12px 0; }}
  .cover .subtitle {{ font-size: 13pt; color: #CBD5E1; max-width: 90%; line-height: 1.4; }}
  .cover-kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 28px 0; }}
  .cover-kpi {{ background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.18); border-radius: 6px; padding: 14px 12px; }}
  .cover-kpi .v {{ font-size: 19pt; font-weight: 800; color: #5EEAD4; }}
  .cover-kpi .l {{ font-size: 7.5pt; color: #CBD5E1; text-transform: uppercase; margin-top: 4px; }}
  .cover-verdict {{ background: rgba(13,148,136,0.2); border-left: 4px solid #5EEAD4; padding: 14px 16px; border-radius: 4px; font-size: 10pt; line-height: 1.48; }}
  .cover-meta {{ border-top: 1px solid rgba(255,255,255,0.22); padding-top: 14px; display: flex; justify-content: space-between; font-size: 8.5pt; color: #CBD5E1; }}
  h1.sec {{ font-size: 14.5pt; color: #0F172A; border-bottom: 2.5px solid #0D9488; padding-bottom: 4px; margin: 18px 0 8px 0; page-break-after: avoid; }}
  h2 {{ font-size: 10.5pt; color: #1E3A5F; margin: 12px 0 5px 0; page-break-after: avoid; }}
  .badge {{ display: inline-block; background: #0F172A; color: #5EEAD4; font-size: 7.2pt; font-weight: 700; padding: 1.5px 6px; border-radius: 3px; vertical-align: middle; margin-right: 6px; letter-spacing: 0.4px; }}
  .callout {{ background: #F0FDFA; border-left: 4px solid #0D9488; padding: 8px 12px; border-radius: 4px; margin: 8px 0; font-size: 8.5pt; }}
  .callout.warn {{ background: #FEF2F2; border-left-color: #DC2626; }}
  .callout.amber {{ background: #FFFBEB; border-left-color: #D97706; }}
  table {{ width: 100%; border-collapse: collapse; margin: 7px 0 11px 0; font-size: 7.6pt; page-break-inside: avoid; }}
  th {{ background: #1E293B; color: #FFF; padding: 5px 6px; text-align: left; font-weight: 600; }}
  td {{ padding: 4px 6px; border-bottom: 1px solid #E2E8F0; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #F8FAFC; }}
  tr.hl-red td {{ background: #FEF2F2 !important; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .small {{ font-size: 7.1pt; color: #475569; }}
  .neg {{ color: #B91C1C; font-weight: 700; }}
  .pos {{ color: #0F766E; font-weight: 700; }}
  figure {{ margin: 10px 0 12px 0; padding: 6px; border: 1px solid #E2E8F0; border-radius: 5px; background: #FFF; page-break-inside: avoid; }}
  figure img {{ width: 100%; height: auto; display: block; }}
  figcaption {{ font-size: 7.4pt; color: #475569; margin-top: 4px; text-align: center; font-style: italic; }}
  .pb {{ page-break-before: always; }}
  .sql-block {{ margin: 6px 0; page-break-inside: avoid; border: 1px solid #CBD5E1; border-radius: 4px; overflow: hidden; }}
  .sql-title {{ background: #F1F5F9; padding: 3px 8px; font-size: 7.2pt; font-weight: 700; color: #0F172A; border-bottom: 1px solid #CBD5E1; }}
  pre {{ margin: 0; padding: 5px 8px; font-family: Consolas, "Courier New", monospace; font-size: 6.4pt; line-height: 1.3; background: #FAFAFA; white-space: pre-wrap; }}
  .ai-grid {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 9px; margin-top: 6px; }}
  .ai-card {{ border: 1px solid #CBD5E1; border-top: 3px solid #2563EB; border-radius: 5px; padding: 9px; background: #F8FAFC; font-size: 7.9pt; }}
  .ai-card.err {{ border-top-color: #DC2626; background: #FEF2F2; }}
  .ai-card.chk {{ border-top-color: #0D9488; background: #F0FDFA; }}
  .ai-card h3 {{ margin: 0 0 5px 0; font-size: 8.8pt; color: #0F172A; }}
  /* Embedded 1-page CFO Memo (Page 2) */
  .memo-wrap {{ page-break-after: always; font-size: 7.7pt; line-height: 1.3; }}
  .memo-hdr {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2.5px solid #0F172A; padding-bottom: 4px; margin-bottom: 6px; }}
  .memo-hdr h1 {{ margin: 0; font-size: 13.5pt; color: #0F172A; }}
  .memo-hdr .msub {{ font-size: 7pt; color: #475569; text-transform: uppercase; letter-spacing: 0.6px; font-weight: 700; }}
  .memo-meta {{ font-size: 7.1pt; color: #475569; text-align: right; line-height: 1.32; }}
  .memo-dec {{ background: #0F172A; color: #FFFFFF; padding: 7px 10px; border-radius: 5px; margin-bottom: 6px; }}
  .memo-dec .tag {{ color: #5EEAD4; font-size: 6.8pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.6px; }}
  .memo-dec p {{ margin: 2px 0 0 0; font-size: 8.1pt; line-height: 1.32; }}
  .memo-kpis {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px; margin-bottom: 6px; }}
  .memo-kpi {{ background: #F8FAFC; border: 1px solid #CBD5E1; border-top: 3px solid #0D9488; border-radius: 4px; padding: 4px 5px; text-align: center; }}
  .memo-kpi.red {{ border-top-color: #DC2626; }}
  .memo-kpi .v {{ font-size: 10.6pt; font-weight: 800; color: #0F172A; }}
  .memo-kpi .l {{ font-size: 6.1pt; color: #475569; text-transform: uppercase; margin-top: 1px; }}
  .memo-charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin: 5px 0; }}
  .memo-charts .mc {{ border: 1px solid #E2E8F0; border-radius: 4px; padding: 3px; background: #FFF; }}
  .memo-charts img {{ width: 100%; height: auto; display: block; }}
  .memo-risks {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 5px; margin-top: 3px; }}
  .memo-risk {{ background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3px solid #D97706; border-radius: 3px; padding: 4px 6px; font-size: 6.9pt; line-height: 1.26; }}
  .memo-foot {{ margin-top: 6px; padding-top: 3px; border-top: 1px solid #CBD5E1; font-size: 6.3pt; color: #64748B; display: flex; justify-content: space-between; }}
  .m1-tight td, .m1-tight th {{ padding: 2.6px 4.5px; font-size: 6.9pt; }}
  .m1-fig img {{ max-height: 220px; width: auto !important; margin: 0 auto; }}
</style>
</head>
<body>

  <!-- COVER PAGE -->
  <div class="cover">
    <div>
      <div class="eyebrow">India AI Open • Round 2 • Data Analyst Case Study</div>
      <h1>Zippto Night Owl:<br>Unit Economics, Experiment Readout &amp; Verdict</h1>
      <div class="subtitle">Settling the CFO vs. Growth debate on midnight-to-4 AM grocery delivery across 4 cities using 340,249 raw order rows, 42,000 randomized users, and reproducible SQL + Python analytics.</div>
      <div class="cover-kpis">
        <div class="cover-kpi"><div class="v">316,981</div><div class="l">Clean Delivered Orders</div></div>
        <div class="cover-kpi"><div class="v">−₹21.52</div><div class="l">Night CM / Order (8w)</div></div>
        <div class="cover-kpi"><div class="v">+14.85%</div><div class="l">Pooled FD Lift (0% Wk 16)</div></div>
        <div class="cover-kpi"><div class="v">+₹5.26L</div><div class="l">Optimized 8w Swing</div></div>
      </div>
      <div class="cover-verdict">
        <b>Core Verdict:</b> Neither side is fully right — <b>don't kill night delivery, fix it.</b> The CFO is right that nights burned <b>₹6.32 Lakh</b> in 8 weeks (and free delivery wasted <b>₹4.05L</b> on a novelty bump that faded to <b>−0.03%</b> by Week 16). Growth is right that night buyers repeat heavily (<b>85.7%</b> placed 2+ orders), though daytime halo is statistically unproven. Revert all users to the <b>₹25 night delivery fee</b>, keep <b>Bengaluru &amp; Mumbai</b> at 4 stores, and pilot <b>4→2 hub consolidation in Gurugram &amp; Hyderabad</b>.
      </div>
    </div>
    <div>
      <p style="font-size:8.6pt;color:#CBD5E1;margin-bottom:10px;"><b>Contents:</b> Page 2: Executive CFO Memo (M6) • M1 Data Quality Audit • M2 Unit Economics &amp; Scenarios • M3 12 Business Questions • M4 Experiment Readout &amp; Novelty • M5 Dashboard &amp; Bonus (Halo + 4-Week Forecast) • M7 AI Judgment • Appendix: Exact SQL Queries</p>
      <div class="cover-meta">
        <span><b>Dataset:</b> Zippto Night Owl v1.1 (3 Aug – 22 Nov 2026)</span>
        <span><b>Stack:</b> Python, Parquet, SQLite, Plotly, Streamlit</span>
        <span><b>Date:</b> 23 November 2026</span>
      </div>
    </div>
  </div>

  <!-- PAGE 2: EMBEDDED 1-PAGE EXECUTIVE CFO MEMO (M6) -->
  <div class="memo-wrap">
    <div class="memo-hdr">
      <div>
        <div class="msub">Executive Decision Memorandum • M6</div>
        <h1>Zippto Night Owl (00:00–04:00 IST)</h1>
      </div>
      <div class="memo-meta"><b>To:</b> CFO &amp; Growth Lead<br><b>From:</b> Data Analytics | <b>Date:</b> 23 Nov 2026<br><b>Scope:</b> 316,981 clean orders (Wk 1–16)</div>
    </div>

    <div class="memo-dec">
      <div class="tag">Recommended Decision</div>
      <p><b>Do NOT shut down midnight delivery — fix it.</b> Immediately <b>end free night delivery</b> (revert all users to ₹25), <b>protect Bengaluru &amp; Mumbai</b> (4 stores each), <b>pilot 4→2 hub consolidation in Gurugram &amp; Hyderabad</b>, and <b>A/B-test retiring <code>NIGHT15</code></b>. Projected swing: <b>−₹6.32L → +₹2.78L to +₹5.26L per 8 weeks</b>.</p>
    </div>

    <div class="memo-kpis">
      <div class="memo-kpi red"><div class="v">−₹21.52</div><div class="l">Night CM / Order (8w)</div></div>
      <div class="memo-kpi"><div class="v">+₹48.71</div><div class="l">Variable CM ex-Store</div></div>
      <div class="memo-kpi red"><div class="v">−0.03%</div><div class="l">FD Lift by Week 16</div></div>
      <div class="memo-kpi"><div class="v">85.7%</div><div class="l">Night Repeat Rate (2+)</div></div>
      <div class="memo-kpi red"><div class="v">84%</div><div class="l">Loss in Gur + Hyd</div></div>
    </div>

    <h2 style="margin:6px 0 3px 0;font-size:8.9pt;border-bottom:1px solid #E2E8F0;padding-bottom:2px;">THREE PIECES OF EVIDENCE</h2>
    <ol style="margin:0 0 5px 0;padding-left:14px;">
      <li style="margin-bottom:3px;"><b>Night is variable-margin positive; fixed store density + subsidies drive the red ink.</b> Night earns <b>+₹48.71/order</b> before ₹2,300/store-night fixed cost (<b>+₹61.99</b> at Control's ₹25 fee). Break-even density at ₹25 fee is <b>37.1 orders/store-night</b>: Bengaluru (<b>45.0/sn</b>) and Mumbai (<b>40.1/sn</b>) turn profitable (+₹11.49 and +₹4.26/order) once FD ends. Hyderabad (22.6/sn, <b>−₹52.14/ord</b>) and Gurugram (23.4/sn, <b>−₹50.65/ord</b>) drive <b>₹5.29L of ₹6.32L</b> total losses. <code>NIGHT15</code> cuts CM by a further ₹13.91/order.</li>
      <li style="margin-bottom:3px;"><b>Free delivery's +14.85% lift is a vanished novelty effect (−₹4.05L incremental cost).</b> Randomization passed SRM (p=0.34), city (p=0.49), and pre-launch order balance (p=0.83). Pooled lift (0.7467 vs 0.6501 orders/user, p=1.6e-10) came solely from order frequency, not new buyer conversion (+0.35 pp, p=0.38), and <b>decayed −4.26 pp/week (R²=0.81, p=0.0022)</b> from <b>+36.6% (Wk 9) to −0.03% (Wk 16)</b>. Free delivery destroyed <b>−₹14.16/assigned user</b> in total company CM (p=8.4e-6); Wk-9 FD buyers retained 3.0 pp <i>worse</i> by Wk 16 (30.5% vs 33.5%).</li>
      <li style="margin-bottom:3px;"><b>Strong night repeat habit (85.7%), zero proven daytime halo.</b> 7,687 of 8,968 night buyers reordered at night (steady-state ~<b>3,413 orders/wk</b>, 95% PI 3,154–3,672). However, Growth's daytime-habit claim fails causal tests: DiD = <b>−0.053 day orders/user</b> (p=0.089) and randomized ITT = <b>+0.033</b> (p=0.275). Night cannot be subsidized by an unproven daytime spillover — it must pay for itself.</li>
    </ol>

    <div class="memo-charts">
      <div class="mc"><img src="{uris['c4']}" alt="City break-even"></div>
      <div class="mc"><img src="{uris['c5']}" alt="Novelty decay"></div>
    </div>

    <h2 style="margin:6px 0 3px 0;font-size:8.9pt;border-bottom:1px solid #E2E8F0;padding-bottom:2px;">8-WEEK ACTION SCENARIOS (STATIC POST-NOVELTY SIMULATION)</h2>
    <table style="font-size:7pt;margin:2px 0 5px 0;">
      <thead><tr><th>Strategic Option</th><th class="num">Stores</th><th>Fee &amp; Promo</th><th class="num">8-Wk Night CM</th><th class="num">CM / Order</th><th>Operational Note</th></tr></thead>
      <tbody>
        <tr><td>Status quo (baseline)</td><td class="num">16</td><td>0/25 split + NIGHT15</td><td class="num neg">−₹6.32L</td><td class="num neg">−₹21.52</td><td>Unsustainable subsidy + low density</td></tr>
        <tr><td>End free delivery only</td><td class="num">16</td><td>₹25 flat + NIGHT15</td><td class="num neg">−₹2.38L</td><td class="num neg">−₹8.10</td><td>Recovers ₹3.94L immediately</td></tr>
        <tr><td>End FD + sunset NIGHT15</td><td class="num">16</td><td>₹25 flat, no promo</td><td class="num pos">+₹0.10L</td><td class="num pos">+₹0.36</td><td>Barely breaks even overall</td></tr>
        <tr><td>Exit Gur &amp; Hyd + end FD (fallback)</td><td class="num">8</td><td>₹25 flat + NIGHT15</td><td class="num pos">+₹1.54L</td><td class="num pos">+₹8.08</td><td>Fastest de-risk if hub SLA fails</td></tr>
        <tr style="background:#F0FDFA;font-weight:700;"><td>Recommended: 12 hubs + end FD</td><td class="num">12</td><td>₹25 flat + NIGHT15</td><td class="num pos">+₹2.78L</td><td class="num pos">+₹9.46</td><td>Gur/Hyd 4→2 hubs (~42–43/sn steady state)</td></tr>
        <tr style="background:#F0FDFA;font-weight:700;"><td>Recommended + sunset NIGHT15</td><td class="num">12</td><td>₹25 flat, no promo</td><td class="num pos">+₹5.26L</td><td class="num pos">+₹17.91</td><td>A/B-test NIGHT15 removal before rollout</td></tr>
      </tbody>
    </table>

    <h2 style="margin:6px 0 3px 0;font-size:8.9pt;border-bottom:1px solid #E2E8F0;padding-bottom:2px;">KEY RISKS &amp; MITIGATIONS</h2>
    <div class="memo-risks">
      <div class="memo-risk"><b>Hub SLA &amp; Radius Risk:</b> Consolidating 4→2 stores widens radius and may erode 15-min on-time % (80.3% today). <i>Mitigation:</i> Pilot 2-hub model in <b>Hyderabad first</b> for 4 weeks; exit city if on-time &lt;70%.</div>
      <div class="memo-risk"><b>Price / Promo Elasticity:</b> Re-imposing ₹25 fee or cutting <code>NIGHT15</code> may dent volume 5–10% vs static model. <i>Mitigation:</i> Revert FD immediately (Wk 16 showed 0% lift), holdback-test <code>NIGHT15</code> sunset.</div>
      <div class="memo-risk"><b>Refunds &amp; Hidden Costs:</b> Night refund rate is <b>2.72% vs 1.81% day</b> (flat on-time vs late → picking/drop issue); deducting 22% refund GM cuts CM by ₹2.84/ord. <i>Mitigation:</i> Photo proof + SKU audit.</div>
    </div>

    <div class="memo-foot">
      <span><b>Cost basis:</b> cost_sheet.json (22% goods GM, ₹7 pkg, ₹2,300/store-night across 896 store-nights; 0 empty).</span>
      <span><b>Next Review:</b> 21 Dec 2026 (end of Wk 20) — check post-FD volume vs 3,413/wk forecast &amp; hub SLA.</span>
    </div>
  </div>

  <!-- SECTION M1 (ALL ON ONE TIGHT PAGE) -->
  <h1 class="sec" style="margin-top:0;"><span class="badge">M1</span>Data Quality Audit &amp; Cleaning Pipeline</h1>
  <p style="font-size:8.1pt;margin:4px 0 6px 0;">We audited all 7 input files before running a single business query. While the dimension tables (<code>customers.csv</code>: 42,000, <code>stores.csv</code>: 28, <code>riders.csv</code>: 240, <code>experiment_assignment.csv</code>: 42,000) have zero duplicates and zero nulls, <code>orders.csv</code> (<b>340,249 raw rows</b>) contains <b>five major planted issues</b> plus cancelled rows. Every issue was fixed deterministically in <code>src/pipeline.py</code> and mirrored in <code>sql/01_cleaning_and_schema.sql</code>.</p>

  <table class="m1-tight" style="margin:4px 0 6px 0;">
    <thead><tr><th>#</th><th>Data Quality Issue</th><th class="num">Raw / Affected Rows</th><th>Before → After Fix</th><th>Why It Matters</th></tr></thead>
    <tbody>
      <tr><td>1</td><td><b>Duplicate <code>order_id</code> rows</b></td><td class="num"><b>3,702</b> removed</td><td>340,249 → 336,547 unique IDs</td><td>Only <b>1,133</b> are exact raw dupes! 1,022 differ in city spelling, 775 in UTC/IST, 772 in both. Naive <code>drop_duplicates()</code> leaves 2,569 hidden dupes.</td></tr>
      <tr><td>2</td><td><b>Mixed UTC &amp; IST timestamps</b></td><td class="num"><b>102,224</b> (30.04%)</td><td><code>legacy_pos</code> ('Z') shifted +05:30 to IST</td><td>Without shift, <b>15,602</b> clean delivered orders flip night/day (8,835 post-launch night orders missed!) and 171 cross the launch date.</td></tr>
      <tr><td>3</td><td><b>City spelling variants</b></td><td class="num"><b>102,359</b> (30.08%)</td><td>9 variants → 4 canonical cities</td><td>Includes trailing spaces (<code>'bengaluru '</code>, <code>'hyderabad '</code>). 0 mismatches vs <code>stores.csv</code>, <code>riders.csv</code>, <code>customers.csv</code> post-clean.</td></tr>
      <tr><td>4</td><td><b>Test / QA orders</b></td><td class="num"><b>917</b> raw (<b>900</b> dedup)</td><td>Removed <code>is_test = True</code></td><td>All <code>C_TEST_QA</code>, <code>gmv=₹1.00</code>, absent from <code>customers.csv</code>; 171 rows have <code>SAVE15</code> making <code>discount &gt; gmv</code> (up to ₹75 off ₹1!).</td></tr>
      <tr><td>5</td><td><b>Refunds as separate negative rows</b></td><td class="num"><b>10,128</b> raw (<b>10,005</b> dedup)</td><td>Linked via <code>-R</code> suffix → parent order</td><td>Refund timestamps are shifted <b>exactly +6.0h</b>; naive date/hour attribution mis-buckets <b>4,303</b> refunds across night/day &amp; 33 across launch.</td></tr>
      <tr><td>6</td><td><b>Cancelled orders</b></td><td class="num"><b>8,793</b> raw (<b>8,661</b> real)</td><td>Excluded from delivered KPIs; kept for diagnostics</td><td>Retained in <code>clean_cancelled_orders</code>: post-launch cancel rate is <b>4.10% night vs 2.49% day</b>.</td></tr>
    </tbody>
  </table>

  <div class="callout" style="font-size:7.6pt;padding:6px 10px;margin:5px 0;"><b>Duplicate reconciliation:</b> 3,702 removed = 3,461 real DELIVERED + 16 test DELIVERED + 123 real REFUNDED + 101 real CANCELLED + 1 test CANCELLED. After deduplicating on <code>order_id</code> and removing 900 unique test orders (870 delivered, 30 cancelled), we obtain <b>316,981 clean delivered orders</b> (143,255 pre-launch; 173,726 post-launch = 29,343 night + 144,383 day), <b>10,005 refunds</b> (100% matched to delivered orders), and <b>8,661 real cancelled orders</b>. Zero referential integrity mismatches remain.</div>

  <figure class="m1-fig" style="margin:6px 0 6px 0;padding:4px;"><img src="{uris['c1']}" alt="Cleaning funnel and UTC shift"><figcaption>Figure 1: End-to-end cleaning funnel (340,249 → 316,981 delivered) and proof of UTC→IST shift on legacy_pos orders.</figcaption></figure>

  <h2 style="margin:5px 0 3px 0;font-size:8.8pt;">Raw City Spelling Audit (340,249 Raw Rows → 4 Canonical Cities, 0 Mismatches)</h2>
  <table class="m1-tight" style="font-size:6.5pt;margin:2px 0;">
    <thead><tr><th>Raw <code>city</code></th><th>Canonical</th><th class="num">Rows</th><th>Status</th><th style="border-left:1.5px solid #94A3B8;">Raw <code>city</code></th><th>Canonical</th><th class="num">Rows</th><th>Status</th></tr></thead>
    <tbody>{city_var_rows}</tbody>
  </table>

  <!-- SECTION M2 -->
  <h1 class="sec pb"><span class="badge">M2</span>Unit Economics &amp; Contribution Margin Build-Up</h1>
  <p>Per <code>cost_sheet.json</code> and <code>cost_rider_by_hour.csv</code>: <b>Net Revenue = 22% × (GMV − discount) + delivery fee</b>; Packaging = ₹7/order; Rider cost = ₹58/order (00–04), ₹42 (04–06, 22–24), ₹34 (06–22); Night store fixed cost = ₹2,300 per night-enabled store per night (<b>16 stores × 56 nights = 896 store-nights = ₹20,60,800</b>; all 896 store-nights had ≥1 order, 0 empty). Note on refund sensitivity: strictly applying the <code>cost_sheet.json</code> formula yields Night CM = <b>−₹21.52/order</b>; deducting 22% gross margin on refunded GMV lowers it to <b>−₹24.36/order</b> (total −₹7.15L).</p>

  <figure><img src="{uris['c2']}" alt="CM waterfall"><figcaption>Figure 2: Contribution margin waterfall comparing Night (00–04 IST) vs Day (04–24 IST), Weeks 9–16.</figcaption></figure>

  <h2>Contribution Margin by Hour Band (Since Launch, All 4 Cities)</h2>
  <table>
    <thead><tr><th>Hour Band (IST)</th><th class="num">Orders</th><th class="num">AOV</th><th class="num">Disc</th><th class="num">Del Fee</th><th class="num">Net Rev</th><th class="num">Rider</th><th class="num">Store/Ord</th><th class="num">CM / Ord</th><th class="num">On-Time</th><th class="num">Refund %</th></tr></thead>
    <tbody>{hb_rows_html}</tbody>
  </table>

  <figure><img src="{uris['c3']}" alt="Hour band economics"><figcaption>Figure 3: Night is the sole margin-negative hour band, driven by lower AOV, ₹58 rider surge, free delivery, and fixed store overhead.</figcaption></figure>

  <h2>Night Unit Economics by City &amp; Break-Even Density (4 Stores / City, 56 Nights)</h2>
  <table>
    <thead><tr><th>City</th><th class="num">Night Ord</th><th class="num">Ord/SN</th><th class="num">CM ex-Store</th><th class="num">Store/Ord</th><th class="num">CM / Ord</th><th class="num">Total CM</th><th class="num">BE @ ₹25</th><th class="num">CM @ ₹25</th><th class="num">CM @ 2-Hub*</th></tr></thead>
    <tbody>{city_night_html}</tbody>
  </table>
  <p class="small"><i>*2-Hub assumes 4→2 night stores per city + ₹25 fee at observed Wk 9–16 demand (illustrative static check; wider radius may pressure 15-min SLA). Total NIGHT15 promo drag: 5,317 night orders received avg ₹59.82 discount, yielding CM of −₹32.91/order vs −₹19.00/order without promo (−₹13.91 gap).</i></p>

  <figure><img src="{uris['c4']}" alt="City break-even"><figcaption>Figure 4: Bengaluru &amp; Mumbai exceed the 37.1 orders/store-night break-even threshold at ₹25 fee; Hyderabad &amp; Gurugram drive 84% of losses.</figcaption></figure>

  <div class="callout amber"><b>Refund &amp; SLA nuance:</b> Night on-time % (<b>80.31%</b>, avg 12.5m) beats Day (<b>66.58%</b>, avg 9.1m) because Night receives a <b>15-minute promised SLA</b> vs 10 minutes in the day. Meanwhile, Night's higher refund incidence (<b>4.62%</b> vs 2.99% day) is <b>identical for on-time (4.68%) and late (4.40%) night orders</b> — proving midnight refunds stem from picking errors, stockouts, or unattended drops, not late riders.</div>

  <figure><img src="{uris['c7']}" alt="Strategic decision matrix"><figcaption>Figure 5: Illustrative 8-week night contribution margin under 7 strategic policy levers (static post-novelty simulation).</figcaption></figure>

  <!-- SECTION M3 -->
  <h1 class="sec pb"><span class="badge">M3</span>The 12 Business Questions — Summary Answer Table</h1>
  <p>Every question below was executed both in Python (<code>src/analytics.py</code>) and SQLite (<code>sql/02_twelve_questions.sql</code>) with <b>12/12 exact agreement</b>. Full SQL queries are provided in the Appendix and <code>outputs/answer_table_12_questions.csv</code>.</p>
  <table>
    <thead><tr><th>Q#</th><th>Business Question</th><th>Verified Answer</th><th>Key Context / Trap Avoided</th></tr></thead>
    <tbody>{q_table_rows}</tbody>
  </table>

  <!-- SECTION M4 -->
  <h1 class="sec"><span class="badge">M4</span>Experiment Readout: Free Night Delivery vs Control</h1>
  <p>42,000 customers were randomized on 28 Sep 2026 into <b>free_delivery</b> (₹0 night delivery fee, n = <b>{bal['srm']['n_free_delivery']:,}</b>, 50.23%) vs <b>control</b> (₹25 fee, n = <b>{bal['srm']['n_control']:,}</b>, 49.77%). Delivery-fee compliance was 100.0% across all post-launch night orders (0 leaks in either arm; daytime fee remained ₹15 for both).</p>

  <h2>1. Randomization &amp; Balance Checks</h2>
  <table>
    <thead><tr><th>Balance Check</th><th>Free Delivery</th><th>Control</th><th>Test Statistic</th><th class="num">p-value</th><th>Verdict</th></tr></thead>
    <tbody>
      <tr><td>Sample Ratio Mismatch (50/50)</td><td>21,098 (50.23%)</td><td>20,902 (49.77%)</td><td>χ² = {bal['srm']['chi2']} (df=1)</td><td class="num">{bal['srm']['p_value']}</td><td class="pos">PASS</td></tr>
      <tr><td>City Allocation (4 cities)</td><td>Balanced</td><td>Balanced</td><td>χ² = {bal['city_balance']['chi2']} (df=3)</td><td class="num">{bal['city_balance']['p_value']}</td><td class="pos">PASS</td></tr>
      <tr><td>Pre-launch orders / user (Wk 1–8)</td><td>{bal['pre_launch_orders_per_user']['mean_fd']:.4f}</td><td>{bal['pre_launch_orders_per_user']['mean_ctrl']:.4f}</td><td>Welch t = {bal['pre_launch_orders_per_user']['t_stat']:.3f}</td><td class="num">{bal['pre_launch_orders_per_user']['p_value']:.3f}</td><td class="pos">PASS</td></tr>
      <tr><td>Pre-launch GMV / user (Wk 1–8)</td><td>₹{bal['pre_launch_gmv_per_user']['mean_fd']:,.2f}</td><td>₹{bal['pre_launch_gmv_per_user']['mean_ctrl']:,.2f}</td><td>Welch t = {bal['pre_launch_gmv_per_user']['t_stat']:.3f}</td><td class="num">{bal['pre_launch_gmv_per_user']['p_value']:.3f}</td><td class="pos">PASS</td></tr>
      <tr><td>Signup tenure (days pre-launch)</td><td>{bal['signup_tenure_days']['mean_fd']:.2f} d</td><td>{bal['signup_tenure_days']['mean_ctrl']:.2f} d</td><td>Welch t = {bal['signup_tenure_days']['t_stat']:.3f}</td><td class="num">{bal['signup_tenure_days']['p_value']:.4f}</td><td>Minor (−1.15%)*</td></tr>
    </tbody>
  </table>
  <p class="small"><i>*Honest uncertainty flag: across 5 balance tests, signup tenure shows a statistically detectable −2.95-day difference (p=0.0088), but it is practically negligible (1.15% / ~0.02 SD) and uncorrelated with pre-launch spend or order counts.</i></p>

  <h2>2. Pooled Treatment Effects (Weeks 9–16, Two-Sided Tests &amp; 95% CIs)</h2>
  <table>
    <thead><tr><th>Metric</th><th class="num">Free Delivery</th><th class="num">Control</th><th class="num">Abs Diff</th><th class="num">95% CI</th><th class="num">Rel Lift</th><th class="num">p-value</th></tr></thead>
    <tbody>{exp_rows}</tbody>
  </table>

  <figure><img src="{uris['c5']}" alt="Novelty decay"><figcaption>Figure 6: Weekly free-delivery lift collapses linearly from +36.6% (Week 9) to −0.03% (Week 16): slope = −4.26 pp/wk, R² = 0.81, t = −5.13, df = 6, exact p = 0.0022.</figcaption></figure>

  <h2>3. Weekly Breakdown (Novelty Effect Check)</h2>
  <table>
    <thead><tr><th>Week</th><th class="num">FD Orders</th><th class="num">CT Orders</th><th class="num">FD / User</th><th class="num">CT / User</th><th class="num">Rel Lift</th><th class="num">95% CI</th><th class="num">p-value</th></tr></thead>
    <tbody>{wk_rows}</tbody>
  </table>

  <figure><img src="{uris['c6']}" alt="Forest plot and cohort retention"><figcaption>Figure 7: Pooled treatment-effect forest plot (left) and Week-9 first-time night buyer retention curve (right), showing FD retains 3.0 pp LESS than Control by Week 16.</figcaption></figure>

  <div class="callout warn"><b>Heterogeneous city effects:</b> Pooled night lift was highest in Gurugram (+21.9%) and Mumbai (+18.1%), and lower in Bengaluru (+10.7%) and Hyderabad (+10.5%). Still, free delivery was <b>value-destructive in every single city</b> because the ₹25 fee waiver exceeded variable margin gained once Week 11–16 novelty faded.</div>

  <!-- SECTION M5 + M7 -->
  <h1 class="sec pb"><span class="badge">M5</span>Interactive Dashboard &amp; Bonus Analyses</h1>
  <p>The live Streamlit dashboard (<code>app.py</code>, backed by a typed <code>zstd</code> Parquet store — <b>3.1× lower RAM</b> and <b>1.8× faster load</b> than CSV.gz) exposes all 6 required KPIs (<b>Orders, Net GMV, AOV, CM/Order, Repeat Rate, On-Time %</b>) with real-time filters, Quick-View presets, active filter chips, City→Store drill-down with break-even chart, Demand &amp; Sensitivity heatmaps, interactive Night P&amp;L Simulator, UTC→IST shift proof, Novelty &amp; Cohort charts, searchable 12-question SQL cards, CSV downloads, and a deterministic <b>"Ask the Data" chat</b> (15 intents, zero API key required). Quality is backed by <code>tests/test_pipeline.py</code> (cleaning, Parquet, unit-economics, SRM, 12/12 SQLite parity &amp; chat tests).</p>

  <h2>Bonus 1: Do Night Users Order More During the Day Too? (Daytime Halo Check)</h2>
  <p>A naive correlation shows night buyers placed essentially identical daytime orders post-launch (3.439 vs 3.437, diff = +0.002, p = 0.960) — and had a slight pre-launch difference (3.454 vs 3.399, +0.055, p = 0.130). Neither Difference-in-Differences (<b>−0.053 orders/user</b>, 95% CI [−0.114, +0.008], p = 0.089) nor randomized Intent-to-Treat (<b>+0.033 orders/user</b>, 95% CI [−0.026, +0.091], p = 0.275) finds a statistically significant daytime halo. Also, <b>no late-evening cannibalization</b> appeared (22:00–24:00 orders grew +0.96% post-launch vs +0.79% overall day).</p>

  <h2>Bonus 2: 4-Week Night Demand Forecast (Weeks 17–20)</h2>
  <p>Because free delivery's novelty bump fully converged to Control by Week 16, extrapolating the pooled linear slope (−51.6 orders/wk) double-counts dying Week 9–10 hype. Our recommended <b>steady-state decomposed forecast</b> scales Control's flat weekly mean (1,698.6 ± 49.7 orders/wk) to all 42,000 users = <b>3,413 orders/week</b> (95% PI: 3,154–3,672). Holdout MAPE on Weeks 15–16: Steady-state <b>4.62%</b> vs Linear <b>3.59%</b> (note: linear slightly beats during tail decay, while steady-state reflects post-convergence equilibrium).</p>
  <table>
    <thead><tr><th>Forecast Week</th><th class="num">Steady-State Pred</th><th class="num">80% PI</th><th class="num">95% PI</th><th class="num">Linear Trend</th><th class="num">Recent 4-Wk Avg</th></tr></thead>
    <tbody>{fc_rows}</tbody>
  </table>
  <p class="small"><b>City weekly steady-state forecast (orders/week):</b> Bengaluru 1,194 (42.6/sn @ 4 stores), Mumbai 1,028 (36.7/sn @ 4 stores), Hyderabad 601 (21.5/sn @ 4 stores vs <b>42.9/sn @ 2 hubs</b>), Gurugram 591 (21.1/sn @ 4 stores vs <b>42.2/sn @ 2 hubs</b>).</p>

  <figure><img src="{uris['c8']}" alt="Daytime halo and 4-week forecast"><figcaption>Figure 8: Bonus daytime halo tests (left, all CIs cross zero) and 4-week post-novelty demand forecast with 80%/95% prediction intervals (right).</figcaption></figure>

  <!-- SECTION M7 -->
  <h1 class="sec pb"><span class="badge">M7</span>AI Judgment Log: Honest Reflection</h1>
  <div class="ai-grid" style="page-break-inside:avoid;">
    <div class="ai-card">
      <h3>Where AI Helped</h3>
      <p>• Rapidly drafted the multi-table cleaning pipeline, vectorized UTC→IST conversion, and DuckDB/SQLite ETL boilerplate.<br>
      • Structured the 12 SQL verification queries, exact incomplete-gamma / Student-t(df=6) p-value routines, and 8 matplotlib publication figures.<br>
      • Built the interactive Streamlit dashboard (<code>app.py</code>) including the deterministic "Ask the Data" tab so results are immediately explorable.</p>
    </div>
    <div class="ai-card chk">
      <h3>How I Checked It</h3>
      <p>• Executed <b>independent SQLite queries</b> (<code>sql/02_twelve_questions.sql</code>) against <code>outputs/zippto_night_owl.db</code> and confirmed <b>12/12 exact matches</b> to Python.<br>
      • Ran assertion gates: 0 unmapped cities, 0 orphan <code>-R</code> refunds, 0 cross-table city mismatches, 0 normalized duplicate diffs, 100% SRM/experiment fee compliance.<br>
      • Verified every chart against <code>metrics_summary.json</code> and manually checked boundary shifts (15,602 night/day flips; 4,303 refund +6h flips).</p>
    </div>
    <div class="ai-card err">
      <h3>One Place AI Was Wrong</h3>
      <p><b>Normal-approximation p-value on 8 weekly points &amp; initial <code>drop_duplicates()</code> risk:</b><br>
      First, an initial draft computed the novelty-decay regression slope p-value using a <b>normal (z) approximation</b> (reporting <code>p = 2.9e-7</code>) even though the OLS trend has only <b>n = 8 weeks (df = 6)</b>! Catching this and replacing it with the <b>exact Student-t(df=6)</b> distribution corrected the p-value by 4 orders of magnitude to <b><code>p = 0.0022</code></b> (still significant, far more honest).<br>
      Second, naive <code>df.drop_duplicates()</code> misses <b>2,569</b> of 3,702 duplicate rows because copies differ in city spelling and UTC/IST format — caught immediately by checking <code>order_id</code> multiplicity before cleaning.</p>
    </div>
  </div>

  <!-- APPENDIX: EXACT SQL -->
  <h1 class="sec pb">Appendix — Exact SQL Queries for All 12 Questions (<code>sql/02_twelve_questions.sql</code>)</h1>
  <p class="small">Executed directly against SQLite database <code>outputs/zippto_night_owl.db</code> built by <code>src/pipeline.py</code>. All 12 results matched Python <code>src/analytics.py</code> exactly.</p>
  {sql_appendix}

</body>
</html>"""
    r_html_path = REPORTS / "Zippto_Night_Owl_Report.html"
    r_html_path.write_text(report_html, encoding="utf-8")
    if not skip_pdf:
        render_pdf(r_html_path, REPORTS / "Zippto_Night_Owl_Report.pdf")


def build_readme(m: dict) -> None:
    readme = f"""# Zippto Night Owl — Data Analyst Case Study

Settling the **CFO vs. Growth** debate on midnight-to-4 AM grocery delivery across 4 cities (Bengaluru, Mumbai, Gurugram, Hyderabad) using 340,249 raw order rows over 16 weeks and a 42,000-user randomized free-delivery experiment.

> **Executive Verdict:** **Do not kill night delivery — fix it.** Pooled night CM is **−₹21.52/order (−₹6.32L over 8 weeks)**, yet variable margin is **+₹48.71/order (+₹61.99 at the ₹25 delivery fee)**. Immediately **end free delivery** (its +14.85% pooled lift decayed from **+36.6% in Week 9 to −0.03% in Week 16**), protect **Bengaluru & Mumbai**, sunset/A-B-test **`NIGHT15`**, and **pilot 4→2 hub-store consolidation in Gurugram & Hyderabad** (84% of losses). Illustrative 8-week swing: **−₹6.32L → +₹2.78L to +₹5.26L**.

## Repository Structure

```text
├── .streamlit/config.toml                # Native Streamlit brand theme & minimal toolbar
├── app.py                                # Interactive Streamlit dashboard (M5 + Bonus 'Ask the Data' chat)
├── requirements.txt                      # Lean Python deps (incl. pyarrow for Parquet)
├── sql/
│   ├── 01_cleaning_and_schema.sql        # Reproducible SQL ETL & normalization views
│   ├── 02_twelve_questions.sql           # Exact SQLite queries for all 12 questions (M3)
│   └── 03_deep_dives.sql                 # Hour-band, novelty, store, halo & cancellation SQL
├── src/
│   ├── pipeline.py                       # Cleaning, UTC→IST, dedup, refund join, SQLite & Parquet export
│   ├── analytics.py                      # Stats, exact Student-t(df=6) CIs, SRM, novelty & 4-week forecast
│   ├── generate_charts.py                # 8 publication-grade 300-DPI charts
│   └── generate_deliverables.py          # Generates CSV/MD answers, notebook, CFO memo & combined report PDF
├── tests/
│   └── test_pipeline.py                  # Automated unittest suite (invariants, Parquet, SQL 12/12, chat)
├── notebooks/
│   └── zippto_night_owl_analysis.ipynb   # End-to-end analysis notebook (M1–M7 + Bonus)
├── outputs/
│   ├── answer_table_12_questions.csv     # All 12 Qs, answers, notes & exact SQL queries
│   ├── answer_table_12_questions.md
│   ├── metrics_summary.json              # Single verified source of truth
│   ├── dashboard_data/                   # Typed zstd Parquet (3× less RAM, ~2× faster load than CSV.gz)
│   └── charts/                           # 8 PNG figures
└── reports/
    ├── Zippto_CFO_Memo_1Page.pdf         # M6: Standalone 1-page executive CFO memo
    ├── CFO_Memo_1Page.md
    └── Zippto_Night_Owl_Report.pdf       # Complete submission PDF (Cover + 1-Page CFO Memo + M1–M7 + Bonus + SQL)
```

## Engineering & Performance Highlights
- **Typed Parquet store (`zstd`):** Replaced `delivered_orders_clean.csv.gz` with categorical/int8/int16/float64 Parquet → cut in-memory footprint from **227.8 MB → 74.2 MB (3.1× less RAM)** and cold-start load from **851 ms → 480 ms (1.8× faster)** with zero precision loss.
- **Zero-copy dashboard filtering:** Boolean mask slicing, `observed=True` categorical groupbys, unused CSV loads removed, and `on_click` sidebar/simulator callbacks (1 rerun pass instead of 2).
- **Automated test suite:** `python -m unittest discover -s tests -v` validates data-cleaning invariants, Parquet schema/RAM budget, unit-economics conservation laws, experiment SRM/novelty, **12/12 SQLite-vs-Python parity**, and all 15 `"Ask the Data"` chat intents.

## Mandatory Requirements Checklist

| Req | Deliverable | Headline Result |
|---|---|---|
| **M1 Data Quality** | `src/pipeline.py`, `sql/01_cleaning_and_schema.sql`, Report §M1 | 340,249 raw → **316,981** clean delivered (3,702 dups, 102,224 UTC rows, 102,359 city variants, 900 test orders, 10,005 `-R` refunds linked) |
| **M2 Unit Economics** | Report §M2, `sql/03_deep_dives.sql`, Dashboard Tab 2 | Night **−₹21.52/order** vs Day **+₹97.17**; Variable CM ex-store **+₹48.71** (+₹61.99 @ ₹25 fee); Break-even **37.1 orders/store-night** |
| **M3 12 Questions** | `outputs/answer_table_12_questions.csv`, `sql/02_twelve_questions.sql` | **12/12** verified identically in Python and SQLite |
| **M4 Experiment** | Report §M4, Dashboard Tab 3 | SRM pass (p=0.34); Pooled **+14.85%** (p=1.6e-10), decayed **−4.26 pp/wk** (R²=0.81, p=0.0022) to **−0.03%** in Wk 16; **−₹14.16/user** total CM |
| **M5 Dashboard** | `app.py` (Streamlit + Plotly) | Filters: City, Hour Band, Week, Experiment Group, Cost Basis + City→Store drill-down + P&L simulator |
| **M6 CFO Memo** | `reports/Zippto_CFO_Memo_1Page.pdf` (and Page 2 of full report PDF) | Exactly 1 page: clear decision, 3 evidence pillars, scenario table, 3 risks & mitigations |
| **M7 AI Judgment** | Report §M7 | Specific wins, verification gates, and 2 real errors caught (`z` vs exact `t(df=6)` p-value + naive `drop_duplicates()` trap) |
| **Bonus (+30)** | Report §Bonus, Dashboard Tab 5 | Daytime halo test (naive vs DiD vs causal ITT: **no halo**), 4-week forecast (**~3,413/wk**, 95% PI 3,154–3,672), & deterministic **"Ask the Data"** chat |

## Quick Answers to the 12 Questions

| Q# | Question | Answer |
|---|---|---|
| Q1 | Clean delivered orders (all 16 weeks) | **{m['q12']['Q1']['display']}** |
| Q2 | Net GMV by city since launch (ranked) | **{m['q12']['Q2']['display']}** |
| Q3 | Share of orders since launch at night | **{m['q12']['Q3']['display']}** |
| Q4 | AOV (GMV) night vs day since launch | **{m['q12']['Q4']['display']}** |
| Q5 | On-time % night vs day since launch | **{m['q12']['Q5']['display']}** |
| Q6 | Contribution margin/order night vs day | **{m['q12']['Q6']['display']}** |
| Q7 | Worst city CM per night order | **{m['q12']['Q7']['display']}** |
| Q8 | Night repeat rate (2+ night orders) | **{m['q12']['Q8']['display']}** |
| Q9 | Refund rate (refunded GMV / GMV) | **{m['q12']['Q9']['display']}** |
| Q10 | Duplicate order rows removed | **{m['q12']['Q10']['display']}** |
| Q11 | Raw rows with timestamps in UTC | **{m['q12']['Q11']['display']}** |
| Q12 | Experiment: night orders/user & % lift | **{m['q12']['Q12']['display']}** |

## Run Locally, Test & Deploy Live Dashboard (Streamlit Cloud)

```powershell
pip install -r requirements.txt
python -m streamlit run app.py
```

Verify everything end-to-end:
```powershell
python -m unittest discover -s tests -v
```

To get a **public live dashboard link** in 2 minutes:
1. Push this repository to GitHub (`.gitignore` excludes the large local SQLite `.db` and intermediate `reports/*.html`; `outputs/dashboard_data/delivered_orders_clean.parquet` is included so Streamlit Cloud boots fast and lean).
2. Go to [share.streamlit.io](https://share.streamlit.io), select your repo, set **Main file path** to `app.py`, and click **Deploy**.
3. Reproduce all analytics, charts & PDFs anytime (Windows PowerShell):
   ```powershell
   python src/analytics.py; python src/generate_charts.py; python src/generate_deliverables.py
   ```
"""
    (ROOT / "README.md").write_text(readme, encoding="utf-8")


def main() -> None:
    import sys
    skip_pdf = "--skip-pdf" in sys.argv
    m = load_metrics()
    rows = build_answer_table(m)
    build_notebook(m)
    build_cfo_memo(m, skip_pdf=skip_pdf)
    build_full_report(m, rows, skip_pdf=skip_pdf)
    build_readme(m)
    print("All deliverables generated successfully!" + (" (PDF skipped)" if skip_pdf else ""))


if __name__ == "__main__":
    main()
