# Lender Customer Retention Pipeline

An end-to-end analytics engineering portfolio project that identifies **which bank customers are likely to leave, why, and what the bank should do about it**—built with Python, pandas, DuckDB, dbt, SQL, Apache Airflow (DAG), Streamlit, and pytest.

> **Synthetic Data Disclaimer:** All customers, accounts, transactions, behavioral patterns (`healthy_loyal`, `quiet_disengagement`, `rate_shopper`, `fee_friction`, `payment_stress`), and data quality defects (duplicates, nulls, bad dates, orphan keys, negative amounts, formatting noise) are **100% synthetic**, generated deterministically with fixed seed `42`. No real customer or bank data is used.

---

## Business Problem

Retail banks and lenders often discover customer attrition *after* deposits leave or loans refinance elsewhere. This pipeline turns raw, messy core-banking extracts into:
1. A clean, audited DuckDB warehouse with full quarantine traceability.
2. Explainable customer-level risk scores and primary drivers (`Payment Stress`, `Fee Friction`, `Quiet Disengagement`, `Rate / Refinance Risk`).
3. A prioritized outreach queue and plain-language bank manager brief with an A/B holdout measurement plan.

---

## Architecture

```mermaid
flowchart LR
    A["generate_data.py<br/>(Synthetic CSVs, seed=42)"] --> B["clean_data.py<br/>(pandas + audit log<br/>+ quarantine CSVs)"]
    B --> C["load_warehouse.py<br/>(DuckDB: raw_source & raw)"]
    C --> D["dbt run<br/>(staging → intermediate → marts)"]
    D --> E["dbt test<br/>(61 schema & singular tests)"]
    E --> F["run_analysis.py<br/>(SQL segmentation &<br/>12 reconciliation checks)"]
    F --> G["dashboard/app.py<br/>(Streamlit + Plotly)"]
    F --> H["docs/manager_summary.md<br/>(Executive brief & A/B plan)"]
    DAG["dags/retention_pipeline_dag.py<br/>(Airflow orchestration)"] -. orchestrates .-> A
```

---

## Repository Structure

```text
lender-customer-retention-pipeline/
├── config.py                        # Shared paths, fixed seed (42), snapshot date (2026-06-30)
├── requirements.txt                 # Verified Python dependencies
├── .gitignore
├── src/
│   ├── generate_data.py             # Synthetic raw data + intentional defects
│   ├── clean_data.py                # pandas cleaning, quarantine, log + JSON audit report
│   ├── load_warehouse.py            # Loads raw_source, raw, and audit metadata into DuckDB
│   ├── run_analysis.py              # Runs SQL segmentation, reconciliation & top-5 spot check
│   └── run_pipeline.py              # One-command end-to-end runner
├── dbt_project/
│   ├── dbt_project.yml
│   ├── profiles.yml                 # DuckDB profile using RETENTION_DUCKDB_PATH env var
│   ├── models/
│   │   ├── staging/                 # stg_customers, stg_accounts, stg_transactions (+ _sources/_staging.yml)
│   │   ├── intermediate/            # int_customer_monthly_activity (CTEs + window functions)
│   │   └── marts/                   # dim_customers, fct_account_activity, mart_customer_churn_risk
│   └── tests/
│       └── assert_valid_risk_scores.sql
├── sql/
│   ├── segment_at_risk_customers.sql
│   └── reconcile_with_source.sql
├── dags/
│   └── retention_pipeline_dag.py    # Airflow DAG (generate → clean → load → dbt run → dbt test → analyze)
├── dashboard/
│   └── app.py                       # Interactive Streamlit dashboard
├── docs/
│   ├── manager_summary.md           # One-page plain-language brief + A/B measurement plan
│   └── demo_script.md               # 3-minute walkthrough script
├── tests/                           # pytest suite (generator, cleaner, warehouse/SQL, Airflow DAG AST)
├── EXPLAINED.md                     # Simple file-by-file guide + 15 interview Q&As
├── data/                            # Generated raw/cleaned CSVs & logs (gitignored)
├── warehouse/                       # Generated retention.duckdb (gitignored)
└── outputs/                         # Generated analysis CSVs & JSON summary (gitignored)
```

---

## Setup & Quick Start

Requires Python 3.11+ (tested and verified on **Python 3.13.17** on Windows).

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the entire pipeline end to end
python src/run_pipeline.py

# 4. Run the test suite
pytest -v

