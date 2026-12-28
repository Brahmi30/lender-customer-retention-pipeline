"""Generate reproducible synthetic banking data for churn/retention analysis.

IMPORTANT DISCLAIMER:
All customers, accounts, transactions, and behavioral risk patterns produced by
this script are 100% SYNTHETIC, generated with a fixed seed (RANDOM_SEED=42).
Patterns (healthy loyal, quiet disengagement, fee friction, rate/refinance risk,
and payment stress) as well as data quality defects (duplicates, nulls, bad dates,
formatting issues, orphan keys, and invalid values) are intentionally built in to
demonstrate an end-to-end analytics engineering pipeline.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


FIRST_NAMES = [
    "Aarav", "Maya", "Liam", "Sofia", "Noah", "Priya", "Ethan", "Chloe",
    "Mateo", "Hannah", "Lucas", "Zoe", "Owen", "Ananya", "Caleb", "Nora",
    "Daniel", "Elena", "Julian", "Grace", "Samuel", "Aisha", "Isaac", "Claire",
    "Benjamin", "Leah", "Gabriel", "Mei", "Henry", "Rohan", "Evelyn", "David",
]
LAST_NAMES = [
    "Patel", "Johnson", "Garcia", "Kim", "Smith", "Chen", "Williams", "Lopez",
    "Brown", "Singh", "Miller", "Davis", "Rodriguez", "Martinez", "Anderson",
    "Taylor", "Thomas", "Lee", "Harris", "Clark", "Lewis", "Walker", "Hall",
    "Allen", "Young", "King", "Wright", "Scott", "Torres", "Nguyen", "Hill",
]
REGIONS = ["Northeast", "Midwest", "South", "West"]
REGION_WEIGHTS = [0.24, 0.21, 0.31, 0.24]
AGE_BANDS = ["18-29", "30-44", "45-59", "60+"]
AGE_WEIGHTS = [0.18, 0.34, 0.29, 0.19]
CREDIT_BANDS = ["Subprime <600", "Near-Prime 600-669", "Prime 670-739", "Super-Prime 740+"]
INCOME_BANDS = ["<50k", "50k-100k", "100k-175k", "175k+"]
CHANNELS = ["Mobile App", "Online", "Branch", "Call Center"]

# Built-in synthetic behavioral archetypes (NOT exported as a feature column)
ARCHETYPES = [
    "healthy_loyal",
    "quiet_disengagement",
    "rate_shopper",
    "fee_friction",
    "payment_stress",
]
ARCHETYPE_WEIGHTS = [0.48, 0.16, 0.14, 0.12, 0.10]


def _month_starts(start: date, end: date) -> List[date]:
    months = []
    cur = date(start.year, start.month, 1)
    while cur <= end:
        months.append(cur)
        if cur.month == 12:
            cur = date(cur.year + 1, 1, 1)
        else:
            cur = date(cur.year, cur.month + 1, 1)
    return months


def _random_day_in_month(rng: np.random.Generator, month_start: date, max_date: date) -> date:
    if month_start.month == 12:
        next_month = date(month_start.year + 1, 1, 1)
    else:
        next_month = date(month_start.year, month_start.month + 1, 1)
    last_day = min(next_month - timedelta(days=1), max_date)
    day_offset = int(rng.integers(0, (last_day - month_start).days + 1))
    return month_start + timedelta(days=day_offset)


def generate_clean_datasets(
    num_customers: int = config.NUM_CUSTOMERS,
    seed: int = config.RANDOM_SEED,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, int]]:
    """Create baseline synthetic customers, accounts, and transactions."""
    rng = np.random.default_rng(seed)
    py_rng = random.Random(seed)

    snapshot_dt = date.fromisoformat(config.SNAPSHOT_DATE)
    history_start = date.fromisoformat(config.HISTORY_START_DATE)
    months = _month_starts(history_start, snapshot_dt)

    customers: List[dict] = []
    accounts: List[dict] = []
    transactions: List[dict] = []

    archetype_counts: Dict[str, int] = {a: 0 for a in ARCHETYPES}
    acct_seq = 1
    txn_seq = 1

    for i in range(1, num_customers + 1):
        cid = f"CUST-{i:05d}"
        arch = str(rng.choice(ARCHETYPES, p=ARCHETYPE_WEIGHTS))
        archetype_counts[arch] += 1

        fname = py_rng.choice(FIRST_NAMES)
        lname = py_rng.choice(LAST_NAMES)
        email = f"{fname.lower()}.{lname.lower()}.{i}@example-bank.test"
        region = str(rng.choice(REGIONS, p=REGION_WEIGHTS))
        age_band = str(rng.choice(AGE_BANDS, p=AGE_WEIGHTS))

        if arch == "rate_shopper":
            credit_band = str(rng.choice(["Prime 670-739", "Super-Prime 740+"], p=[0.45, 0.55]))
            income_band = str(rng.choice(["50k-100k", "100k-175k", "175k+"], p=[0.25, 0.45, 0.30]))
        elif arch == "payment_stress":
            credit_band = str(rng.choice(CREDIT_BANDS, p=[0.40, 0.38, 0.17, 0.05]))
            income_band = str(rng.choice(INCOME_BANDS, p=[0.42, 0.38, 0.15, 0.05]))
        elif arch == "fee_friction":
            credit_band = str(rng.choice(CREDIT_BANDS, p=[0.18, 0.37, 0.33, 0.12]))
            income_band = str(rng.choice(INCOME_BANDS, p=[0.30, 0.44, 0.20, 0.06]))
        else:
            credit_band = str(rng.choice(CREDIT_BANDS, p=[0.08, 0.20, 0.42, 0.30]))
            income_band = str(rng.choice(INCOME_BANDS, p=[0.15, 0.35, 0.32, 0.18]))

        # Join date: between 4 months and 10 years before snapshot
        tenure_days = int(rng.integers(180, 3650))
        join_dt = snapshot_dt - timedelta(days=tenure_days)

        if arch == "fee_friction":
            pref_channel = str(rng.choice(CHANNELS, p=[0.25, 0.20, 0.20, 0.35]))
        elif arch == "quiet_disengagement":
            pref_channel = str(rng.choice(CHANNELS, p=[0.28, 0.27, 0.30, 0.15]))
        else:
            pref_channel = str(rng.choice(CHANNELS, p=[0.46, 0.28, 0.16, 0.10]))

        customers.append(
            {
                "customer_id": cid,
                "full_name": f"{fname} {lname}",
                "email": email,
                "region": region,
                "age_band": age_band,
                "credit_score_band": credit_band,
                "income_band": income_band,
                "join_date": join_dt.isoformat(),
                "preferred_channel": pref_channel,
            }
        )

        # Build customer's account portfolio
        # Everyone has Checking; most have Savings or a Loan/Card
        cust_acct_types = ["Checking"]
        if rng.random() < (0.72 if arch == "healthy_loyal" else 0.50):
            cust_acct_types.append("Savings")
        if arch == "rate_shopper":
            # Guaranteed at least one term loan with above-market APR
            loan_choice = str(rng.choice(["Mortgage", "Auto Loan", "Personal Loan"], p=[0.42, 0.38, 0.20]))
            cust_acct_types.append(loan_choice)
            if rng.random() < 0.45:
                cust_acct_types.append("Credit Card")
        else:
            if rng.random() < 0.52:
                cust_acct_types.append("Credit Card")
            if rng.random() < 0.36:
                cust_acct_types.append(str(rng.choice(["Auto Loan", "Personal Loan", "Mortgage"], p=[0.45, 0.35, 0.20])))

        # Track checking account id for fees / deposits
        checking_acct_id = None
        loan_acct_ids: List[Tuple[str, str]] = []
        card_acct_id = None

        for atype in cust_acct_types:
            aid = f"ACCT-{acct_seq:06d}"
            acct_seq += 1

            # Opened on or after join_date, no later than history_start + 15 days
            max_open = min(snapshot_dt - timedelta(days=90), history_start)
            open_days = int(rng.integers(0, max(1, (max_open - join_dt).days + 1))) if join_dt < max_open else 0
            opened_dt = min(join_dt + timedelta(days=open_days), snapshot_dt - timedelta(days=90))

            status = "Active"
            credit_limit = None
            rem_term = None
            monthly_fee_tier = "Waived" if atype in ("Mortgage", "Auto Loan", "Personal Loan") else str(
                rng.choice(["Standard", "Premium", "Waived"], p=[0.50, 0.18, 0.32])
            )
            if arch == "fee_friction" and atype == "Checking":
                monthly_fee_tier = "Standard"

            autopay = bool(rng.random() < (0.82 if arch == "healthy_loyal" else 0.52))
            if arch == "payment_stress" and atype in ("Auto Loan", "Personal Loan", "Credit Card"):
                autopay = bool(rng.random() < 0.25)

            if atype == "Checking":
                checking_acct_id = aid
                base_bal = float(rng.uniform(3500, 18000))
                if arch == "payment_stress":
                    base_bal = float(rng.uniform(120, 1800))
                elif arch == "fee_friction":
                    base_bal = float(rng.uniform(250, 2600))
                elif arch == "quiet_disengagement":
                    base_bal = float(rng.uniform(400, 2200))
                apr = round(float(rng.uniform(0.01, 0.25)), 2)
                balance = round(base_bal, 2)
                if arch == "quiet_disengagement" and rng.random() < 0.25:
                    status = "Dormant"
            elif atype == "Savings":
                base_bal = float(rng.uniform(5000, 65000))
                if arch in ("payment_stress", "fee_friction"):
                    base_bal = float(rng.uniform(200, 4200))
                elif arch == "quiet_disengagement":
                    base_bal = float(rng.uniform(500, 5500))
                apr = round(float(rng.uniform(1.80, 4.25)), 2)
                balance = round(base_bal, 2)
            elif atype == "Credit Card":
                card_acct_id = aid
                credit_limit = round(float(rng.choice([3000, 5000, 8000, 12000, 18000, 25000])), 2)
                util = float(rng.uniform(0.12, 0.45))
                if arch == "payment_stress":
                    util = float(rng.uniform(0.75, 0.98))
                balance = round(credit_limit * util, 2)
                apr = round(float(rng.uniform(17.99, 27.99)), 2)
            elif atype == "Auto Loan":
                loan_acct_ids.append((aid, atype))
                balance = round(float(rng.uniform(9000, 38000)), 2)
                rem_term = int(rng.integers(14, 60))
                apr = round(
                    float(rng.uniform(8.9, 12.8)) if arch == "rate_shopper" else float(rng.uniform(4.9, 7.8)),
                    2,
                )
            elif atype == "Personal Loan":
                loan_acct_ids.append((aid, atype))
                balance = round(float(rng.uniform(4500, 28000)), 2)
                rem_term = int(rng.integers(12, 48))
                apr = round(
                    float(rng.uniform(15.2, 22.5)) if arch == "rate_shopper" else float(rng.uniform(8.5, 13.5)),
                    2,
                )
            else:  # Mortgage
                loan_acct_ids.append((aid, atype))
                balance = round(float(rng.uniform(140000, 480000)), 2)
                rem_term = int(rng.integers(96, 336))
                apr = round(
                    float(rng.uniform(6.95, 8.35)) if arch == "rate_shopper" else float(rng.uniform(3.25, 6.25)),
                    2,
                )

            accounts.append(
                {
                    "account_id": aid,
                    "customer_id": cid,
                    "account_type": atype,
                    "opened_date": opened_dt.isoformat(),
                    "status": status,
                    "current_balance": balance,
                    "interest_rate_apr": apr,
                    "credit_limit": credit_limit,
                    "remaining_term_months": rem_term,
                    "monthly_fee_tier": monthly_fee_tier,
                    "autopay_enabled": autopay,
                }
            )

        # Generate 12 months of transactions matching the customer's behavioral archetype
        for m_idx, m_start in enumerate(months):
            is_recent_90d = m_idx >= 9   # Apr, May, Jun 2026
            is_prior_90d = 6 <= m_idx < 9  # Jan, Feb, Mar 2026

            # Determine deposit/purchase cadence per month
            if arch == "healthy_loyal":
                n_deposits = int(rng.integers(2, 4))
                n_withdrawals = int(rng.integers(2, 6))
                n_card = int(rng.integers(4, 10)) if card_acct_id else 0
                deposit_scale = 1.0
            elif arch == "quiet_disengagement":
                if is_recent_90d:
                    n_deposits = int(rng.choice([0, 1], p=[0.65, 0.35]))
                    n_withdrawals = int(rng.choice([0, 1], p=[0.55, 0.45]))
                    n_card = int(rng.choice([0, 1], p=[0.70, 0.30])) if card_acct_id else 0
                    deposit_scale = 0.35
                elif is_prior_90d:
                    n_deposits = int(rng.integers(2, 4))
                    n_withdrawals = int(rng.integers(3, 6))
                    n_card = int(rng.integers(4, 9)) if card_acct_id else 0
                    deposit_scale = 1.0
                else:
                    n_deposits = int(rng.integers(2, 4))
                    n_withdrawals = int(rng.integers(2, 6))
                    n_card = int(rng.integers(4, 9)) if card_acct_id else 0
                    deposit_scale = 1.0
            elif arch == "rate_shopper":
                n_deposits = int(rng.integers(1, 3)) if not is_recent_90d else int(rng.choice([1, 2], p=[0.65, 0.35]))
                n_withdrawals = int(rng.integers(2, 4))
                n_card = int(rng.integers(2, 6)) if card_acct_id else 0
                deposit_scale = 0.85 if is_recent_90d else 1.0
            elif arch == "fee_friction":
                n_deposits = int(rng.integers(1, 3))
                n_withdrawals = int(rng.integers(2, 5))
                n_card = int(rng.integers(2, 6)) if card_acct_id else 0
                deposit_scale = 0.72 if is_recent_90d else 1.0
            else:  # payment_stress
                n_deposits = int(rng.integers(1, 2))
                n_withdrawals = int(rng.integers(2, 5))
                n_card = int(rng.integers(2, 5)) if card_acct_id else 0
                deposit_scale = 0.70 if is_recent_90d else 0.90

            # Deposits to checking
            for _ in range(n_deposits):
                dt = _random_day_in_month(rng, m_start, snapshot_dt)
                amt = round(float(rng.uniform(900, 3200)) * deposit_scale, 2)
                transactions.append(
                    {
                        "transaction_id": f"TXN-{txn_seq:08d}",
                        "account_id": checking_acct_id,
                        "customer_id": cid,
                        "transaction_date": dt.isoformat(),
                        "transaction_type": "Deposit",
                        "direction": "INFLOW",
                        "amount": amt,
                        "channel": str(rng.choice(["ACH", "Mobile App", "Branch"], p=[0.62, 0.25, 0.13])),
                        "status": "Posted",
                    }
                )
                txn_seq += 1

            # Withdrawals / Transfers out
            for _ in range(n_withdrawals):
                dt = _random_day_in_month(rng, m_start, snapshot_dt)
                ttype = "Transfer Out" if (arch == "quiet_disengagement" and is_prior_90d and rng.random() < 0.35) else "Withdrawal"
                amt = round(float(rng.uniform(60, 750)), 2)
                if ttype == "Transfer Out":
                    amt = round(float(rng.uniform(800, 3200)), 2)
                transactions.append(
                    {
                        "transaction_id": f"TXN-{txn_seq:08d}",
                        "account_id": checking_acct_id,
                        "customer_id": cid,
                        "transaction_date": dt.isoformat(),
                        "transaction_type": ttype,
                        "direction": "OUTFLOW",
                        "amount": amt,
                        "channel": str(rng.choice(["Online", "ATM", "Mobile App", "Branch"], p=[0.35, 0.30, 0.25, 0.10])),
                        "status": "Posted",
                    }
                )
                txn_seq += 1

            # Card purchases
            for _ in range(n_card):
                dt = _random_day_in_month(rng, m_start, snapshot_dt)
                transactions.append(
                    {
                        "transaction_id": f"TXN-{txn_seq:08d}",
                        "account_id": card_acct_id,
                        "customer_id": cid,
                        "transaction_date": dt.isoformat(),
                        "transaction_type": "Card Purchase",
                        "direction": "OUTFLOW",
                        "amount": round(float(rng.uniform(18, 340)), 2),
                        "channel": str(rng.choice(["Online", "Mobile App"], p=[0.55, 0.45])),
                        "status": "Posted",
                    }
                )
                txn_seq += 1

            # Loan payments (and possible late / failed payments for payment_stress)
            for l_aid, l_type in loan_acct_ids:
                dt = _random_day_in_month(rng, m_start, snapshot_dt)
                base_pmt = {"Auto Loan": 460.0, "Personal Loan": 380.0, "Mortgage": 1850.0}[l_type]
                pmt_amt = round(base_pmt * float(rng.uniform(0.85, 1.25)), 2)
                pmt_status = "Posted"
                if arch == "payment_stress" and is_recent_90d and rng.random() < 0.48:
                    pmt_status = "Failed"
                elif arch == "healthy_loyal" and rng.random() < 0.01:
                    pmt_status = "Failed"
                transactions.append(
                    {
                        "transaction_id": f"TXN-{txn_seq:08d}",
                        "account_id": l_aid,
                        "customer_id": cid,
                        "transaction_date": dt.isoformat(),
                        "transaction_type": "Loan Payment",
                        "direction": "OUTFLOW",
                        "amount": pmt_amt,
                        "channel": str(rng.choice(["ACH", "Online", "Mobile App"], p=[0.65, 0.25, 0.10])),
                        "status": pmt_status,
                    }
                )
                txn_seq += 1

                if arch == "payment_stress" and (is_recent_90d or rng.random() < 0.25):
                    if rng.random() < (0.70 if is_recent_90d else 0.30):
                        dt_fee = _random_day_in_month(rng, m_start, snapshot_dt)
                        transactions.append(
                            {
                                "transaction_id": f"TXN-{txn_seq:08d}",
                                "account_id": l_aid,
                                "customer_id": cid,
                                "transaction_date": dt_fee.isoformat(),
                                "transaction_type": "Late Fee",
                                "direction": "FEE",
                                "amount": round(float(rng.uniform(29, 49)), 2),
                                "channel": "ACH",
                                "status": "Posted",
                            }
                        )
                        txn_seq += 1

            # Extra fees & disputes for fee_friction (concentrated in recent 90d)
            if arch == "fee_friction":
                n_od = int(rng.integers(1, 3)) if is_recent_90d else int(rng.choice([0, 1], p=[0.55, 0.45]))
                for _ in range(n_od):
                    dt_fee = _random_day_in_month(rng, m_start, snapshot_dt)
                    transactions.append(
                        {
                            "transaction_id": f"TXN-{txn_seq:08d}",
                            "account_id": checking_acct_id,
                            "customer_id": cid,
                            "transaction_date": dt_fee.isoformat(),
                            "transaction_type": "Overdraft Fee",
                            "direction": "FEE",
                            "amount": 35.00,
                            "channel": "ACH",
                            "status": "Posted",
                        }
                    )
                    txn_seq += 1

                if is_recent_90d or rng.random() < 0.50:
                    dt_fee = _random_day_in_month(rng, m_start, snapshot_dt)
                    transactions.append(
                        {
                            "transaction_id": f"TXN-{txn_seq:08d}",
                            "account_id": checking_acct_id,
                            "customer_id": cid,
                            "transaction_date": dt_fee.isoformat(),
                            "transaction_type": "Maintenance Fee",
                            "direction": "FEE",
                            "amount": 15.00,
                            "channel": "ACH",
                            "status": "Posted",
                        }
                        )
                    txn_seq += 1

                if is_recent_90d and rng.random() < 0.45:
                    dt_ref = _random_day_in_month(rng, m_start, snapshot_dt)
                    transactions.append(
                        {
                            "transaction_id": f"TXN-{txn_seq:08d}",
                            "account_id": checking_acct_id,
                            "customer_id": cid,
                            "transaction_date": dt_ref.isoformat(),
                            "transaction_type": "Support Dispute Refund",
                            "direction": "INFLOW",
                            "amount": 35.00,
                            "channel": "Phone",
                            "status": "Reversed",
                        }
                    )
                    txn_seq += 1

            # Occasional late/NSF fee for payment_stress on checking/card
            if arch == "payment_stress" and is_recent_90d and rng.random() < 0.55:
                dt_fee = _random_day_in_month(rng, m_start, snapshot_dt)
                transactions.append(
                    {
                        "transaction_id": f"TXN-{txn_seq:08d}",
                        "account_id": card_acct_id if (card_acct_id and rng.random() < 0.5) else checking_acct_id,
                        "customer_id": cid,
                        "transaction_date": dt_fee.isoformat(),
                        "transaction_type": "Late Fee" if (card_acct_id and rng.random() < 0.5) else "Overdraft Fee",
                        "direction": "FEE",
                        "amount": round(float(rng.choice([32.00, 35.00, 40.00])), 2),
                        "channel": "ACH",
                        "status": "Posted",
                    }
                )
                txn_seq += 1

            # Rare maintenance/overdraft fee for healthy/rate shoppers
            if arch in ("healthy_loyal", "rate_shopper") and rng.random() < 0.03:
                dt_fee = _random_day_in_month(rng, m_start, snapshot_dt)
                transactions.append(
                    {
                        "transaction_id": f"TXN-{txn_seq:08d}",
                        "account_id": checking_acct_id,
                        "customer_id": cid,
                        "transaction_date": dt_fee.isoformat(),
                        "transaction_type": "Maintenance Fee",
                        "direction": "FEE",
                        "amount": 12.00,
                        "channel": "ACH",
                        "status": "Posted",
                    }
                )
                txn_seq += 1

    return (
        pd.DataFrame(customers),
        pd.DataFrame(accounts),
        pd.DataFrame(transactions),
        archetype_counts,
    )


def _format_mixed_date(iso_str: str, py_rng: random.Random) -> str:
    dt = date.fromisoformat(iso_str)
    style = py_rng.choice(["slash", "us_dash", "mon_name"])
    if style == "slash":
        return dt.strftime("%Y/%m/%d")
    if style == "us_dash":
        return dt.strftime("%m-%d-%Y")
    return dt.strftime("%b %d, %Y")


def inject_data_quality_issues(
    customers: pd.DataFrame,
    accounts: pd.DataFrame,
    transactions: pd.DataFrame,
    seed: int = config.RANDOM_SEED,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, int]]:
    """Inject reproducible duplicates, nulls, bad dates, and formatting defects."""
    py_rng = random.Random(seed + 101)
    rng = np.random.default_rng(seed + 101)
    injected: Dict[str, int] = {}

    c = customers.copy()
    a = accounts.copy()
    t = transactions.copy()

    # ---------------- CUSTOMERS DEFECTS ----------------
    idx_pool = list(range(len(c)))
    py_rng.shuffle(idx_pool)
    cursor = 0

    def take(n: int) -> List[int]:
        nonlocal cursor
        out = idx_pool[cursor : cursor + n]
        cursor += n
        return out

    # Nulls
    for col, count in [
        ("email", 45),
        ("region", 30),
        ("preferred_channel", 35),
        ("income_band", 20),
        ("credit_score_band", 20),
    ]:
        rows = take(count)
        c.loc[rows, col] = np.nan
        injected[f"customers_null_{col}"] = count

    # Bad dates
    bad_unparseable = take(12)
    for r in bad_unparseable:
        c.at[r, "join_date"] = py_rng.choice(["not-a-date", "2026-13-45", "32/01/2025", "N/A"])
    injected["customers_unparseable_join_date"] = len(bad_unparseable)

    bad_future = take(8)
    for r in bad_future:
        c.at[r, "join_date"] = py_rng.choice(["2028-09-15", "2029-01-20", "2027-12-01"])
    injected["customers_future_join_date"] = len(bad_future)

    bad_old = take(6)
    for r in bad_old:
        c.at[r, "join_date"] = py_rng.choice(["1899-01-01", "1900-01-01", "1970-01-01"])
    injected["customers_old_join_date"] = len(bad_old)

    mixed_fmt = take(20)
    for r in mixed_fmt:
        c.at[r, "join_date"] = _format_mixed_date(str(c.at[r, "join_date"]), py_rng)
    injected["customers_mixed_format_join_date"] = len(mixed_fmt)

    # Whitespace / casing issues
    messy_case = take(40)
    for r in messy_case:
        c.at[r, "region"] = f"  {str(c.at[r, 'region']).lower()} "
        c.at[r, "preferred_channel"] = f" {str(c.at[r, 'preferred_channel']).upper()}  "
    injected["customers_messy_casing_whitespace"] = len(messy_case)

    # Duplicate customer_id variants (whitespace / lowercase)
    id_var_rows = take(15)
    id_var_df = c.iloc[id_var_rows].copy()
    id_var_df["customer_id"] = id_var_df["customer_id"].apply(lambda x: f" {x.lower()} ")
    injected["customers_whitespace_case_duplicates"] = len(id_var_df)

    # Exact duplicate rows
    exact_dup_idx = take(25)
    exact_dup_df = c.iloc[exact_dup_idx].copy()
    injected["customers_exact_duplicates"] = len(exact_dup_df)

    c = pd.concat([c, exact_dup_df, id_var_df], ignore_index=True)

    # ---------------- ACCOUNTS DEFECTS ----------------
    a_pool = list(range(len(a)))
    py_rng.shuffle(a_pool)
    a_cursor = 0

    def a_take(n: int) -> List[int]:
        nonlocal a_cursor
        out = a_pool[a_cursor : a_cursor + n]
        a_cursor += n
        return out

    a_null_bal = a_take(35)
    a.loc[a_null_bal, "current_balance"] = np.nan
    injected["accounts_null_current_balance"] = len(a_null_bal)

    a_bad_apr = a_take(14)
    for r in a_bad_apr:
        a.at[r, "interest_rate_apr"] = py_rng.choice([-2.5, -0.75, 95.0, 120.0])
    injected["accounts_out_of_range_apr"] = len(a_bad_apr)

    a_unparse = a_take(10)
    for r in a_unparse:
        a.at[r, "opened_date"] = py_rng.choice(["bad_date", "2025-99-01", "unknown"])
    injected["accounts_unparseable_opened_date"] = len(a_unparse)

    a_future = a_take(8)
    for r in a_future:
        a.at[r, "opened_date"] = py_rng.choice(["2029-05-12", "2030-01-01"])
    injected["accounts_future_opened_date"] = len(a_future)

    a_old = a_take(6)
    for r in a_old:
        a.at[r, "opened_date"] = py_rng.choice(["1899-12-31", "1900-01-01"])
    injected["accounts_old_opened_date"] = len(a_old)

    a_mixed = a_take(25)
    for r in a_mixed:
        a.at[r, "opened_date"] = _format_mixed_date(str(a.at[r, "opened_date"]), py_rng)
    injected["accounts_mixed_format_opened_date"] = len(a_mixed)

    a_messy = a_take(30)
    for r in a_messy:
        a.at[r, "account_type"] = f" {str(a.at[r, 'account_type']).lower()} "
        a.at[r, "status"] = f"{str(a.at[r, 'status']).upper()}  "
    injected["accounts_messy_casing_whitespace"] = len(a_messy)

    a_orphan = a_take(10)
    for r in a_orphan:
        a.at[r, "customer_id"] = f"CUST-9{r:04d}"
    injected["accounts_orphan_customer_id"] = len(a_orphan)

    a_dups = a.iloc[a_take(40)].copy()
    injected["accounts_exact_duplicates"] = len(a_dups)
    a = pd.concat([a, a_dups], ignore_index=True)

    # ---------------- TRANSACTIONS DEFECTS ----------------
    t_pool = list(range(len(t)))
    py_rng.shuffle(t_pool)
    t_cursor = 0

    def t_take(n: int) -> List[int]:
        nonlocal t_cursor
        out = t_pool[t_cursor : t_cursor + n]
        t_cursor += n
        return out

    t_null_amt = t_take(45)
    t.loc[t_null_amt, "amount"] = np.nan
    injected["transactions_null_amount"] = len(t_null_amt)

    t_neg_amt = t_take(35)
    for r in t_neg_amt:
        t.at[r, "amount"] = -abs(float(t.at[r, "amount"]))
    injected["transactions_negative_amount"] = len(t_neg_amt)

    t_null_id = t_take(12)
    t.loc[t_null_id, "transaction_id"] = np.nan
    injected["transactions_null_transaction_id"] = len(t_null_id)

    t_orphan = t_take(25)
    for r in t_orphan:
        t.at[r, "account_id"] = f"ACCT-99{r % 9999:04d}"
    injected["transactions_orphan_account_id"] = len(t_orphan)

    t_unparse = t_take(30)
    for r in t_unparse:
        t.at[r, "transaction_date"] = py_rng.choice(["invalid", "2026-14-01", "99/99/2026", ""])
    injected["transactions_unparseable_date"] = len(t_unparse)

    t_future = t_take(20)
    for r in t_future:
        t.at[r, "transaction_date"] = py_rng.choice(["2029-11-01", "2027-08-15"])
    injected["transactions_future_date"] = len(t_future)

    t_old = t_take(15)
    for r in t_old:
        t.at[r, "transaction_date"] = py_rng.choice(["1900-01-01", "1899-05-10"])
    injected["transactions_old_date"] = len(t_old)

    t_mixed = t_take(60)
    for r in t_mixed:
        t.at[r, "transaction_date"] = _format_mixed_date(str(t.at[r, "transaction_date"]), py_rng)
    injected["transactions_mixed_format_date"] = len(t_mixed)

    t_messy = t_take(80)
    for r in t_messy:
        t.at[r, "status"] = f" {str(t.at[r, 'status']).lower()} "
        t.at[r, "channel"] = f"  {str(t.at[r, 'channel']).upper()}"
    injected["transactions_messy_casing_whitespace"] = len(t_messy)

    t_dups = t.iloc[t_take(250)].copy()
    injected["transactions_exact_duplicates"] = len(t_dups)
    t = pd.concat([t, t_dups], ignore_index=True)

    # Shuffle row order reproducibly so duplicates are not all at the bottom
    c = c.sample(frac=1.0, random_state=seed + 1).reset_index(drop=True)
    a = a.sample(frac=1.0, random_state=seed + 2).reset_index(drop=True)
    t = t.sample(frac=1.0, random_state=seed + 3).reset_index(drop=True)

    return c, a, t, injected


def main() -> None:
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    customers_clean, accounts_clean, txns_clean, archetype_counts = generate_clean_datasets()
    customers_raw, accounts_raw, txns_raw, injected_issues = inject_data_quality_issues(
        customers_clean, accounts_clean, txns_clean
    )

    customers_raw.to_csv(config.RAW_DIR / "customers.csv", index=False)
    accounts_raw.to_csv(config.RAW_DIR / "accounts.csv", index=False)
    txns_raw.to_csv(config.RAW_DIR / "transactions.csv", index=False)

    metadata = {
        "synthetic_data_disclaimer": (
            "All records are 100% synthetic with fixed seed and intentionally built-in "
            "behavioral patterns and data quality defects."
        ),
        "random_seed": config.RANDOM_SEED,
        "snapshot_date": config.SNAPSHOT_DATE,
        "history_start_date": config.HISTORY_START_DATE,
        "base_row_counts": {
            "customers": int(len(customers_clean)),
            "accounts": int(len(accounts_clean)),
            "transactions": int(len(txns_clean)),
        },
        "raw_row_counts_with_defects": {
            "customers": int(len(customers_raw)),
            "accounts": int(len(accounts_raw)),
            "transactions": int(len(txns_raw)),
        },
        "built_in_archetype_counts": archetype_counts,
        "injected_data_quality_issues": injected_issues,
    }
    config.GENERATION_META_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print("Synthetic raw data generated successfully (seed=%d)." % config.RANDOM_SEED)
    print(f"  customers.csv:    {len(customers_raw):,} rows (base {len(customers_clean):,})")
    print(f"  accounts.csv:     {len(accounts_raw):,} rows (base {len(accounts_clean):,})")
    print(f"  transactions.csv: {len(txns_raw):,} rows (base {len(txns_clean):,})")
    print(f"  metadata:         {config.GENERATION_META_PATH}")


if __name__ == "__main__":
    main()
