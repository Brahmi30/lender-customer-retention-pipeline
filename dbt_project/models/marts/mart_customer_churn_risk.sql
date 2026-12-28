-- Customer-level churn & attrition risk mart
-- Uses joins, CTEs, and window functions across dim_customers, stg_transactions,
-- and int_customer_monthly_activity. Scoring is strictly heuristic and rule-based
-- on observable synthetic banking behavior (no hidden labels used).

with dim_c as (
    select * from {{ ref('dim_customers') }}
),

txn_windows as (
    select
        customer_id,
        count(*) as txn_count_12m,
        sum(case when is_recent_90d then 1 else 0 end) as txn_count_recent_90d,
        sum(case when is_prior_90d then 1 else 0 end) as txn_count_prior_90d,
        round(sum(case when is_recent_90d and direction = 'INFLOW' and status = 'Posted' then amount else 0 end), 2) as inflow_recent_90d,
        round(sum(case when is_prior_90d and direction = 'INFLOW' and status = 'Posted' then amount else 0 end), 2) as inflow_prior_90d,
        round(sum(case when is_recent_90d and is_fee_txn then amount else 0 end), 2) as total_fees_90d,
        sum(case when is_recent_90d and is_fee_txn then 1 else 0 end) as fee_count_90d,
        round(sum(case when is_fee_txn then amount else 0 end), 2) as total_fees_12m,
        sum(case when is_recent_90d and is_overdraft_fee then 1 else 0 end) as overdraft_count_90d,
        sum(case when is_recent_90d and is_late_fee then 1 else 0 end) as late_fee_count_90d,
        sum(case when is_recent_90d and is_failed_loan_payment then 1 else 0 end) as failed_loan_payments_90d,
        sum(case when is_recent_90d and is_dispute_refund then 1 else 0 end) as dispute_refund_count_90d,
        sum(case when is_prior_90d and transaction_type = 'Transfer Out' then 1 else 0 end) as transfer_out_prior_90d,
        max(transaction_date) as last_txn_date,
        datediff('day', max(transaction_date), date '{{ var("snapshot_date") }}') as days_since_last_txn
    from {{ ref('stg_transactions') }}
    group by 1
),

latest_monthly as (
    select
        customer_id,
        rolling_3m_avg_txn_count as latest_rolling_3m_txn_avg,
        rolling_3m_avg_inflow as latest_rolling_3m_inflow,
        cumulative_fee_amount as cumulative_fee_12m
    from {{ ref('int_customer_monthly_activity') }}
    where recency_month_rank = 1
),

features as (
    select
        c.*,
        coalesce(t.txn_count_12m, 0) as txn_count_12m,
        coalesce(t.txn_count_recent_90d, 0) as txn_count_recent_90d,
        coalesce(t.txn_count_prior_90d, 0) as txn_count_prior_90d,
        case
            when coalesce(t.txn_count_prior_90d, 0) > 0
                then round(
                    (coalesce(t.txn_count_recent_90d, 0) - t.txn_count_prior_90d) * 100.0
                    / t.txn_count_prior_90d,
                    1
                )
            else 0.0
        end as activity_change_pct,
        coalesce(t.inflow_recent_90d, 0.0) as inflow_recent_90d,
        coalesce(t.inflow_prior_90d, 0.0) as inflow_prior_90d,
        case
            when coalesce(t.inflow_prior_90d, 0) > 0
                then round(
                    (coalesce(t.inflow_recent_90d, 0) - t.inflow_prior_90d) * 100.0
                    / t.inflow_prior_90d,
                    1
                )
            else 0.0
        end as inflow_change_pct,
        coalesce(t.total_fees_90d, 0.0) as total_fees_90d,
        coalesce(t.fee_count_90d, 0) as fee_count_90d,
        coalesce(t.total_fees_12m, 0.0) as total_fees_12m,
        coalesce(t.overdraft_count_90d, 0) as overdraft_count_90d,
        coalesce(t.late_fee_count_90d, 0) as late_fee_count_90d,
        coalesce(t.failed_loan_payments_90d, 0) as failed_loan_payments_90d,
        coalesce(t.dispute_refund_count_90d, 0) as dispute_refund_count_90d,
        coalesce(t.transfer_out_prior_90d, 0) as transfer_out_prior_90d,
        t.last_txn_date,
        coalesce(t.days_since_last_txn, 365) as days_since_last_txn,
        coalesce(m.latest_rolling_3m_txn_avg, 0.0) as latest_rolling_3m_txn_avg,
        coalesce(m.latest_rolling_3m_inflow, 0.0) as latest_rolling_3m_inflow
    from dim_c c
    left join txn_windows t
        on c.customer_id = t.customer_id
    left join latest_monthly m
        on c.customer_id = m.customer_id
),

