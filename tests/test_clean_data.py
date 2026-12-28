"""Unit tests for pandas cleaning rules and audit logging."""

from __future__ import annotations

import logging

import config
from src.clean_data import AuditTracker, clean_accounts, clean_customers, clean_transactions
from src.generate_data import generate_clean_datasets, inject_data_quality_issues


def _quiet_audit() -> AuditTracker:
    logger = logging.getLogger("test_retention_cleaner")
    logger.handlers.clear()
    logger.addHandler(logging.NullHandler())
    return AuditTracker(logger)


def test_cleaning_removes_duplicates_invalid_keys_and_bad_dates():
    c, a, t, _ = generate_clean_datasets(num_customers=config.NUM_CUSTOMERS, seed=42)
    cr, ar, tr, _ = inject_data_quality_issues(c, a, t, seed=42)
    audit = _quiet_audit()

    cc, qc = clean_customers(cr, audit)
    assert cc["customer_id"].is_unique
    assert cc["customer_id"].isna().sum() == 0
    assert len(cc) == config.NUM_CUSTOMERS
    assert cc["region"].isin(["Northeast", "Midwest", "South", "West", "Unknown"]).all()
    assert cc["is_join_date_invalid"].sum() >= 20
    assert qc.empty

    valid_cids = set(cc["customer_id"])
    ca, qa = clean_accounts(ar, valid_cids, audit)
    assert ca["account_id"].is_unique
    assert ca["customer_id"].isin(valid_cids).all()
    assert ca["current_balance"].isna().sum() == 0
    assert len(qa) >= 10  # orphan customer_ids quarantined
    assert ca["is_apr_invalid"].sum() >= 10

    acct_to_cust = dict(zip(ca["account_id"], ca["customer_id"]))
    ct, qt = clean_transactions(tr, acct_to_cust, audit)
    assert ct["transaction_id"].is_unique
    assert ct["account_id"].isin(acct_to_cust.keys()).all()
    assert ct["amount"].isna().sum() == 0
    assert (ct["amount"] >= 0).all()
    assert ct["transaction_date"].isna().sum() == 0
    assert (ct["transaction_date"] <= config.SNAPSHOT_DATE).all()
    assert (ct["transaction_date"] >= config.MIN_VALID_TXN_DATE).all()
    assert len(qt) >= 100  # null/neg amounts, null ids, orphans, bad dates

    # Audit log recorded multiple issues with positive row counts
    logged_names = {e["issue_name"] for e in audit.entries if e["rows_affected"] > 0}
    assert "exact_duplicate_rows" in logged_names
    assert "orphan_account_id" in logged_names
    assert "negative_amount" in logged_names
    assert "future_transaction_date" in logged_names
