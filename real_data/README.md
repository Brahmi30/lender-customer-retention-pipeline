# Part 2: balance-decline prediction on real bank data

Data: PKDD'99 Czech financial dataset ("Berka"), anonymised real bank records from the 1990s.
Unlike Part 1, this is not synthetic. The data files are not committed.

**Target:** average balance falls 30% or more in the next 6 months. This is a proxy for churn,
not a recorded account closure.

**Method:** dbt + DuckDB build one row per account per half-year cut-off. Features use the 6 months
before the cut-off; the label uses the 6 months after. Models are chosen on the Dec 1997 cut-off
and tested once on June 1998.

## Run
Put account.csv, trans.csv and loan.csv in `data/`, then from `real_data/`:

    pip install -r requirements.txt
    python load.py
    cd dbt && dbt build --profiles-dir . && cd ..
    python train.py
    pytest -q tests

## Results
```
Train rows: 15483 (churn 6.4%)
Test rows (cut-off 1998-06-30): 4302, churners: 182 (4.2%)
Validation average precision: Logistic regression 0.295, Random forest 0.312
Chosen on validation: Random forest

                method  churners_in_top10  precision_in_top10  avg_precision  roc_auc
Random pick (expected)              0.100               0.042          0.042    0.500
    Hand-written rules              0.440               0.186          0.160    0.719
   Logistic regression              0.429               0.181          0.205    0.803
         Random forest              0.473               0.200          0.253    0.855

Top-10% capture, chosen model minus rules: 95% interval -2.9% to +10.5%

Most important features:
balance_trend     0.103
last_vs_avg       0.092
last_balance      0.036
avg_balance_3m    0.029
min_balance_6m    0.019
```

## Reading the results
The random forest ranks accounts better overall than the rules (higher average precision and AUC).
In the top 10%, its lead is small and the 95% interval includes zero, so it is not clearly better there.

## Limitations
Old data from one bank; decline is not the same as leaving; the same accounts appear in several
periods; the interval does not cover variation between time periods.
