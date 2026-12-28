"""Run SQL customer segmentation and source-to-mart reconciliation in DuckDB.

Saves outputs to outputs/:
  - segment_summary.csv
  - driver_action_summary.csv
  - regional_exposure.csv
  - priority_outreach_queue.csv
  - reconciliation_report.csv
  - analysis_summary.json
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import duckdb

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


def _split_sql_statements(sql_text: str) -> List[str]:
    """Split a multi-statement SQL file ignoring comment-only blocks."""
    statements = []
    for chunk in sql_text.split(";"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        cleaned = "\n".join(lines).strip()
        if cleaned:
            statements.append(cleaned)
    return statements


def run_analysis(db_path: Path = config.DUCKDB_PATH) -> Dict[str, Any]:
    config.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)

    try:
        # 1. Run segmentation SQL file (4 queries)
        seg_sql = (config.SQL_DIR / "segment_at_risk_customers.sql").read_text(encoding="utf-8")
        seg_stmts = _split_sql_statements(seg_sql)
        if len(seg_stmts) != 4:
            raise ValueError(f"Expected 4 segmentation statements, got {len(seg_stmts)}")

        df_segments = con.execute(seg_stmts[0]).df()
        df_drivers = con.execute(seg_stmts[1]).df()
        df_regions = con.execute(seg_stmts[2]).df()
        df_top20 = con.execute(seg_stmts[3]).df()

        df_segments.to_csv(config.OUTPUTS_DIR / "segment_summary.csv", index=False)
        df_drivers.to_csv(config.OUTPUTS_DIR / "driver_action_summary.csv", index=False)
        df_regions.to_csv(config.OUTPUTS_DIR / "regional_exposure.csv", index=False)
        df_top20.to_csv(config.OUTPUTS_DIR / "priority_outreach_queue.csv", index=False)

        # 2. Run reconciliation SQL file
        rec_sql = (config.SQL_DIR / "reconcile_with_source.sql").read_text(encoding="utf-8")
        df_reconcile = con.execute(rec_sql).df()
        df_reconcile.to_csv(config.OUTPUTS_DIR / "reconciliation_report.csv", index=False)

        failed_checks = df_reconcile[df_reconcile["status"] != "PASS"]

        # 3. Also spot-check top 5 flagged High/Critical customers directly vs raw.transactions
        spot_check_df = con.execute(
            """
            WITH top5 AS (
                SELECT
                    customer_id,
                    risk_segment,
                    primary_risk_driver,
                    fee_count_90d AS mart_fee_count_90d,
                    ROUND(total_fees_90d, 2) AS mart_total_fees_90d,
                    failed_loan_payments_90d AS mart_failed_pmts_90d,
                    txn_count_recent_90d AS mart_txns_recent_90d,
                    txn_count_prior_90d AS mart_txns_prior_90d
                FROM main_marts.mart_customer_churn_risk
                WHERE risk_segment IN ('Critical', 'High')
                ORDER BY churn_risk_score DESC, estimated_balance_at_risk DESC, customer_id
                LIMIT 5
            ),
            raw_check AS (
                SELECT
                    customer_id,
                    SUM(CASE WHEN direction = 'FEE' AND status = 'Posted'
                              AND transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
                             THEN 1 ELSE 0 END) AS raw_fee_count_90d,
                    ROUND(SUM(CASE WHEN direction = 'FEE' AND status = 'Posted'
                                    AND transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
                                   THEN amount ELSE 0 END), 2) AS raw_total_fees_90d,
                    SUM(CASE WHEN transaction_type = 'Loan Payment' AND status = 'Failed'
                              AND transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
                             THEN 1 ELSE 0 END) AS raw_failed_pmts_90d,
                    SUM(CASE WHEN transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
                             THEN 1 ELSE 0 END) AS raw_txns_recent_90d,
                    SUM(CASE WHEN transaction_date BETWEEN DATE '2026-01-01' AND DATE '2026-03-31'
                             THEN 1 ELSE 0 END) AS raw_txns_prior_90d
                FROM raw.transactions
                GROUP BY 1
            )
            SELECT
                t.*,
                r.raw_fee_count_90d,
                r.raw_total_fees_90d,
                r.raw_failed_pmts_90d,
                r.raw_txns_recent_90d,
                r.raw_txns_prior_90d,
                CASE
                    WHEN t.mart_fee_count_90d = r.raw_fee_count_90d
                     AND ABS(t.mart_total_fees_90d - r.raw_total_fees_90d) <= 0.01
                     AND t.mart_failed_pmts_90d = r.raw_failed_pmts_90d
                     AND t.mart_txns_recent_90d = r.raw_txns_recent_90d
                     AND t.mart_txns_prior_90d = r.raw_txns_prior_90d
                    THEN 'PASS'
                    ELSE 'FAIL'
                END AS status
            FROM top5 t
            LEFT JOIN raw_check r ON t.customer_id = r.customer_id
            """
        ).df()
        spot_check_df.to_csv(config.OUTPUTS_DIR / "top5_spot_check.csv", index=False)

        # Headline KPIs for docs/reporting
        kpi_row = con.execute(
            """
            SELECT
                COUNT(*) AS total_customers,
                SUM(CASE WHEN risk_segment IN ('Critical', 'High') THEN 1 ELSE 0 END) AS at_risk_customers,
                SUM(CASE WHEN risk_segment = 'Critical' THEN 1 ELSE 0 END) AS critical_customers,
                SUM(CASE WHEN risk_segment = 'High' THEN 1 ELSE 0 END) AS high_customers,
                SUM(CASE WHEN risk_segment = 'Medium' THEN 1 ELSE 0 END) AS medium_customers,
                SUM(CASE WHEN risk_segment = 'Low' THEN 1 ELSE 0 END) AS low_customers,
                ROUND(SUM(deposit_balance), 2) AS total_deposits,
                ROUND(SUM(total_lending_balance), 2) AS total_lending,
                ROUND(SUM(estimated_balance_at_risk), 2) AS total_balance_at_risk,
                ROUND(SUM(CASE WHEN risk_segment IN ('Critical', 'High') THEN estimated_balance_at_risk ELSE 0 END), 2) AS high_crit_balance_at_risk,
                ROUND(SUM(CASE WHEN risk_segment IN ('Critical', 'High') THEN total_fees_90d ELSE 0 END), 2) AS high_crit_fees_90d
            FROM main_marts.mart_customer_churn_risk
            """
        ).fetchdf().iloc[0].to_dict()

        summary = {
            "kpis": {k: (int(v) if isinstance(v, (int,)) else float(v)) for k, v in kpi_row.items()},
            "reconciliation_checks_total": int(len(df_reconcile)),
            "reconciliation_checks_failed": int(len(failed_checks)),
            "spot_check_top5_failed": int((spot_check_df["status"] != "PASS").sum()),
            "segments": df_segments.to_dict(orient="records"),
            "drivers": df_drivers.to_dict(orient="records"),
            "regions": df_regions.to_dict(orient="records"),
        }
        (config.OUTPUTS_DIR / "analysis_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )

        print("=== Risk Segment Summary ===")
        print(df_segments.to_string(index=False))
        print("\n=== At-Risk Drivers (Critical + High) ===")
        print(df_drivers.to_string(index=False))
        print("\n=== Reconciliation Checks ===")
        print(df_reconcile.to_string(index=False))
        print("\n=== Top-5 Flagged Customer Spot Check vs Raw Transactions ===")
        print(spot_check_df.to_string(index=False))

        if not failed_checks.empty:
            raise RuntimeError(
                f"Reconciliation failed for {len(failed_checks)} check(s): "
                f"{failed_checks['check_name'].tolist()}"
            )
        if (spot_check_df["status"] != "PASS").any():
            raise RuntimeError("Top-5 customer spot check against raw.transactions failed!")

        return summary
    finally:
        con.close()


def main() -> None:
    run_analysis()


if __name__ == "__main__":
    main()
