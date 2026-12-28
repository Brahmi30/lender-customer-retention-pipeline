with customers as (
    select * from {{ ref('stg_customers') }}
),

account_summary as (
    select
        customer_id,
        count(*) as total_accounts,
        count(distinct product_family) as distinct_product_families,
        sum(case when product_family = 'Deposit' then current_balance else 0 end) as deposit_balance,
        sum(case when product_family = 'Term Loan' then current_balance else 0 end) as term_loan_balance,
        sum(case when product_family = 'Revolving Credit' then current_balance else 0 end) as card_balance,
        sum(case when product_family in ('Term Loan', 'Revolving Credit') then current_balance else 0 end) as total_lending_balance,
        sum(current_balance) as total_relationship_balance,
        max(case when account_type = 'Checking' then 1 else 0 end) as has_checking,
        max(case when account_type = 'Savings' then 1 else 0 end) as has_savings,
        max(case when account_type = 'Credit Card' then 1 else 0 end) as has_credit_card,
        max(case when account_type = 'Auto Loan' then 1 else 0 end) as has_auto_loan,
        max(case when account_type = 'Personal Loan' then 1 else 0 end) as has_personal_loan,
        max(case when account_type = 'Mortgage' then 1 else 0 end) as has_mortgage,
        max(case when status = 'Dormant' then 1 else 0 end) as has_dormant_account,
        max(case when is_high_apr_refi_candidate then 1 else 0 end) as has_high_apr_loan,
        max(credit_utilization_ratio) as max_credit_utilization,
        min(case when product_family = 'Term Loan' then remaining_term_months else null end) as min_loan_remaining_term_months,
        round(avg(case when autopay_enabled then 1.0 else 0.0 end), 4) as autopay_share,
        sum(case when product_family = 'Term Loan' and is_high_apr_refi_candidate then current_balance else 0 end) as refi_eligible_loan_balance,
        max(case when product_family = 'Term Loan' and is_high_apr_refi_candidate then interest_rate_apr else null end) as max_high_apr_loan_rate
    from {{ ref('stg_accounts') }}
    group by 1
)

select
    c.customer_id,
    c.full_name,
    c.email,
    c.is_email_missing,
    c.region,
    c.age_band,
    c.credit_score_band,
    c.income_band,
    c.join_date,
    c.is_join_date_invalid,
    c.tenure_months,
    c.tenure_band,
    c.preferred_channel,
    coalesce(a.total_accounts, 0) as total_accounts,
    coalesce(a.distinct_product_families, 0) as distinct_product_families,
    round(coalesce(a.deposit_balance, 0), 2) as deposit_balance,
    round(coalesce(a.term_loan_balance, 0), 2) as term_loan_balance,
    round(coalesce(a.card_balance, 0), 2) as card_balance,
    round(coalesce(a.total_lending_balance, 0), 2) as total_lending_balance,
    round(coalesce(a.total_relationship_balance, 0), 2) as total_relationship_balance,
    coalesce(a.has_checking, 0) = 1 as has_checking,
    coalesce(a.has_savings, 0) = 1 as has_savings,
    coalesce(a.has_credit_card, 0) = 1 as has_credit_card,
    coalesce(a.has_auto_loan, 0) = 1 as has_auto_loan,
    coalesce(a.has_personal_loan, 0) = 1 as has_personal_loan,
    coalesce(a.has_mortgage, 0) = 1 as has_mortgage,
    coalesce(a.has_dormant_account, 0) = 1 as has_dormant_account,
    coalesce(a.has_high_apr_loan, 0) = 1 as has_high_apr_loan,
    a.max_credit_utilization,
    a.min_loan_remaining_term_months,
    coalesce(a.autopay_share, 0.0) as autopay_share,
    round(coalesce(a.refi_eligible_loan_balance, 0), 2) as refi_eligible_loan_balance,
    a.max_high_apr_loan_rate
from customers c
left join account_summary a
    on c.customer_id = a.customer_id