# 5. Launch the Streamlit dashboard
streamlit run dashboard/app.py
```

*(On macOS/Linux, activate with `source .venv/bin/activate`.)*

---

## Verified Pipeline Results (Seed `42`, Snapshot `2026-06-30`)

Every number below comes directly from executing `python src/run_pipeline.py`.

### 1. Data Cleaning & Quarantine Summary

| Table | Raw Rows | Dropped Duplicates | Quarantined | Clean Rows |
|---|---:|---:|---:|---:|
| `customers` | 2,040 | 40 | 0 | 2,000 |
| `accounts` | 5,235 | 40 | 10 | 5,185 |
| `transactions` | 203,210 | 250 | 666 | 202,294 |

Notable logged defects resolved:
- **Duplicates:** 25 exact + 15 whitespace/case customer duplicates, 40 account duplicates, 250 transaction duplicates.
- **Quarantined unrecoverable rows:** 10 accounts with orphan `customer_id`; 666 transactions (510 orphan `account_id` including cascading child transactions of those 10 quarantined accounts, 45 null amounts, 35 negative amounts, 30 unparseable dates, 20 future dates, 14 implausibly old dates, 12 missing IDs).
- **Standardized / flagged in place:** mixed-format dates (`20` customers, `25` accounts, `60` transactions), invalid customer/account dates set null and flagged, `35` missing account balances imputed with `account_type` median and flagged, `14` out-of-range APRs set null and flagged, descriptive nulls imputed to `'Unknown'` (or kept null & flagged for `45` missing emails).

### 2. Quality & Reconciliation Checks

- **dbt models built:** `7 / 7 PASS` (4 views, 3 tables) in ~1.6s (`dbt-core 1.12.8`, `dbt-duckdb 1.12.0`).
- **dbt data tests:** `61 / 61 PASS` (`unique`, `not_null`, `relationships`, `accepted_values`, and singular test `assert_valid_risk_scores`).
- **SQL reconciliation (`sql/reconcile_with_source.sql`):** `12 / 12 PASS` with `0.0` drift (including `2,000` customers, `5,185` accounts, `202,294` transactions, `\$136,360,882.90` total balance, `\$129,809.93` 12-month posted fees, `2,487` Q2 fees, `121` Q2 failed loan payments).
- **Top-5 flagged customer spot check vs. `raw.transactions`:** `5 / 5 PASS`.

### 3. Customer Risk Segmentation

| Risk Segment | Customers | Share | Avg Risk Score | Total Deposits | Total Lending | Est. Balance at Risk | 90d Fees | Avg Activity Change (Q2 vs Q1) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Critical** | 805 | 40.25% | 80.1 | \$8,299,937.03 | \$40,834,486.85 | \$38,190,042.45 | \$51,338.60 | -24.6% |
| **High** | 145 | 7.25% | 61.4 | \$1,769,424.22 | \$17,887,461.42 | \$17,911,849.54 | \$12,649.02 | +7.6% |
| **Medium** | 82 | 4.10% | 40.3 | \$265,700.93 | \$965,347.42 | \$99,518.66 | \$4,511.12 | +12.9% |
| **Low** | 968 | 48.40% | 2.9 | \$35,669,674.20 | \$30,668,850.83 | \$0.00 | \$1,210.79 | +1.4% |

### 4. Critical + High Risk by Primary Driver (950 Customers, \$56.10M at Risk)

| Primary Risk Driver | Critical | High | Total | Est. Balance at Risk |
|---|---:|---:|---:|---:|
| **Rate / Refinance Risk** | 227 | 49 | 276 | \$41,987,233.71 |
| **Fee Friction** | 219 | 53 | 272 | \$5,822,551.27 |
| **Quiet Disengagement** | 311 | 9 | 320 | \$5,430,032.95 |
| **Payment Stress** | 48 | 34 | 82 | \$2,862,074.06 |

---

## Limitations & What Was Not Run

- **Synthetic data & elevated risk share:** 47.5% of customers fall into Critical/High because the generator intentionally injects ~52% stressed/at-risk archetypes to exercise all retention plays. Real retail bank quarterly churn is typically much lower (2–10%).
- **Rule-based scoring (not trained ML):** Risk scores are transparent, interpretable heuristics built from observable banking signals rather than a supervised model trained on historical closed-account labels.
- **What could not be executed natively in this environment:**
  - **Apache Airflow scheduler:** Airflow is not officially supported on native Windows, so `dags/retention_pipeline_dag.py` is validated statically via AST/structural unit tests in `tests/test_airflow_dag.py` rather than executed in a live Airflow server. Run it inside Linux, WSL2, or Docker.
  - **Live Streamlit browser rendering:** App import/syntax was checked via pytest/compile; interactive UI testing should be done locally with `streamlit run dashboard/app.py`.
- **Single-node warehouse:** DuckDB is ideal for fast local analytics and portfolios, but production banks with concurrent writers would swap the adapter target to Snowflake, BigQuery, or Databricks.

---

## Next Steps for Production

1. Replace heuristic weights with a calibrated survival/churn model trained on verified historical closures and payoffs.
2. Execute the Airflow DAG inside Docker/Linux with alerting (Slack/PagerDuty) on `dbt test` or reconciliation failures.
3. Run the 80/20 randomized holdout test described in [docs/manager_summary.md](docs/manager_summary.md) to measure true incremental retention lift.
