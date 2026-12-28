# In simple words
We look at 6 months of an account and guess whether its average balance will drop a lot in the next 6.

- load.py: puts the bank files into the database.
- dbt/models/stg_*.sql: tidy up types and translate Czech codes.
- dbt/models/account_snapshots.sql: one row per account per date, with clues and the answer.
- train.py: compares point-based rules with two models.

## Interview questions
1. **What is leakage?** Using future information to predict. Features stop at the cut-off date.
2. **Why split by time?** In real use you train on the past and predict the future.
3. **Why not accuracy?** About 96% do not decline, so guessing "no" every time looks accurate.
4. **What is precision in the top 10%?** Of the accounts you would contact, the share that really declined.
5. **Did ML beat the rules?** Better overall ranking; not clearly better in the top 10%.
