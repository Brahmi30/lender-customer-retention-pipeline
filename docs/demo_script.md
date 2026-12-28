# 3-Minute Portfolio Demo Script

**Project:** Lender Customer Retention Pipeline  
**Audience:** Hiring manager, analytics engineering lead, or stakeholder  
**Goal:** Show end-to-end rigor (messy data → DuckDB → dbt → SQL reconciliation → executive decision-making) in 3 minutes.

---

## [0:00 – 0:25] The Problem & Synthetic Data Disclaimer
> "Retail banks lose both deposits and high-value loans when they only react *after* a customer closes an account. I built the **Lender Customer Retention Pipeline** to detect which customers are likely to leave, *why*, and what the bank should do next. All data is **100% synthetic** with a fixed seed (`42`) and intentionally injected defects and risk archetypes, so everything is reproducible and transparent."

## [0:25 – 1:05] Raw Data Defects → Pandas Cleaning & DuckDB Load
- Show `data/cleaned/cleaning.log` or run `python src/run_pipeline.py` (pre-run live output works best if time is tight).
> "We start with 2,040 raw customers, 5,235 accounts, and 203,210 transactions containing duplicates, nulls, unparseable and future dates, orphan keys, and negative amounts. Our pandas cleaner handles each issue explicitly—dropping 330 duplicate rows total across tables, quarantining 10 orphan accounts and 666 unrecoverable transactions (including cascading children of those orphan accounts), and logging every single rule and row count to both a log file and a DuckDB audit table."

## [1:05 – 1:50] dbt Layered Warehouse & Testing
- Open `dbt_project/models/intermediate/int_customer_monthly_activity.sql` and `mart_customer_churn_risk.sql`.
> "Next, dbt builds three clean layers in DuckDB: **staging views** standardize types and 90-day windows, an **intermediate model** uses CTEs and window functions (`LAG`, rolling 3-month averages, cumulative fees) on a full customer-by-month spine, and **marts** score four interpretable risk drivers—Payment Stress, Fee Friction, Quiet Disengagement, and Rate / Refinance Risk—without any hidden labels. All **7 models build in under 2 seconds**, and **61 dbt tests pass** covering `unique`, `not_null`, `relationships`, `accepted_values`, plus a singular score-consistency test."

## [1:50 – 2:20] Reconciliation & Actionable Findings
- Show `outputs/reconciliation_report.csv` and `docs/manager_summary.md`.
> "Before trusting any chart, `sql/reconcile_with_source.sql` verifies 12 checks—row counts, \$136.4M total balances, \$129.8K posted fees, 90-day failed payments—directly against raw and cleaned tables. All **12/12 pass with zero drift**, plus a top-5 customer spot check passes 5/5. The business headline: 950 synthetic customers are flagged Critical/High representing **\$56.1M** at risk, and **74.8% (\$42.0M)** comes from just **276 Prime/Super-Prime borrowers** holding above-market loans."

## [2:20 – 2:50] Streamlit Dashboard & Measurement Plan
- Switch to `streamlit run dashboard/app.py`. Filter by `Rate / Refinance Risk` or `Fee Friction`, open **Customer Drill-Down**, and flash **Data Quality & Reconciliation**.
> "A manager can filter the portfolio, download the prioritized outreach queue, inspect any customer's 12-month activity trend, and audit data quality in one place. To prove ROI in production, `docs/manager_summary.md` lays out an **80/20 randomized holdout test** measuring 90-day net retained balance and incremental ROI against a control group."

## [2:50 – 3:00] Close & Honest Limitations
> "One caveat I highlight up front: the rules are interpretable heuristics on synthetic archetypes—in production, the next step would be calibrating against real historical churn labels and running Airflow on Linux/Docker, since Airflow isn't run natively on Windows."
