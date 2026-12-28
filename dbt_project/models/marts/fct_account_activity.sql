with accounts as (
    select * from {{ ref('stg_accounts') }}
),

txn_agg as (
    select
        account_id,
        count(*) as total_txn_count_12m,
        sum(case when status = 'Posted' then 1 else 0 end) as posted_txn_count_12m,
        round(sum(case when direction = 'INFLOW' and status = 'Posted' then amount else 0 end), 2) as posted_inflow_12m,
        round(sum(case when direction = 'OUTFLOW' and status = 'Posted' then amount else 0 end), 2) as posted_outflow_12m,
        round(sum(case when is_fee_txn then amount else 0 end), 2) as posted_fees_12m,
        sum(case when is_fee_txn then 1 else 0 end) as fee_count_12m,
        sum(case when is_recent_90d then 1 else 0 end) as txn_count_recent_90d,
        sum(case when is_prior_90d then 1 else 0 end) as txn_count_prior_90d,
        sum(case when is_recent_90d and is_fee_txn then 1 else 0 end) as fee_count_recent_90d,
        round(sum(case when is_recent_90d and is_fee_txn then amount else 0 end), 2) as fee_amount_recent_90d,
        sum(case when is_recent_90d and is_failed_loan_payment then 1 else 0 end) as failed_loan_pmt_recent_90d,
        max(transaction_date) as last_txn_date
    from {{ ref('stg_transactions') }}
    group by 1
),

combined as (
    select
        a.account_id,
        a.customer_id,
        a.account_type,
        a.product_family,
        a.status,
        a.opened_date,
        a.current_balance,
        a.is_balance_imputed,
        a.interest_rate_apr,
        a.credit_limit,
        a.credit_utilization_ratio,
        a.remaining_term_months,
        a.monthly_fee_tier,
        a.autopay_enabled,
        a.is_high_apr_refi_candidate,
        coalesce(t.total_txn_count_12m, 0) as total_txn_count_12m,
        coalesce(t.posted_txn_count_12m, 0) as posted_txn_count_12m,
        coalesce(t.posted_inflow_12m, 0.0) as posted_inflow_12m,
        coalesce(t.posted_outflow_12m, 0.0) as posted_outflow_12m,
        coalesce(t.posted_fees_12m, 0.0) as posted_fees_12m,
        coalesce(t.fee_count_12m, 0) as fee_count_12m,
        coalesce(t.txn_count_recent_90d, 0) as txn_count_recent_90d,
        coalesce(t.txn_count_prior_90d, 0) as txn_count_prior_90d,
        coalesce(t.fee_count_recent_90d, 0) as fee_count_recent_90d,
        coalesce(t.fee_amount_recent_90d, 0.0) as fee_amount_recent_90d,
        coalesce(t.failed_loan_pmt_recent_90d, 0) as failed_loan_pmt_recent_90d,
        t.last_txn_date,
        round(percent_rank() over (
            partition by a.account_type order by a.current_balance
        ), 4) as balance_percentile_in_type
    from accounts a
    left join txn_agg t
        on a.account_id = t.account_id
)

select * from combined
