with source as (
    select * from {{ source('raw', 'customers') }}
),

staged as (
    select
        cast(customer_id as varchar) as customer_id,
        cast(full_name as varchar) as full_name,
        cast(email as varchar) as email,
        coalesce(cast(is_email_missing as boolean), false) as is_email_missing,
        cast(region as varchar) as region,
        cast(age_band as varchar) as age_band,
        cast(credit_score_band as varchar) as credit_score_band,
        cast(income_band as varchar) as income_band,
        cast(join_date as date) as join_date,
        coalesce(cast(is_join_date_invalid as boolean), false) as is_join_date_invalid,
        case
            when join_date is null then null
            else cast(datediff('month', cast(join_date as date), date '{{ var("snapshot_date") }}') as integer)
        end as tenure_months,
        case
            when join_date is null then 'Unknown'
            when datediff('month', cast(join_date as date), date '{{ var("snapshot_date") }}') < 12 then '<1 Year'
            when datediff('month', cast(join_date as date), date '{{ var("snapshot_date") }}') < 36 then '1-3 Years'
            when datediff('month', cast(join_date as date), date '{{ var("snapshot_date") }}') < 72 then '3-6 Years'
            else '6+ Years'
        end as tenure_band,
        cast(preferred_channel as varchar) as preferred_channel
    from source
)

select * from staged
