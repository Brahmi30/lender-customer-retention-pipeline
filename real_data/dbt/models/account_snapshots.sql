-- One row per account per cut-off date.
-- Features use only transactions up to the cut-off; the label only those after it.
with cutoffs as (
  {% for c in var('cutoffs') %}
  select date '{{ c }}' as cutoff {% if not loop.last %}union all{% endif %}
  {% endfor %}
),
past as (
  select c.cutoff, t.account_id,
    count(*) filter (where is_customer_txn) as txn_6m,
    count(*) filter (where is_customer_txn and trans_date > cutoff - interval 3 month) as txn_3m,
    avg(balance) as avg_balance_6m,
    avg(balance) filter (where trans_date > cutoff - interval 3 month) as avg_balance_3m,
    min(balance) as min_balance_6m,
    arg_max(balance, trans_id) as last_balance,
    coalesce(sum(amount) filter (where is_inflow), 0) as inflow_6m,
    coalesce(sum(amount) filter (where is_inflow and trans_date > cutoff - interval 3 month), 0) as inflow_3m,
    coalesce(sum(amount) filter (where not is_inflow), 0) as outflow_6m,
    count(*) filter (where is_penalty) as penalties_6m,
    date_diff('day', max(trans_date) filter (where is_customer_txn), c.cutoff) as days_since_txn
  from cutoffs c
  join {{ ref('stg_trans') }} t
    on t.trans_date <= c.cutoff and t.trans_date > c.cutoff - interval 6 month
  group by c.cutoff, t.account_id
),
future as (
  select c.cutoff, t.account_id, avg(balance) as next_avg_balance
  from cutoffs c
  join {{ ref('stg_trans') }} t
    on t.trans_date > c.cutoff and t.trans_date <= c.cutoff + interval 6 month
  group by c.cutoff, t.account_id
),
loans as (
  select account_id::int as account_id, strptime(date, '%y%m%d')::date as granted_on
  from {{ source('raw', 'loan') }}
)
select
  p.account_id || '_' || p.cutoff as snapshot_id,
  p.account_id, p.cutoff,
  date_diff('month', a.opened_on, p.cutoff) as tenure_months,
  p.txn_6m, p.txn_3m, p.avg_balance_6m, p.avg_balance_3m, p.min_balance_6m,
  p.last_balance, p.inflow_6m, p.inflow_3m, p.outflow_6m, p.penalties_6m,
  coalesce(p.days_since_txn, 184) as days_since_txn,
  (l.account_id is not null)::int as has_loan,
  -- label: average balance falls 30% or more in the next 6 months
  (coalesce(f.next_avg_balance, 0) <= 0.7 * p.avg_balance_6m)::int as churned
from past p
join {{ ref('stg_accounts') }} a using (account_id)
left join future f on f.cutoff = p.cutoff and f.account_id = p.account_id
left join loans l on l.account_id = p.account_id and l.granted_on <= p.cutoff
-- only accounts already active and at least 6 months old
where p.txn_6m >= 12 and p.avg_balance_6m > 0
  and a.opened_on <= p.cutoff - interval 6 month
