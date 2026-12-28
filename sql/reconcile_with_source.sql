-- Reconciliation checks verifying dbt marts match cleaned and raw source data.
-- Every row returned with status = 'FAIL' indicates drift or a pipeline bug.

WITH checks AS (
    -- 1. Customer count: raw cleaned vs dim_customers vs mart
    SELECT
        'customer_count_raw_vs_mart' AS check_name,
        CAST((SELECT COUNT(*) FROM raw.customers) AS DOUBLE) AS source_value,
        CAST((SELECT COUNT(*) FROM main_marts.mart_customer_churn_risk) AS DOUBLE) AS mart_value,
        0.0 AS tolerance
    UNION ALL
    -- 2. Unique customers in raw_source (after trimming/upper) vs raw.customers
    SELECT
        'unique_customer_ids_raw_source_vs_cleaned' AS check_name,
        CAST((SELECT COUNT(DISTINCT UPPER(TRIM(customer_id))) FROM raw_source.customers WHERE TRIM(customer_id) != '') AS DOUBLE),
        CAST((SELECT COUNT(*) FROM raw.customers) AS DOUBLE),
        0.0
    UNION ALL
    -- 3. Account count: raw cleaned vs fct_account_activity
    SELECT
        'account_count_raw_vs_fct' AS check_name,
        CAST((SELECT COUNT(*) FROM raw.accounts) AS DOUBLE),
        CAST((SELECT COUNT(*) FROM main_marts.fct_account_activity) AS DOUBLE),
        0.0
    UNION ALL
    -- 4. Transaction count: raw cleaned vs stg_transactions
    SELECT
        'txn_count_raw_vs_stg' AS check_name,
        CAST((SELECT COUNT(*) FROM raw.transactions) AS DOUBLE),
        CAST((SELECT COUNT(*) FROM main_staging.stg_transactions) AS DOUBLE),
        0.0
    UNION ALL
    -- 5. Total relationship balance: raw.accounts vs dim_customers
    SELECT
        'total_balance_raw_vs_dim' AS check_name,
        ROUND((SELECT SUM(current_balance) FROM raw.accounts), 2),
        ROUND((SELECT SUM(total_relationship_balance) FROM main_marts.dim_customers), 2),
        0.05
    UNION ALL
    -- 6. Total relationship balance: dim_customers vs mart
    SELECT
        'total_balance_dim_vs_mart' AS check_name,
        ROUND((SELECT SUM(total_relationship_balance) FROM main_marts.dim_customers), 2),
        ROUND((SELECT SUM(total_relationship_balance) FROM main_marts.mart_customer_churn_risk), 2),
        0.05
    UNION ALL
    -- 7. Total posted 12m fee amount: raw.transactions vs fct_account_activity
    SELECT
        'total_fees_12m_raw_vs_fct' AS check_name,
        ROUND((SELECT SUM(amount) FROM raw.transactions WHERE direction = 'FEE' AND status = 'Posted'), 2),
        ROUND((SELECT SUM(posted_fees_12m) FROM main_marts.fct_account_activity), 2),
        0.05
    UNION ALL
    -- 8. Total posted 12m fee amount: raw.transactions vs mart
    SELECT
        'total_fees_12m_raw_vs_mart' AS check_name,
        ROUND((SELECT SUM(amount) FROM raw.transactions WHERE direction = 'FEE' AND status = 'Posted'), 2),
        ROUND((SELECT SUM(total_fees_12m) FROM main_marts.mart_customer_churn_risk), 2),
        0.05
    UNION ALL
    -- 9. Recent 90d fee count: raw.transactions vs mart
    SELECT
        'recent_90d_fee_count_raw_vs_mart' AS check_name,
        CAST((
            SELECT COUNT(*)
            FROM raw.transactions
            WHERE direction = 'FEE'
              AND status = 'Posted'
              AND transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
        ) AS DOUBLE),
        CAST((SELECT SUM(fee_count_90d) FROM main_marts.mart_customer_churn_risk) AS DOUBLE),
        0.0
    UNION ALL
    -- 10. Recent 90d failed loan payments: raw.transactions vs mart
    SELECT
        'recent_90d_failed_loan_pmts_raw_vs_mart' AS check_name,
        CAST((
            SELECT COUNT(*)
            FROM raw.transactions
            WHERE transaction_type = 'Loan Payment'
              AND status = 'Failed'
              AND transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
        ) AS DOUBLE),
        CAST((SELECT SUM(failed_loan_payments_90d) FROM main_marts.mart_customer_churn_risk) AS DOUBLE),
        0.0
    UNION ALL
    -- 11. Zero duplicate customer_ids in mart
    SELECT
        'mart_duplicate_customer_ids' AS check_name,
        0.0,
        CAST((
            SELECT COUNT(*) - COUNT(DISTINCT customer_id)
            FROM main_marts.mart_customer_churn_risk
        ) AS DOUBLE),
        0.0
    UNION ALL
    -- 12. Spot-check sum of recent 90d transactions matches raw.transactions
    SELECT
        'recent_90d_txn_count_raw_vs_mart' AS check_name,
        CAST((
            SELECT COUNT(*)
            FROM raw.transactions
            WHERE transaction_date BETWEEN DATE '2026-04-01' AND DATE '2026-06-30'
        ) AS DOUBLE),
        CAST((SELECT SUM(txn_count_recent_90d) FROM main_marts.mart_customer_churn_risk) AS DOUBLE),
        0.0
)
SELECT
    check_name,
    source_value,
    mart_value,
    ROUND(mart_value - source_value, 4) AS diff,
    tolerance,
    CASE
        WHEN ABS(mart_value - source_value) <= tolerance THEN 'PASS'
        ELSE 'FAIL'
    END AS status
FROM checks
ORDER BY check_name;
