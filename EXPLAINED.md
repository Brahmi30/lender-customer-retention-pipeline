# EXPLAINED.md — Plain-English Guide & Interview Prep

This document explains every file in the **Lender Customer Retention Pipeline** in simple language, followed by **15 interview questions with strong, concrete answers** based strictly on what was built and executed here.

---

## Part 1: Every File Explained Simply

### Top-Level Files
- **`config.py`**: The single control panel for the project. Stores folder paths, the fixed random seed (`42`), the number of synthetic customers (`2,000`), and the snapshot date (`2026-06-30`). Changing a path or date here updates the whole pipeline.
- **`requirements.txt`**: The exact list of Python packages (and verified versions) needed to run the pipeline from scratch. Apache Airflow is listed as an optional comment because it runs on Linux/Docker, not native Windows.
- **`.gitignore`**: Tells Git which generated or temporary files NOT to push to GitHub (virtual environments, raw/cleaned CSVs, DuckDB database file, dbt `target/`, logs, and pytest cache) so the repository stays clean and small.
- **`README.md`**: The front page of the GitHub repo—problem statement, synthetic data disclaimer, architecture diagram, setup steps, verified numbers, limitations, and next steps.
- **`EXPLAINED.md`**: This guide!

### `src/` (Python Pipeline Code)
- **`src/__init__.py`**: Marks `src/` as a Python package so modules can import each other cleanly.
- **`src/generate_data.py`**: Builds realistic, 100% synthetic bank customers, accounts, and 12 months of transactions with fixed seed `42`, modeling 5 built-in archetypes (Healthy Loyal, Quiet Disengagement, Rate/Refinance Risk, Fee Friction, Payment Stress). Then it *deliberately* injects messy data defects—duplicates, nulls, mixed/bad/future/old dates, casing/whitespace noise, orphan IDs, negative amounts, and extreme APRs—and records metadata in `data/raw/generation_metadata.json`. Hidden archetype labels are NOT exported into `customers.csv`.
- **`src/clean_data.py`**: Reads the messy raw CSVs using `pandas` and fixes every defect transparently. Bad rows that cannot be safely repaired (orphan keys, missing IDs, null/negative money amounts, invalid transaction dates) are moved to `quarantine_*.csv` instead of silently disappearing. Every single rule and exact row count is logged to `data/cleaned/cleaning.log` and `data/cleaned/cleaning_report.json`.
- **`src/load_warehouse.py`**: Creates/refreshes the DuckDB warehouse (`warehouse/retention.duckdb`). It loads untouched raw CSVs as strings into `raw_source.*` (so SQL can reconcile back to source), typed cleaned tables into `raw.*`, plus the pandas cleaning audit tables.
- **`src/run_analysis.py`**: Runs the standalone SQL segmentation queries and the 12-check reconciliation script against DuckDB, performs a top-5 flagged customer spot check directly against `raw.transactions`, saves CSV/JSON outputs into `outputs/`, and raises an error if *any* check fails.
- **`src/run_pipeline.py`**: One-command runner executing all 6 stages in order: generate → clean → load DuckDB → `dbt run` → `dbt test` → SQL analysis & reconciliation. Sets `RETENTION_DUCKDB_PATH` so dbt always connects to the right DuckDB file regardless of working directory.

### `dbt_project/` (SQL Transformations & Quality Tests)
- **`dbt_project.yml`**: Tells dbt where models and tests live, sets the `snapshot_date` variable (`2026-06-30`), and configures layer materializations (`staging` and `intermediate` as views, `marts` as tables).
- **`profiles.yml`**: Connection settings pointing dbt at DuckDB via `env_var('RETENTION_DUCKDB_PATH', '../warehouse/retention.duckdb')`.
- **`models/staging/_sources.yml`**: Declares the `raw` DuckDB source tables and tests their primary/foreign keys (`unique`, `not_null`, `relationships`).
- **`models/staging/stg_customers.sql`**: Cleans types, computes `tenure_months`, and groups customers into readable tenure bands.
- **`models/staging/stg_accounts.sql`**: Categorizes accounts into `Deposit`, `Term Loan`, or `Revolving Credit`, computes credit utilization, and flags term loans priced above synthetic market benchmarks (`is_high_apr_refi_candidate`).
- **`models/staging/stg_transactions.sql`**: Tags non-overlapping Q2 (`2026-04-01`–`2026-06-30`) vs Q1 (`2026-01-01`–`2026-03-31`) windows and creates clean boolean flags for fees, late fees, overdrafts, failed loan payments, and dispute refunds.
- **`models/staging/_staging.yml`**: Schema tests (`unique`, `not_null`, `relationships`, `accepted_values`) on all three staging views.
- **`models/intermediate/int_customer_monthly_activity.sql`**: Builds a complete customer × month grid (spine) so quiet months show `0` instead of disappearing, then uses CTEs and window functions (`LAG`, rolling 3-month averages, cumulative fees, recency rank).
- **`models/intermediate/_intermediate.yml`**: Tests uniqueness of the surrogate key `customer_month_sk` and referential integrity to `stg_customers`.
- **`models/marts/dim_customers.sql`**: One row per customer enriched with portfolio totals (deposit balance, term loans, card balance, autopay share, refi-eligible loan balance).
- **`models/marts/fct_account_activity.sql`**: One row per account with 12-month/90-day transaction & fee aggregates plus `PERCENT_RANK()` balance percentile within each account type.
- **`models/marts/mart_customer_churn_risk.sql`**: The main decision table! Combines `dim_customers`, `stg_transactions`, and `int_customer_monthly_activity` using CTEs, joins, and window functions (`PERCENT_RANK`, `NTILE(4)`, `ROW_NUMBER`). Computes 4 interpretable component scores (0–100), composite `churn_risk_score`, `risk_segment`, `primary_risk_driver`, `estimated_balance_at_risk`, and a specific `recommended_action`.
- **`models/marts/_marts.yml`**: Schema tests verifying uniqueness, non-nulls, foreign keys, and accepted segment/driver values.
- **`tests/assert_valid_risk_scores.sql`**: Singular dbt test that fails if any score falls outside `[0, 100]` or if a segment label disagrees with the score thresholds.

