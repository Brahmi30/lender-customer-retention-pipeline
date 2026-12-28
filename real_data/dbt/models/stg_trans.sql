select trans_id::int as trans_id,
       account_id::int as account_id,
       strptime(date, '%y%m%d')::date as trans_date,
       amount::double as amount,
       balance::double as balance,
       type = 'PRIJEM' as is_inflow,
       -- interest, statement fees and penalty interest are posted by the bank
       coalesce(k_symbol, '') not in ('UROK', 'SLUZBY', 'SANKC. UROK') as is_customer_txn,
       coalesce(k_symbol, '') = 'SANKC. UROK' as is_penalty
from {{ source('raw', 'trans') }}
