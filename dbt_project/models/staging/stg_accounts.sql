with source as (
    select * from {{ source('raw', 'accounts') }}
),

staged as (
    select
        cast(account_id as varchar) as account_id,
        cast(customer_id as varchar) as customer_id,
        cast(account_type as varchar) as account_type,
        case
            when account_type in ('Checking', 'Savings') then 'Deposit'
            when account_type in ('Auto Loan', 'Personal Loan', 'Mortgage') then 'Term Loan'
            when account_type = 'Credit Card' then 'Revolving Credit'
            else 'Other'
        end as product_family,
        cast(opened_date as date) as opened_date,
        coalesce(cast(is_opened_date_invalid as boolean), false) as is_opened_date_invalid,
        cast(status as varchar) as status,
        round(cast(current_balance as double), 2) as current_balance,
        coalesce(cast(is_balance_imputed as boolean), false) as is_balance_imputed,
        cast(interest_rate_apr as double) as interest_rate_apr,
        coalesce(cast(is_apr_invalid as boolean), false) as is_apr_invalid,
        cast(credit_limit as double) as credit_limit,
        case
            when account_type = 'Credit Card' and credit_limit is not null and credit_limit > 0
                then round(cast(current_balance as double) / cast(credit_limit as double), 4)
            else null
        end as credit_utilization_ratio,
        cast(remaining_term_months as integer) as remaining_term_months,
        cast(monthly_fee_tier as varchar) as monthly_fee_tier,
        coalesce(cast(autopay_enabled as boolean), false) as autopay_enabled,
        -- Flag term loans priced meaningfully above typical synthetic market benchmark
        case
            when account_type = 'Mortgage' and interest_rate_apr >= 6.75 then true
            when account_type = 'Auto Loan' and interest_rate_apr >= 8.50 then true
            when account_type = 'Personal Loan' and interest_rate_apr >= 14.50 then true
            else false
        end as is_high_apr_refi_candidate
    from source
)

select * from staged