### `sql/` (Standalone Analytical & Audit SQL)
- **`sql/segment_at_risk_customers.sql`**: Four ready-to-run queries: segment overview, Critical/High driver breakdown, regional exposure, and top 20 outreach priority queue.
- **`sql/reconcile_with_source.sql`**: Twelve automated reconciliation checks comparing `raw_source`, `raw`, `staging`, `dim_customers`, `fct_account_activity`, and `mart_customer_churn_risk`.

### `dags/` (Orchestration)
- **`dags/retention_pipeline_dag.py`**: Defines an Apache Airflow DAG scheduled `@weekly` with retries and task order `generate_synthetic_data >> clean_raw_data >> load_duckdb_warehouse >> dbt_run >> dbt_test >> run_sql_analysis`.

### `dashboard/` & `docs/`
- **`dashboard/app.py`**: Four-tab interactive Streamlit + Plotly web app (Portfolio Overview, Action Queue with CSV export, Customer Drill-Down with monthly activity charts, Data Quality & Reconciliation Audit).
- **`docs/manager_summary.md`**: One-page plain-English brief for a bank manager explaining the findings, recommended plays, and an 80/20 randomized holdout plan to measure if actions worked.
- **`docs/demo_script.md`**: Timestamped 3-minute walkthrough script for interviews or portfolio demos.

### `tests/` (Automated Checks)
- **`tests/conftest.py`**: Adds project root to `sys.path` so pytest can import `config` and `src`.
- **`tests/test_generate_data.py`**: Verifies fixed-seed reproducibility, no hidden-label leakage, and defect injection.
- **`tests/test_clean_data.py`**: Verifies duplicates/orphans/nulls/bad dates are cleaned or quarantined and logged.
- **`tests/test_warehouse_and_analysis.py`**: Integration test checking DuckDB reconciliation checks (`12/12 PASS`), score bounds, segment coverage, and audit table population.
- **`tests/test_airflow_dag.py`**: Static AST validation of Airflow DAG syntax, required task IDs, and `>>` dependencies (plus runtime import check if Airflow is installed).

---

## Part 2: 15 Interview Questions & Strong Answers

### 1. Why did you use synthetic data, and how did you avoid cheating in your risk scoring?
Using synthetic data lets me share a fully reproducible banking project publicly with zero privacy risk. To avoid cheating, `generate_data.py` never writes the hidden `archetype` column into `customers.csv`. The dbt mart computes scores purely from observable banking signals—failed loan payments, fee amounts, Q2-vs-Q1 transaction drops, credit utilization, and loan APR vs. benchmark.

### 2. Why did `transactions` quarantine 510 rows for `orphan_account_id` when only 25 orphan `account_id`s were injected?
Because 10 accounts were quarantined earlier for having invalid `orphan_customer_id`s. When we validated transactions against the *cleaned* accounts dictionary, all child transactions belonging to those 10 quarantined accounts cascaded into quarantine too. That preserves strict referential integrity so downstream dbt `relationships` tests pass cleanly.

### 3. Why quarantine bad financial rows instead of dropping them silently or imputing zeros?
In banking, silently dropping rows hides data loss and imputing `$0` or fake amounts distorts fee and balance totals. Writing unrecoverable rows (null/negative amounts, orphan keys, invalid transaction dates) to `quarantine_*.csv` with a reason code keeps the pipeline auditable and lets engineers replay or investigate upstream defects. Meanwhile, non-destructive issues like `35` missing account balances were imputed with the `account_type` median *and* explicitly flagged with `is_balance_imputed = true`.

