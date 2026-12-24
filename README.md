# Zippto Night Owl — Data Analyst Case Study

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
| Q1 | Clean delivered orders (all 16 weeks) | **316,981** |
| Q2 | Net GMV by city since launch (ranked) | **#1 Bengaluru: ₹32,123,771.74 | #2 Mumbai: ₹29,164,027.49 | #3 Gurugram: ₹17,017,372.66 | #4 Hyderabad: ₹16,815,852.52** |
| Q3 | Share of orders since launch at night | **16.89% (29,343 / 173,726)** |
| Q4 | AOV (GMV) night vs day since launch | **Night: ₹475.08 | Day: ₹575.30** |
| Q5 | On-time % night vs day since launch | **Night: 80.31% | Day: 66.58%** |
| Q6 | Contribution margin/order night vs day | **Night: -₹21.52 | Day: ₹97.17** |
| Q7 | Worst city CM per night order | **Hyderabad (-₹52.14/order; runner-up Gurugram -₹50.65)** |
| Q8 | Night repeat rate (2+ night orders) | **85.72% (7,687 / 8,968)** |
| Q9 | Refund rate (refunded GMV / GMV) | **Night: 2.72% | Day: 1.81%** |
| Q10 | Duplicate order rows removed | **3,702 duplicate rows (1,133 exact + 2,569 differing in city/TZ)** |
| Q11 | Raw rows with timestamps in UTC | **102,224 raw rows (30.04%)** |
| Q12 | Experiment: night orders/user & % lift | **Free Delivery: 0.7467 | Control: 0.6501 | Lift: +14.85%** |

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
