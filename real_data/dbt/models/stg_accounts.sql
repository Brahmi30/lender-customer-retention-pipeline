select account_id::int as account_id,
       strptime(date, '%y%m%d')::date as opened_on
from {{ source('raw', 'account') }}
