with source as (
    select * from {{ source('raw', 'transactions') }}
),

staged as (
    select
        cast(transaction_id as varchar) as transaction_id,
        cast(account_id as varchar) as account_id,
        cast(customer_id as varchar) as customer_id,
        cast(transaction_date as date) as transaction_date,
        date_trunc('month', cast(transaction_date as date))::date as txn_month,
        cast(transaction_type as varchar) as transaction_type,
        cast(direction as varchar) as direction,
        round(cast(amount as double), 2) as amount,
        cast(channel as varchar) as channel,
        cast(status as varchar) as status,
        -- Explicit non-overlapping quarterly windows ending at snapshot_date (Q2 vs Q1 2026)
        case
            when cast(transaction_date as date) >= date '2026-04-01'
             and cast(transaction_date as date) <= date '{{ var("snapshot_date") }}'
                then true
            else false
        end as is_recent_90d,
        case
            when cast(transaction_date as date) >= date '2026-01-01'
             and cast(transaction_date as date) <= date '2026-03-31'
                then true
            else false
        end as is_prior_90d,
        case
            when direction = 'FEE' and status = 'Posted' then true
            else false
        end as is_fee_txn,
        case
            when transaction_type = 'Late Fee' and status = 'Posted' then true
            else false
        end as is_late_fee,
        case
            when transaction_type = 'Overdraft Fee' and status = 'Posted' then true
            else false
        end as is_overdraft_fee,
        case
            when transaction_type = 'Loan Payment' and status = 'Failed' then true
            else false
        end as is_failed_loan_payment,
        case
            when transaction_type = 'Support Dispute Refund' then true
            else false
        end as is_dispute_refund
    from source
)

select * from staged
