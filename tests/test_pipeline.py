"""Automated integrity, SQL-parity, Parquet, and dashboard logic tests.

Run with:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sqlite3
import sys
import types
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

METRICS_PATH = ROOT / "outputs" / "metrics_summary.json"
DB_PATH = ROOT / "outputs" / "zippto_night_owl.db"
PARQUET_PATH = ROOT / "outputs" / "dashboard_data" / "delivered_orders_clean.parquet"
SQL_Q12_PATH = ROOT / "sql" / "02_twelve_questions.sql"


class TestZipptoNightOwl(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with open(METRICS_PATH, encoding="utf-8") as f:
            cls.metrics = json.load(f)
        cls.df = pd.read_parquet(PARQUET_PATH)
        cls.sn = pd.read_csv(ROOT / "outputs" / "dashboard_data" / "store_nights.csv")

    def test_cleaning_invariants(self) -> None:
        a = self.metrics["audit"]
        self.assertEqual(a["raw_rows"], 340249)
        self.assertEqual(a["duplicate_taxonomy"]["total_duplicate_rows_removed"], 3702)
        dup_sum = (
            a["duplicate_taxonomy"]["exact_raw_duplicates"]
            + a["duplicate_taxonomy"]["differ_city_only"]
            + a["duplicate_taxonomy"]["differ_source_ts_only"]
            + a["duplicate_taxonomy"]["differ_both_city_and_source_ts"]
        )
        self.assertEqual(dup_sum, 3702)
        self.assertEqual(a["raw_utc_rows"], 102224)
        self.assertEqual(a["dedup_test_rows_removed"], 900)
        self.assertEqual(a["dedup_refund_rows"], 10005)
        self.assertEqual(a["clean_delivered_all_16w"], 316981)
        self.assertEqual(a["referential_mismatches"], 0)
        self.assertEqual(a["clean_delivered_post_night"] + a["clean_delivered_post_day"], a["clean_delivered_post_launch"])

    def test_parquet_integrity_and_memory(self) -> None:
        self.assertEqual(len(self.df), 316981)
        self.assertEqual(self.df["order_id"].nunique(), 316981)
        self.assertEqual(set(self.df["city"].unique()), {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"})
        self.assertEqual(int(self.df.isna().sum().sum()), 0)
        # Categorical + compact numeric dtypes keep memory well under 100 MB
        mem_mb = self.df.memory_usage(deep=True).sum() / 1e6
        self.assertLess(mem_mb, 100.0, f"Expected compact RAM <100 MB, got {mem_mb:.1f} MB")

    def test_unit_economics_reconciliation(self) -> None:
        post_night = self.df.loc[self.df["since_launch"] & self.df["is_night"]]
        self.assertEqual(len(post_night), 29343)
        self.assertEqual(len(self.sn), 896)
        self.assertAlmostEqual(float(self.sn["night_store_cost_total"].sum()), 896 * 2300.0, places=2)
        self.assertAlmostEqual(float(post_night["night_store_cost"].sum()), 896 * 2300.0, places=2)
        diff_cm = (post_night["cm_before_store"] - post_night["night_store_cost"] - post_night["contribution_margin"]).abs().max()
        self.assertLess(float(diff_cm), 1e-6)
        self.assertAlmostEqual(float(post_night["contribution_margin"].mean()), -21.52177, places=3)

    def test_experiment_srm_and_novelty(self) -> None:
        srm = self.metrics["experiment"]["balance"]["srm"]
        self.assertEqual(srm["n_free_delivery"] + srm["n_control"], 42000)
        self.assertTrue(srm["passed"])
        nt = self.metrics["experiment"]["novelty_trend"]
        self.assertAlmostEqual(nt["w9_lift_pct"], 36.57, places=2)
        self.assertAlmostEqual(nt["w16_lift_pct"], -0.03, places=2)
        self.assertLess(nt["p_value_t_df6"], 0.01)

    def test_sqlite_twelve_questions_exact_parity(self) -> None:
        if not DB_PATH.exists():
            self.skipTest("Local SQLite DB not present (rebuild via src/pipeline.py)")
        sql_text = SQL_Q12_PATH.read_text(encoding="utf-8")
        queries = {}
        for blk in sql_text.split("-- @Q"):
            blk = blk.strip()
            if not blk or not blk[0].isdigit():
                continue
            lines = blk.splitlines()
            q_num = lines[0].split(":")[0].strip()
            queries[f"Q{q_num}"] = "\n".join(l for l in lines[1:] if not l.strip().startswith("--")).strip()

        con = sqlite3.connect(DB_PATH)
        try:
            q1 = pd.read_sql_query(queries["Q1"], con)
            self.assertEqual(int(q1.iloc[0, 0]), self.metrics["q12"]["Q1"]["answer"])

            q2 = pd.read_sql_query(queries["Q2"], con)
            self.assertEqual(q2["city"].tolist(), ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"])
            self.assertAlmostEqual(float(q2.iloc[0]["net_gmv_inr"]), self.metrics["q12"]["Q2"]["answer"][0]["net_gmv"], places=2)

            q3 = pd.read_sql_query(queries["Q3"], con)
            self.assertAlmostEqual(float(q3.iloc[0]["night_share_pct"]), self.metrics["q12"]["Q3"]["answer"], places=2)

            q4 = pd.read_sql_query(queries["Q4"], con)
            self.assertAlmostEqual(float(q4.iloc[0]["aov_gmv_inr"]), self.metrics["q12"]["Q4"]["night"], places=2)
            self.assertAlmostEqual(float(q4.iloc[1]["aov_gmv_inr"]), self.metrics["q12"]["Q4"]["day"], places=2)

            q5 = pd.read_sql_query(queries["Q5"], con)
            self.assertAlmostEqual(float(q5.iloc[0]["on_time_pct"]), self.metrics["q12"]["Q5"]["night"], places=2)
            self.assertAlmostEqual(float(q5.iloc[1]["on_time_pct"]), self.metrics["q12"]["Q5"]["day"], places=2)

            q6 = pd.read_sql_query(queries["Q6"], con)
            self.assertAlmostEqual(float(q6.iloc[0]["cm_per_order_inr"]), self.metrics["q12"]["Q6"]["night"], places=2)
            self.assertAlmostEqual(float(q6.iloc[1]["cm_per_order_inr"]), self.metrics["q12"]["Q6"]["day"], places=2)

            q7 = pd.read_sql_query(queries["Q7"], con)
            self.assertEqual(q7.iloc[0]["city"], "Hyderabad")
            self.assertAlmostEqual(float(q7.iloc[0]["cm_per_night_order_inr"]), self.metrics["q12"]["Q7"]["cm_per_order"], places=2)

            q8 = pd.read_sql_query(queries["Q8"], con)
            self.assertAlmostEqual(float(q8.iloc[0]["night_repeat_rate_pct"]), self.metrics["q12"]["Q8"]["answer"], places=2)

            q9 = pd.read_sql_query(queries["Q9"], con)
            self.assertAlmostEqual(float(q9.iloc[0]["refund_rate_gmv_pct"]), self.metrics["q12"]["Q9"]["night"], places=2)
            self.assertAlmostEqual(float(q9.iloc[1]["refund_rate_gmv_pct"]), self.metrics["q12"]["Q9"]["day"], places=2)

            q10 = pd.read_sql_query(queries["Q10"], con)
            self.assertEqual(int(q10.iloc[0]["duplicate_order_rows_removed"]), self.metrics["q12"]["Q10"]["answer"])

            q11 = pd.read_sql_query(queries["Q11"], con)
            self.assertEqual(int(q11.iloc[0]["raw_utc_rows"]), self.metrics["q12"]["Q11"]["answer"])

            q12 = pd.read_sql_query(queries["Q12"], con)
            self.assertAlmostEqual(float(q12.iloc[0]["pct_lift_fd_vs_control"]), self.metrics["q12"]["Q12"]["lift_pct"], places=2)
        finally:
            con.close()

    def test_dashboard_chat_intents(self) -> None:
        st_mock = types.SimpleNamespace(
            set_page_config=lambda **k: None,
            markdown=lambda *a, **k: None,
            cache_data=lambda **k: (lambda f: f),
        )
        orig_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = st_mock
        try:
            if "app" in sys.modules:
                del sys.modules["app"]
            import app  # type: ignore

            prompts = [
                "forecast next 4 weeks",
                "daytime halo",
                "data quality duplicates",
                "novelty decay",
                "experiment lift",
                "worst stores in Gurugram",
                "NIGHT15 promo",
                "refunds in Mumbai",
                "repeat rate",
                "on-time SLA",
                "break-even scenarios",
                "cancellation rate",
                "Q7",
                "rider cost",
                "Bengaluru summary",
            ]
            for prompt in prompts:
                txt, tbl = app.answer_data_question(prompt, self.df, self.metrics)
                self.assertGreater(len(txt), 20, f"Short answer for: {prompt}")
                self.assertIsNotNone(tbl, f"Missing table for: {prompt}")
                self.assertGreater(len(tbl), 0, f"Empty table for: {prompt}")
        finally:
            if orig_st is not None:
                sys.modules["streamlit"] = orig_st


if __name__ == "__main__":
    unittest.main()
