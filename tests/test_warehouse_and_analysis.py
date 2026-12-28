"""Integration tests verifying DuckDB warehouse, dbt marts, and reconciliation."""

from __future__ import annotations

import duckdb
import pytest

import config


@pytest.mark.skipif(
    not config.DUCKDB_PATH.exists(),
    reason="DuckDB warehouse not built yet. Run src/run_pipeline.py first.",
)
def test_reconciliation_and_mart_invariants():
    con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    try:
        # 1. All reconciliation checks in sql/reconcile_with_source.sql must PASS
        rec_sql = (config.SQL_DIR / "reconcile_with_source.sql").read_text(encoding="utf-8")
        rec_df = con.execute(rec_sql).df()
        assert len(rec_df) >= 10
        assert (rec_df["status"] == "PASS").all(), rec_df[rec_df["status"] != "PASS"].to_string()

        # 2. Risk scores strictly bounded [0, 100] and segment names valid
        mart_df = con.execute("SELECT * FROM main_marts.mart_customer_churn_risk").df()
        assert len(mart_df) == con.execute("SELECT COUNT(*) FROM raw.customers").fetchone()[0]
        assert mart_df["customer_id"].is_unique
        assert mart_df["churn_risk_score"].between(0, 100).all()
        assert mart_df["risk_segment"].isin(["Critical", "High", "Medium", "Low"]).all()

        # 3. Every active segment should be populated on our seeded synthetic dataset
        assert set(mart_df["risk_segment"].unique()) == {"Critical", "High", "Medium", "Low"}
        assert mart_df["estimated_balance_at_risk"].ge(0).all()

        # 4. Cleaning audit log loaded
        audit_cnt = con.execute("SELECT COUNT(*) FROM raw.cleaning_audit_log").fetchone()[0]
        assert audit_cnt > 15
    finally:
        con.close()