component_scores as (
    select
        *,
        -- 1. Payment Stress Score (0-100)
        least(100.0, round(
            (case when failed_loan_payments_90d >= 2 then 45
                  when failed_loan_payments_90d = 1 then 30 else 0 end)
            + (case when late_fee_count_90d >= 2 then 35
                    when late_fee_count_90d = 1 then 22 else 0 end)
            + (case when coalesce(max_credit_utilization, 0) >= 0.80 then 22
                    when coalesce(max_credit_utilization, 0) >= 0.65 then 12 else 0 end)
            + (case when autopay_share < 0.35 and total_lending_balance > 0 then 10 else 0 end),
            1
        )) as payment_stress_score,

        -- 2. Fee Friction Score (0-100)
        least(100.0, round(
            (case when overdraft_count_90d >= 3 then 42
                  when overdraft_count_90d >= 1 then 24 else 0 end)
            + (case when total_fees_90d >= 120 then 32
                    when total_fees_90d >= 60 then 20
                    when total_fees_90d >= 25 then 10 else 0 end)
            + (case when dispute_refund_count_90d >= 1 then 22 else 0 end)
            + (case when preferred_channel = 'Call Center' and fee_count_90d >= 2 then 8 else 0 end),
            1
        )) as fee_friction_score,

        -- 3. Quiet Disengagement Score (0-100)
        least(100.0, round(
            (case when activity_change_pct <= -65 then 45
                  when activity_change_pct <= -45 then 32
                  when activity_change_pct <= -25 then 14 else 0 end)
            + (case when inflow_change_pct <= -60 then 28
                    when inflow_change_pct <= -35 then 16 else 0 end)
            + (case when has_dormant_account then 22 else 0 end)
            + (case when days_since_last_txn >= 45 then 18
                    when days_since_last_txn >= 25 then 9 else 0 end)
            + (case when transfer_out_prior_90d >= 2 then 10 else 0 end),
            1
        )) as disengagement_score,

        -- 4. Rate / Refinance Shopper Score (0-100)
        least(100.0, round(
            (case when has_high_apr_loan then 45 else 0 end)
            + (case when has_high_apr_loan and credit_score_band in ('Prime 670-739', 'Super-Prime 740+')
                    then 28 else 0 end)
            + (case when has_high_apr_loan and inflow_change_pct <= -15 then 12 else 0 end)
            + (case when has_high_apr_loan and min_loan_remaining_term_months between 12 and 60
                    then 10 else 0 end),
            1
        )) as rate_shopper_score
    from features
),

scored as (
    select
        *,
        greatest(
            payment_stress_score,
            fee_friction_score,
            disengagement_score,
            rate_shopper_score
        ) as max_driver_score,
        least(100.0, round(
            greatest(
                payment_stress_score,
                fee_friction_score,
                disengagement_score,
                rate_shopper_score
            ) * 0.85
            + (
                payment_stress_score
                + fee_friction_score
                + disengagement_score
                + rate_shopper_score
                - greatest(
                    payment_stress_score,
                    fee_friction_score,
                    disengagement_score,
                    rate_shopper_score
                )
            ) * 0.12
            + (case when distinct_product_families = 1 then 4 else 0 end),
            1
        )) as churn_risk_score
    from component_scores
),

