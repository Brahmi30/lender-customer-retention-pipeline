"""Load raw, cleaned, quarantined, and audit tables into DuckDB warehouse.

Schemas created in warehouse/retention.duckdb:
  - raw_source : untouched raw CSVs loaded as VARCHAR for pure-SQL reconciliation
  - raw        : cleaned tables + cleaning_audit_log + quarantine counts
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import duckdb
import pandas as pd

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


def load_warehouse(db_path: Path = config.DUCKDB_PATH) -> Dict[str, int]:
    """Create/refresh DuckDB raw_source and raw schemas from CSV & audit JSON."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))

    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw_source;")
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")

        # 1. Load untouched raw CSVs as all_varchar for reconciliation checks
        raw_files = {
            "customers": config.RAW_DIR / "customers.csv",
            "accounts": config.RAW_DIR / "accounts.csv",
            "transactions": config.RAW_DIR / "transactions.csv",
        }
        for table, csv_path in raw_files.items():
            path_sql = str(csv_path.resolve()).replace("\\", "/")
            con.execute(
                f"""
                CREATE OR REPLACE TABLE raw_source.{table} AS
                SELECT * FROM read_csv_auto('{path_sql}', all_varchar = true, header = true);
                """
            )

        # 2. Load cleaned CSVs with explicit typed schemas into raw.*
        clean_cust = pd.read_csv(config.CLEANED_DIR / "customers_clean.csv")
        clean_cust["join_date"] = pd.to_datetime(clean_cust["join_date"], errors="coerce").dt.date

        clean_acct = pd.read_csv(config.CLEANED_DIR / "accounts_clean.csv")
        clean_acct["opened_date"] = pd.to_datetime(clean_acct["opened_date"], errors="coerce").dt.date

        clean_txn = pd.read_csv(config.CLEANED_DIR / "transactions_clean.csv")
        clean_txn["transaction_date"] = pd.to_datetime(
            clean_txn["transaction_date"], errors="coerce"
        ).dt.date

        con.register("df_customers", clean_cust)
        con.execute("CREATE OR REPLACE TABLE raw.customers AS SELECT * FROM df_customers;")

        con.register("df_accounts", clean_acct)
        con.execute("CREATE OR REPLACE TABLE raw.accounts AS SELECT * FROM df_accounts;")

        con.register("df_transactions", clean_txn)
        con.execute("CREATE OR REPLACE TABLE raw.transactions AS SELECT * FROM df_transactions;")

        # 3. Load cleaning audit log and row summary metadata
        report = json.loads(config.CLEANING_REPORT_PATH.read_text(encoding="utf-8"))
        audit_df = pd.DataFrame(report["audit_entries"])
        audit_df["run_timestamp_utc"] = report["run_timestamp_utc"]
        con.register("df_audit", audit_df)
        con.execute("CREATE OR REPLACE TABLE raw.cleaning_audit_log AS SELECT * FROM df_audit;")

        summary_rows = []
        for tbl, stats in report["row_summary"].items():
            summary_rows.append({"table_name": tbl, **stats})
        summary_df = pd.DataFrame(summary_rows)
        con.register("df_summary", summary_df)
        con.execute("CREATE OR REPLACE TABLE raw.cleaning_row_summary AS SELECT * FROM df_summary;")

        counts = {}
        for tbl in ["customers", "accounts", "transactions"]:
            counts[f"raw_source.{tbl}"] = con.execute(
                f"SELECT COUNT(*) FROM raw_source.{tbl}"
            ).fetchone()[0]
            counts[f"raw.{tbl}"] = con.execute(f"SELECT COUNT(*) FROM raw.{tbl}").fetchone()[0]
        counts["raw.cleaning_audit_log"] = con.execute(
            "SELECT COUNT(*) FROM raw.cleaning_audit_log"
        ).fetchone()[0]
        return counts
    finally:
        con.close()


def main() -> None:
    counts = load_warehouse()
    print(f"Loaded DuckDB warehouse at {config.DUCKDB_PATH}")
    for name, cnt in counts.items():
        print(f"  {name:<26} {cnt:>10,} rows")


if __name__ == "__main__":
    main()
