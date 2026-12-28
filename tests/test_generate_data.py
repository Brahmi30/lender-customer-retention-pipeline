"""Unit tests for synthetic data generation and defect injection."""

from __future__ import annotations

import pandas as pd

import config
from src.generate_data import generate_clean_datasets, inject_data_quality_issues


def test_generation_is_deterministic_with_fixed_seed():
    c1, a1, t1, arch1 = generate_clean_datasets(num_customers=100, seed=42)
    c2, a2, t2, arch2 = generate_clean_datasets(num_customers=100, seed=42)

    pd.testing.assert_frame_equal(c1, c2)
    pd.testing.assert_frame_equal(a1, a2)
    pd.testing.assert_frame_equal(t1, t2)
    assert arch1 == arch2
    assert len(c1) == 100
    assert a1["customer_id"].isin(c1["customer_id"]).all()
    assert t1["account_id"].isin(a1["account_id"]).all()
    # Ground-truth archetype label must NOT leak into exported tables
    assert "archetype" not in c1.columns


def test_defect_injection_adds_duplicates_nulls_and_bad_dates():
    c, a, t, _ = generate_clean_datasets(num_customers=config.NUM_CUSTOMERS, seed=42)
    cr, ar, tr, injected = inject_data_quality_issues(c, a, t, seed=42)

    assert len(cr) > len(c)
    assert len(ar) > len(a)
    assert len(tr) > len(t)

    assert injected["customers_exact_duplicates"] == 25
    assert injected["accounts_exact_duplicates"] == 40
    assert injected["transactions_exact_duplicates"] == 250

    assert cr["email"].isna().sum() >= 45
    assert ar["current_balance"].isna().sum() >= 35
    assert tr["amount"].isna().sum() >= 45
    assert (tr["amount"] < 0).sum() >= 35
    assert (cr["join_date"].astype(str) == "not-a-date").any() or (
        cr["join_date"].astype(str) == "2026-13-45"
    ).any()
