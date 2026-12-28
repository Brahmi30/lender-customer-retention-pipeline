"""Run the full Lender Customer Retention Pipeline end to end.

Steps:
  1. Generate synthetic raw banking CSVs (fixed seed)
  2. Clean CSVs with pandas and write audit log/report
  3. Load raw_source + raw tables into DuckDB
  4. Run dbt models (staging -> intermediate -> marts)
  5. Run dbt tests (unique, not_null, relationships, accepted_values, singular)
  6. Run SQL customer segmentation & source-to-mart reconciliation
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from src.clean_data import run_cleaning
from src.generate_data import main as run_generate
from src.load_warehouse import load_warehouse
from src.run_analysis import run_analysis


def _run_dbt_command(subcommand: str) -> None:
    dbt_exe = Path(sys.executable).parent / ("dbt.exe" if sys.platform == "win32" else "dbt")
    if dbt_exe.exists():
        cmd = [str(dbt_exe), subcommand, "--profiles-dir", str(config.DBT_DIR), "--project-dir", str(config.DBT_DIR)]
    else:
        cmd = ["dbt", subcommand, "--profiles-dir", str(config.DBT_DIR), "--project-dir", str(config.DBT_DIR)]

    env = os.environ.copy()
    env["RETENTION_DUCKDB_PATH"] = str(config.DUCKDB_PATH)
    print(f"\n>>> Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(config.DBT_DIR), env=env, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"dbt {subcommand} failed with exit code {result.returncode}")


def main() -> None:
    print("=== Step 1/6: Generate synthetic raw data ===")
    run_generate()

    print("\n=== Step 2/6: Clean data with pandas & log issues ===")
    run_cleaning()

    print("\n=== Step 3/6: Load DuckDB warehouse ===")
    counts = load_warehouse()
    for k, v in counts.items():
        print(f"  {k:<26} {v:>10,} rows")

    print("\n=== Step 4/6: dbt run ===")
    _run_dbt_command("run")

    print("\n=== Step 5/6: dbt test ===")
    _run_dbt_command("test")

    print("\n=== Step 6/6: SQL segmentation & reconciliation ===")
    run_analysis()

    print("\nPipeline completed successfully!")


if __name__ == "__main__":
    main()