### 4. What is the difference between `raw_source` and `raw` in DuckDB?
`raw_source.*` stores the untouched CSV files loaded with `all_varchar=true` so we can audit the exact input inside SQL without type errors. `raw.*` stores the typed, cleaned, deduplicated tables produced by pandas. Having both enables end-to-end SQL reconciliation from untouched source through final marts.

### 5. Why use dbt views for staging/intermediate and tables for marts?
Views are lightweight, avoid duplicating storage, and always reflect the latest `raw` data during development. Materializing `dim_customers`, `fct_account_activity`, and `mart_customer_churn_risk` as physical tables makes repeated queries from Streamlit and analysts fast without recomputing joins and window functions on every click.

### 6. Why did you build a complete customer × month spine in `int_customer_monthly_activity.sql`?
If a customer makes zero transactions in a month, a simple `GROUP BY` omits that month. That breaks `LAG()` and rolling 3-month averages because "previous row" wouldn't actually be the previous month! Cross-joining all customers with distinct calendar months and left-joining monthly aggregates guarantees true zero-filled time series.

### 7. Which window functions did you use and why?
- `LAG()` to compare a customer's monthly transaction count against the prior month.
- `AVG() OVER (... ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)` for 3-month rolling transaction and inflow averages.
- `SUM() OVER (... UNBOUNDED PRECEDING AND CURRENT ROW)` for cumulative 12-month fees.
- `ROW_NUMBER()` to rank the latest month (`recency_month_rank = 1`) and rank highest-risk customers inside each region.
- `PERCENT_RANK()` and `NTILE(4)` to place customers into portfolio risk percentiles and quartiles.

### 8. How does your composite `churn_risk_score` avoid washing out acute risk signals?
If you simply averaged four unrelated driver scores, a customer with `payment_stress_score = 90` and three zeros would only score `22.5` (Low Risk!). Instead, the formula weights the **strongest active driver** (`0.85 * GREATEST(...)`) plus a smaller contribution (`0.12 * sum of remaining drivers`) plus `+4` if the customer holds only one product family, capped at `100`.

### 9. What surprised you in the results?
Even though `Quiet Disengagement` had the most flagged customers (`320`), `Rate / Refinance Risk` (`276` customers) accounted for **\$41.99M (74.8%)** of the \$56.10M Critical+High balance at risk—because those Prime/Super-Prime borrowers hold high-balance mortgages and auto loans. Prioritizing purely by customer count would misallocate retention budget.

### 10. How did you verify that your SQL mart numbers actually match the source data?
Two layers:
1. **61 dbt tests** (`unique`, `not_null`, `relationships`, `accepted_values`, and singular `assert_valid_risk_scores`).
2. **`sql/reconcile_with_source.sql` (12 checks)** plus a **top-5 customer spot check** recalculating Q2 fee counts, fee amounts, failed loan payments, and transaction counts directly from `raw.transactions`. All 12/12 reconciliation checks and 5/5 spot checks passed with `0.0` drift.

### 11. Why did `profiles.yml` use `env_var('RETENTION_DUCKDB_PATH', ...)`?
Initially, running `dbt run` with a relative path `../warehouse/retention.duckdb` resolved relative to the shell's current working directory instead of `dbt_project/`, causing DuckDB to look in the wrong folder. Setting `cwd=dbt_project` and reading `RETENTION_DUCKDB_PATH` from the environment makes dbt portable from CLI, Python scripts, and Airflow alike.

### 12. How would a bank know whether its retention actions actually worked?
Use an **80/20 randomized holdout test** stratified by `(primary_risk_driver, risk_segment)`: 80% receive the offer, 20% serve as a control group (excluding hardship obligations for Payment Stress). Compare 90-day retention rate, net retained balance, and incremental ROI after subtracting offer/outreach costs. Without a holdout control group, you can't separate true lift from customers who would have stayed anyway.

### 13. Why is the flagged Critical+High rate 47.5% here, and is that realistic?
No—real retail bank quarterly attrition is typically 2–10%. It is 47.5% here because our synthetic generator intentionally injects ~52% stressed/at-risk archetypes so every retention driver has enough volume to demonstrate the dashboard and tests. I call this out explicitly in both the README and the manager brief.

### 14. Why didn't you run Apache Airflow directly on this machine?
Apache Airflow is designed for Linux/macOS (Docker/WSL2) and is not officially supported on native Windows. To still enforce quality, `tests/test_airflow_dag.py` validates the DAG's Python AST, required task IDs, and `>>` dependency chain—and automatically performs a real import check whenever Airflow is installed.

### 15. What would you change to take this from portfolio project to production?
1. Replace DuckDB with a multi-user cloud warehouse (Snowflake/BigQuery/Databricks) via dbt adapter swap.
2. Containerize and run the Airflow DAG in Linux/Docker with SLA alerts on dbt/reconciliation failures.
3. Replace rule-based heuristic scores with a calibrated ML model (e.g., XGBoost/logistic survival model) trained on verified historical closures and payoffs, monitored for drift.