segmented as (
    select
        *,
        case
            when churn_risk_score >= 70 then 'Critical'
            when churn_risk_score >= 50 then 'High'
            when churn_risk_score >= 28 then 'Medium'
            else 'Low'
        end as risk_segment,
        case
            when churn_risk_score < 28 then 'Low Risk / Healthy'
            when payment_stress_score = max_driver_score then 'Payment Stress'
            when fee_friction_score = max_driver_score then 'Fee Friction'
            when disengagement_score = max_driver_score then 'Quiet Disengagement'
            else 'Rate / Refinance Risk'
        end as primary_risk_driver,
        -- Estimate balance exposed to runoff / refinance
        round(
            case
                when churn_risk_score >= 50
                     and rate_shopper_score = max_driver_score
                     and has_high_apr_loan
                    then deposit_balance + refi_eligible_loan_balance
                when churn_risk_score >= 50
                    then deposit_balance + total_lending_balance * 0.50
                when churn_risk_score >= 28
                    then deposit_balance * 0.35 + refi_eligible_loan_balance * 0.25
                else 0.0
            end,
            2
        ) as estimated_balance_at_risk
    from scored
),

final as (
    select
        customer_id,
        full_name,
        email,
        region,
        age_band,
        credit_score_band,
        income_band,
        tenure_months,
        tenure_band,
        preferred_channel,
        total_accounts,
        distinct_product_families,
        deposit_balance,
        term_loan_balance,
        card_balance,
        total_lending_balance,
        total_relationship_balance,
        refi_eligible_loan_balance,
        max_high_apr_loan_rate,
        has_dormant_account,
        has_high_apr_loan,
        max_credit_utilization,
        min_loan_remaining_term_months,
        autopay_share,
        txn_count_12m,
        txn_count_recent_90d,
        txn_count_prior_90d,
        activity_change_pct,
        inflow_recent_90d,
        inflow_prior_90d,
        inflow_change_pct,
        total_fees_90d,
        fee_count_90d,
        total_fees_12m,
        overdraft_count_90d,
        late_fee_count_90d,
        failed_loan_payments_90d,
        dispute_refund_count_90d,
        last_txn_date,
        days_since_last_txn,
        latest_rolling_3m_txn_avg,
        latest_rolling_3m_inflow,
        payment_stress_score,
        fee_friction_score,
        disengagement_score,
        rate_shopper_score,
        churn_risk_score,
        risk_segment,
        primary_risk_driver,
        estimated_balance_at_risk,
        case
            when risk_segment = 'Low' then 'Maintain standard digital engagement & periodic rewards'
            when primary_risk_driver = 'Payment Stress' and risk_segment = 'Critical'
                then 'Immediate outreach: hardship/payment-plan option, autopay setup & fee pause'
            when primary_risk_driver = 'Payment Stress'
                then 'Proactive payment reminder, due-date shift & autopay enrollment incentive'
            when primary_risk_driver = 'Fee Friction' and risk_segment in ('Critical', 'High')
                then 'Proactive fee-waiver goodwill credit + move to low-fee tier / balance alerts'
            when primary_risk_driver = 'Fee Friction'
                then 'Send low-balance alert opt-in & explain fee-waiver eligibility'
            when primary_risk_driver = 'Rate / Refinance Risk' and risk_segment in ('Critical', 'High')
                then 'Targeted retention refinance / rate-match offer before payoff runoff'
            when primary_risk_driver = 'Rate / Refinance Risk'
                then 'Flag for upcoming loan-rate check-in and bundled savings APY offer'
            when primary_risk_driver = 'Quiet Disengagement' and risk_segment in ('Critical', 'High')
                then 'Win-back check-in call/email + direct-deposit or card-spend cashback offer'
            else 'Light-touch re-engagement campaign highlighting unused mobile features'
        end as recommended_action,
        -- Window rankings across portfolio and regions
        round(percent_rank() over (order by churn_risk_score), 4) as risk_percentile,
        ntile(4) over (order by churn_risk_score desc) as risk_quartile_desc,
        row_number() over (
            partition by region
            order by churn_risk_score desc, estimated_balance_at_risk desc, customer_id
        ) as region_risk_rank
    from segmented
)

select * from final
