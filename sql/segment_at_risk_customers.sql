-- Standalone SQL analysis: Segment at-risk bank customers, drivers, and priority queue.
-- Query target: main_marts.mart_customer_churn_risk (materialized by dbt).

-- 1. Portfolio summary by risk segment
SELECT
    risk_segment,
    COUNT(*) AS customer_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct_of_customers,
    ROUND(AVG(churn_risk_score), 1) AS avg_risk_score,
    ROUND(SUM(deposit_balance), 2) AS total_deposit_balance,
    ROUND(SUM(total_lending_balance), 2) AS total_lending_balance,
    ROUND(SUM(estimated_balance_at_risk), 2) AS total_balance_at_risk,
    ROUND(SUM(total_fees_90d), 2) AS total_fees_90d,
    ROUND(AVG(activity_change_pct), 1) AS avg_activity_change_pct
FROM main_marts.mart_customer_churn_risk
GROUP BY 1
ORDER BY
    CASE risk_segment
        WHEN 'Critical' THEN 1
        WHEN 'High' THEN 2
        WHEN 'Medium' THEN 3
        ELSE 4
    END;

-- 2. At-risk customers (Critical + High) by primary driver and recommended action
SELECT
    primary_risk_driver,
    risk_segment,
    COUNT(*) AS customer_count,
    ROUND(SUM(estimated_balance_at_risk), 2) AS balance_at_risk,
    ROUND(AVG(churn_risk_score), 1) AS avg_risk_score,
    ROUND(AVG(total_fees_90d), 2) AS avg_fees_90d,
    ROUND(AVG(activity_change_pct), 1) AS avg_activity_change_pct,
    ROUND(AVG(failed_loan_payments_90d), 2) AS avg_failed_payments_90d,
    MIN(recommended_action) AS sample_recommended_action
FROM main_marts.mart_customer_churn_risk
WHERE risk_segment IN ('Critical', 'High')
GROUP BY 1, 2
ORDER BY balance_at_risk DESC;

-- 3. Regional risk exposure
SELECT
    region,
    COUNT(*) AS total_customers,
    SUM(CASE WHEN risk_segment IN ('Critical', 'High') THEN 1 ELSE 0 END) AS high_critical_customers,
    ROUND(
        SUM(CASE WHEN risk_segment IN ('Critical', 'High') THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
        2
    ) AS high_critical_rate_pct,
    ROUND(SUM(estimated_balance_at_risk), 2) AS total_balance_at_risk
FROM main_marts.mart_customer_churn_risk
GROUP BY 1
ORDER BY total_balance_at_risk DESC;

-- 4. Priority outreach queue: top 20 Critical/High customers by balance at risk
SELECT
    customer_id,
    full_name,
    region,
    credit_score_band,
    risk_segment,
    churn_risk_score,
    primary_risk_driver,
    deposit_balance,
    total_lending_balance,
    estimated_balance_at_risk,
    total_fees_90d,
    failed_loan_payments_90d,
    activity_change_pct,
    recommended_action
FROM main_marts.mart_customer_churn_risk
WHERE risk_segment IN ('Critical', 'High')
ORDER BY estimated_balance_at_risk DESC, churn_risk_score DESC
LIMIT 20;
