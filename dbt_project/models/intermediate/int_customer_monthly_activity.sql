-- Customer x Month activity spine with CTEs and window functions
-- Calculates rolling 3-month trends, month-over-month changes, and cumulative fees.

with calendar_months as (
    select distinct txn_month
    from {{ ref('stg_transactions') }}
),

customer_spine as (
    select
        c.customer_id,
        m.txn_month
    from {{ ref('stg_customers') }} c
    cross join calendar_months m
),

monthly_txns as (
    select
        customer_id,
        txn_month,
        count(*) as txn_count,
        sum(case when direction = 'INFLOW' and status = 'Posted' then amount else 0 end) as inflow_amount,
        sum(case when direction = 'OUTFLOW' and status = 'Posted' then amount else 0 end) as outflow_amount,
        sum(case when is_fee_txn then amount else 0 end) as fee_amount,
        sum(case when is_fee_txn then 1 else 0 end) as fee_count,
        sum(case when is_late_fee then 1 else 0 end) as late_fee_count,
        sum(case when is_overdraft_fee then 1 else 0 end) as overdraft_fee_count,
        sum(case when is_failed_loan_payment then 1 else 0 end) as failed_loan_payment_count,
        sum(case when is_dispute_refund then 1 else 0 end) as dispute_refund_count
    from {{ ref('stg_transactions') }}
    group by 1, 2
),

joined as (
    select
        s.customer_id,
        s.txn_month,
        coalesce(t.txn_count, 0) as txn_count,
        round(coalesce(t.inflow_amount, 0), 2) as inflow_amount,
        round(coalesce(t.outflow_amount, 0), 2) as outflow_amount,
        round(coalesce(t.inflow_amount, 0) - coalesce(t.outflow_amount, 0) - coalesce(t.fee_amount, 0), 2) as net_cash_flow,
        round(coalesce(t.fee_amount, 0), 2) as fee_amount,
        coalesce(t.fee_count, 0) as fee_count,
        coalesce(t.late_fee_count, 0) as late_fee_count,
        coalesce(t.overdraft_fee_count, 0) as overdraft_fee_count,
        coalesce(t.failed_loan_payment_count, 0) as failed_loan_payment_count,
        coalesce(t.dispute_refund_count, 0) as dispute_refund_count
    from customer_spine s
    left join monthly_txns t
        on s.customer_id = t.customer_id
       and s.txn_month = t.txn_month
),

windowed as (
    select
        *,
        lag(txn_count) over (
            partition by customer_id order by txn_month
        ) as prev_month_txn_count,
        round(avg(txn_count) over (
            partition by customer_id
            order by txn_month
            rows between 2 preceding and current row
        ), 2) as rolling_3m_avg_txn_count,
        round(avg(inflow_amount) over (
            partition by customer_id
            order by txn_month
            rows between 2 preceding and current row
        ), 2) as rolling_3m_avg_inflow,
        round(sum(fee_amount) over (
            partition by customer_id
            order by txn_month
            rows between unbounded preceding and current row
        ), 2) as cumulative_fee_amount,
        row_number() over (
            partition by customer_id order by txn_month desc
        ) as recency_month_rank
    from joined
)

select
    *,
    md5(customer_id || '|' || cast(txn_month as varchar)) as customer_month_sk
from windowed
