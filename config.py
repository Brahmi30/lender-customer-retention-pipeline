"""Central configuration for the Lender Customer Retention Pipeline."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLEANED_DIR = DATA_DIR / "cleaned"
WAREHOUSE_DIR = BASE_DIR / "warehouse"
OUTPUTS_DIR = BASE_DIR / "outputs"
DBT_DIR = BASE_DIR / "dbt_project"
SQL_DIR = BASE_DIR / "sql"

DUCKDB_PATH = WAREHOUSE_DIR / "retention.duckdb"
CLEANING_LOG_PATH = CLEANED_DIR / "cleaning.log"
CLEANING_REPORT_PATH = CLEANED_DIR / "cleaning_report.json"
GENERATION_META_PATH = RAW_DIR / "generation_metadata.json"

# Fixed random seed for reproducible synthetic data generation
RANDOM_SEED = 42
NUM_CUSTOMERS = 2000

# Observation window (12 full months ending 2026-06-30)
HISTORY_START_DATE = "2025-07-01"
SNAPSHOT_DATE = "2026-06-30"
MIN_VALID_JOIN_DATE = "1990-01-01"
MIN_VALID_TXN_DATE = "2024-01-01"
