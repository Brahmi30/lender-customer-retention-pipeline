"""Clean raw synthetic banking CSVs with pandas and log every issue affected.

Outputs:
  - data/cleaned/customers_clean.csv
  - data/cleaned/accounts_clean.csv
  - data/cleaned/transactions_clean.csv
  - data/cleaned/quarantine_*.csv (rows dropped due to unrecoverable defects)
  - data/cleaned/cleaning.log
  - data/cleaned/cleaning_report.json
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


def _setup_logger() -> logging.Logger:
    config.CLEANED_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("retention_cleaner")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    file_handler = logging.FileHandler(config.CLEANING_LOG_PATH, mode="w", encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logger.addHandler(stream_handler)
    return logger


class AuditTracker:
    """Collects structured per-rule audit counts alongside human-readable logs."""

    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger
        self.entries: List[Dict[str, Any]] = []

    def record(
        self,
        table: str,
        issue_name: str,
        action: str,
        rows_affected: int,
        detail: str = "",
    ) -> None:
        entry = {
            "table": table,
            "issue_name": issue_name,
            "action": action,
            "rows_affected": int(rows_affected),
            "detail": detail,
        }
        self.entries.append(entry)
        msg = f"[{table}] {issue_name} | action={action} | rows_affected={rows_affected}"
        if detail:
            msg += f" | {detail}"
        self.logger.info(msg)


def _parse_mixed_dates(series: pd.Series) -> Tuple[pd.Series, int]:
    """Parse ISO and mixed date formats cleanly without silent errors."""
    raw_str = series.astype(str).str.strip()
    iso_mask = raw_str.str.match(r"^\d{4}-\d{2}-\d{2}$", na=False)
    parsed = pd.to_datetime(series, format="mixed", errors="coerce")
    non_iso_parsed = int((~iso_mask & parsed.notna()).sum())
    return parsed, non_iso_parsed


def clean_customers(df: pd.DataFrame, audit: AuditTracker) -> Tuple[pd.DataFrame, pd.DataFrame]:
    table = "customers"
    snapshot_dt = pd.Timestamp(config.SNAPSHOT_DATE)
    min_join_dt = pd.Timestamp(config.MIN_VALID_JOIN_DATE)
    raw_count = len(df)
    audit.logger.info(f"[{table}] Starting with {raw_count:,} raw rows.")

    out = df.copy()
    quarantine_parts: List[pd.DataFrame] = []

    # 1. Exact duplicate rows
    exact_dups = int(out.duplicated(keep="first").sum())
    out = out.drop_duplicates(keep="first").copy()
    audit.record(table, "exact_duplicate_rows", "dropped", exact_dups)

    # 2. Trim whitespace & normalize IDs
    raw_cid = out["customer_id"].astype("string")
    cid_norm = raw_cid.str.strip().str.upper()
    cid_changed = int((raw_cid.notna() & (raw_cid != cid_norm)).sum())
    out["customer_id"] = cid_norm
    audit.record(table, "customer_id_whitespace_or_case", "normalized", cid_changed)

    # Missing primary keys
    missing_pk_mask = out["customer_id"].isna() | (out["customer_id"] == "")
    if missing_pk_mask.any():
        q = out.loc[missing_pk_mask].copy()
        q["quarantine_reason"] = "missing_customer_id"
        quarantine_parts.append(q)
        out = out.loc[~missing_pk_mask].copy()
    audit.record(table, "missing_customer_id", "quarantined", int(missing_pk_mask.sum()))

    # 3. Duplicate customer_ids remaining after normalization
    id_dups = int(out.duplicated(subset=["customer_id"], keep="first").sum())
    out = out.drop_duplicates(subset=["customer_id"], keep="first").copy()
    audit.record(table, "duplicate_customer_id_after_normalization", "dropped", id_dups)

    # 4. Standardize categorical whitespace/casing
    region_map = {
        "northeast": "Northeast",
        "midwest": "Midwest",
        "south": "South",
        "west": "West",
    }
    channel_map = {
        "mobile app": "Mobile App",
        "online": "Online",
        "branch": "Branch",
        "call center": "Call Center",
    }
    for col, mapping in [("region", region_map), ("preferred_channel", channel_map)]:
        raw_val = out[col].astype("string")
        # Treat literal 'nan' created by upstream formatting noise as NA
        is_lit_nan = raw_val.str.strip().str.lower().isin(["nan", "none", ""])
        out.loc[is_lit_nan, col] = pd.NA
        cur = out[col].astype("string")
        cleaned = cur.str.strip().str.lower().map(mapping)
        changed = int((cur.notna() & (cur != cleaned)).sum())
        out[col] = cleaned
        audit.record(table, f"{col}_whitespace_or_case", "normalized", changed)

    # 5. Handle nulls in descriptive attributes
    email_nulls = int(out["email"].isna().sum())
    out["is_email_missing"] = out["email"].isna()
    out["email"] = out["email"].astype("string").str.strip().str.lower()
    audit.record(table, "null_email", "flagged_kept_null", email_nulls)

    for col in ["region", "preferred_channel", "income_band", "credit_score_band"]:
        n_null = int(out[col].isna().sum())
        out[col] = out[col].fillna("Unknown")
        audit.record(table, f"null_{col}", "imputed_unknown", n_null)

    # 6. Parse & validate join_date
    parsed_join, mixed_count = _parse_mixed_dates(out["join_date"])
    audit.record(table, "mixed_format_join_date", "standardized_iso", mixed_count)

    unparseable_mask = parsed_join.isna()
    future_mask = parsed_join.notna() & (parsed_join > snapshot_dt)
    old_mask = parsed_join.notna() & (parsed_join < min_join_dt)

    audit.record(table, "unparseable_join_date", "set_null_flagged", int(unparseable_mask.sum()))
    audit.record(
        table,
        "future_join_date",
        "set_null_flagged",
        int(future_mask.sum()),
        f"> {config.SNAPSHOT_DATE}",
    )
    audit.record(
        table,
        "implausibly_old_join_date",
        "set_null_flagged",
        int(old_mask.sum()),
        f"< {config.MIN_VALID_JOIN_DATE}",
    )

    bad_date_mask = unparseable_mask | future_mask | old_mask
    out["is_join_date_invalid"] = bad_date_mask
    out["join_date"] = parsed_join.mask(bad_date_mask).dt.strftime("%Y-%m-%d")

    out["full_name"] = out["full_name"].astype("string").str.strip()
    out["age_band"] = out["age_band"].astype("string").str.strip().fillna("Unknown")

    out = out.sort_values("customer_id").reset_index(drop=True)
    quarantine = pd.concat(quarantine_parts, ignore_index=True) if quarantine_parts else pd.DataFrame()
    audit.logger.info(
        f"[{table}] Finished: {len(out):,} clean rows, {len(quarantine):,} quarantined "
        f"(net removed {raw_count - len(out):,})."
    )
    return out, quarantine


def clean_accounts(
    df: pd.DataFrame,
    valid_customer_ids: set[str],
    audit: AuditTracker,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    table = "accounts"
    snapshot_dt = pd.Timestamp(config.SNAPSHOT_DATE)
    min_open_dt = pd.Timestamp(config.MIN_VALID_JOIN_DATE)
    raw_count = len(df)
    audit.logger.info(f"[{table}] Starting with {raw_count:,} raw rows.")

    out = df.copy()
    quarantine_parts: List[pd.DataFrame] = []

    # 1. Exact duplicate rows
    exact_dups = int(out.duplicated(keep="first").sum())
    out = out.drop_duplicates(keep="first").copy()
    audit.record(table, "exact_duplicate_rows", "dropped", exact_dups)

    # 2. Normalize IDs
    out["account_id"] = out["account_id"].astype("string").str.strip().str.upper()
    out["customer_id"] = out["customer_id"].astype("string").str.strip().str.upper()

    # Duplicate account_ids
    id_dups = int(out.duplicated(subset=["account_id"], keep="first").sum())
    out = out.drop_duplicates(subset=["account_id"], keep="first").copy()
    audit.record(table, "duplicate_account_id", "dropped", id_dups)

    # 3. Orphan customer_id references
    orphan_mask = ~out["customer_id"].isin(valid_customer_ids)
    if orphan_mask.any():
        q = out.loc[orphan_mask].copy()
        q["quarantine_reason"] = "orphan_customer_id"
        quarantine_parts.append(q)
        out = out.loc[~orphan_mask].copy()
    audit.record(table, "orphan_customer_id", "quarantined", int(orphan_mask.sum()))

    # 4. Normalize account_type & status
    acct_type_map = {
        "checking": "Checking",
        "savings": "Savings",
        "personal loan": "Personal Loan",
        "auto loan": "Auto Loan",
        "mortgage": "Mortgage",
        "credit card": "Credit Card",
    }
    status_map = {"active": "Active", "dormant": "Dormant", "closed": "Closed"}
    for col, mapping in [("account_type", acct_type_map), ("status", status_map)]:
        cur = out[col].astype("string")
        cleaned = cur.str.strip().str.lower().map(mapping).fillna("Unknown")
        changed = int((cur.notna() & (cur != cleaned)).sum())
        out[col] = cleaned
        audit.record(table, f"{col}_whitespace_or_case", "normalized", changed)

    # 5. Parse & validate opened_date
    parsed_open, mixed_count = _parse_mixed_dates(out["opened_date"])
    audit.record(table, "mixed_format_opened_date", "standardized_iso", mixed_count)

    unparseable_mask = parsed_open.isna()
    future_mask = parsed_open.notna() & (parsed_open > snapshot_dt)
    old_mask = parsed_open.notna() & (parsed_open < min_open_dt)
    audit.record(table, "unparseable_opened_date", "set_null_flagged", int(unparseable_mask.sum()))
    audit.record(table, "future_opened_date", "set_null_flagged", int(future_mask.sum()))
    audit.record(table, "implausibly_old_opened_date", "set_null_flagged", int(old_mask.sum()))

    bad_date_mask = unparseable_mask | future_mask | old_mask
    out["is_opened_date_invalid"] = bad_date_mask
    out["opened_date"] = parsed_open.mask(bad_date_mask).dt.strftime("%Y-%m-%d")

    # 6. Current balance nulls -> impute with account_type median & flag
    out["current_balance"] = pd.to_numeric(out["current_balance"], errors="coerce")
    null_bal_mask = out["current_balance"].isna()
    out["is_balance_imputed"] = null_bal_mask
    medians = out.groupby("account_type")["current_balance"].median()
    out.loc[null_bal_mask, "current_balance"] = (
        out.loc[null_bal_mask, "account_type"].map(medians).round(2)
    )
    audit.record(table, "null_current_balance", "imputed_type_median", int(null_bal_mask.sum()))

    # 7. Out-of-range interest_rate_apr -> set null & flag
    out["interest_rate_apr"] = pd.to_numeric(out["interest_rate_apr"], errors="coerce")
    bad_apr_mask = out["interest_rate_apr"].notna() & (
        (out["interest_rate_apr"] < 0) | (out["interest_rate_apr"] > 45.0)
    )
    out.loc[bad_apr_mask, "interest_rate_apr"] = pd.NA
    out["is_apr_invalid"] = bad_apr_mask
    audit.record(
        table,
        "out_of_range_interest_rate_apr",
        "set_null_flagged",
        int(bad_apr_mask.sum()),
        "valid range [0, 45]",
    )

    out["credit_limit"] = pd.to_numeric(out["credit_limit"], errors="coerce")
    out["remaining_term_months"] = pd.to_numeric(out["remaining_term_months"], errors="coerce").astype("Int64")
    out["monthly_fee_tier"] = out["monthly_fee_tier"].astype("string").str.strip().fillna("Unknown")
    out["autopay_enabled"] = out["autopay_enabled"].astype(str).str.lower().isin(["true", "1", "yes"])

    out = out.sort_values("account_id").reset_index(drop=True)
    quarantine = pd.concat(quarantine_parts, ignore_index=True) if quarantine_parts else pd.DataFrame()
    audit.logger.info(
        f"[{table}] Finished: {len(out):,} clean rows, {len(quarantine):,} quarantined "
        f"(net removed {raw_count - len(out):,})."
    )
    return out, quarantine


def clean_transactions(
    df: pd.DataFrame,
    account_to_customer: Dict[str, str],
    audit: AuditTracker,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    table = "transactions"
    snapshot_dt = pd.Timestamp(config.SNAPSHOT_DATE)
    min_txn_dt = pd.Timestamp(config.MIN_VALID_TXN_DATE)
    raw_count = len(df)
    audit.logger.info(f"[{table}] Starting with {raw_count:,} raw rows.")

    out = df.copy()
    quarantine_parts: List[pd.DataFrame] = []

    # 1. Exact duplicate rows
    exact_dups = int(out.duplicated(keep="first").sum())
    out = out.drop_duplicates(keep="first").copy()
    audit.record(table, "exact_duplicate_rows", "dropped", exact_dups)

    # 2. Missing transaction_id -> quarantine
    out["transaction_id"] = out["transaction_id"].astype("string").str.strip().str.upper()
    null_id_mask = out["transaction_id"].isna() | (out["transaction_id"] == "")
    if null_id_mask.any():
        q = out.loc[null_id_mask].copy()
        q["quarantine_reason"] = "missing_transaction_id"
        quarantine_parts.append(q)
        out = out.loc[~null_id_mask].copy()
    audit.record(table, "missing_transaction_id", "quarantined", int(null_id_mask.sum()))

    # Duplicate transaction_id
    id_dups = int(out.duplicated(subset=["transaction_id"], keep="first").sum())
    out = out.drop_duplicates(subset=["transaction_id"], keep="first").copy()
    audit.record(table, "duplicate_transaction_id", "dropped", id_dups)

    # 3. Orphan account_id -> quarantine
    out["account_id"] = out["account_id"].astype("string").str.strip().str.upper()
    out["customer_id"] = out["customer_id"].astype("string").str.strip().str.upper()
    orphan_mask = ~out["account_id"].isin(account_to_customer.keys())
    if orphan_mask.any():
        q = out.loc[orphan_mask].copy()
        q["quarantine_reason"] = "orphan_account_id"
        quarantine_parts.append(q)
        out = out.loc[~orphan_mask].copy()
    audit.record(table, "orphan_account_id", "quarantined", int(orphan_mask.sum()))

    # Ensure customer_id matches parent account's owner
    expected_cid = out["account_id"].map(account_to_customer)
    mismatch_mask = out["customer_id"] != expected_cid
    if mismatch_mask.any():
        out.loc[mismatch_mask, "customer_id"] = expected_cid[mismatch_mask]
    audit.record(table, "customer_id_account_mismatch", "aligned_to_account", int(mismatch_mask.sum()))

    # 4. Null / negative amounts -> quarantine (never fabricate money)
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
    null_amt_mask = out["amount"].isna()
    if null_amt_mask.any():
        q = out.loc[null_amt_mask].copy()
        q["quarantine_reason"] = "null_amount"
        quarantine_parts.append(q)
        out = out.loc[~null_amt_mask].copy()
    audit.record(table, "null_amount", "quarantined", int(null_amt_mask.sum()))

    neg_amt_mask = out["amount"] < 0
    if neg_amt_mask.any():
        q = out.loc[neg_amt_mask].copy()
        q["quarantine_reason"] = "negative_amount"
        quarantine_parts.append(q)
        out = out.loc[~neg_amt_mask].copy()
    audit.record(table, "negative_amount", "quarantined", int(neg_amt_mask.sum()))

    # 5. Parse & validate transaction_date -> quarantine unparseable/future/old dates
    parsed_dt, mixed_count = _parse_mixed_dates(out["transaction_date"])
    audit.record(table, "mixed_format_transaction_date", "standardized_iso", mixed_count)

    unparseable_mask = parsed_dt.isna()
    future_mask = parsed_dt.notna() & (parsed_dt > snapshot_dt)
    old_mask = parsed_dt.notna() & (parsed_dt < min_txn_dt)

    for mask, reason in [
        (unparseable_mask, "unparseable_transaction_date"),
        (future_mask, "future_transaction_date"),
        (old_mask, "implausibly_old_transaction_date"),
    ]:
        count = int(mask.sum())
        if count:
            q = out.loc[mask].copy()
            q["quarantine_reason"] = reason
            quarantine_parts.append(q)
        audit.record(table, reason, "quarantined", count)

    bad_dt_mask = unparseable_mask | future_mask | old_mask
    out = out.loc[~bad_dt_mask].copy()
    out["transaction_date"] = parsed_dt.loc[~bad_dt_mask].dt.strftime("%Y-%m-%d")

    # 6. Normalize status and channel casing/whitespace
    status_map = {"posted": "Posted", "reversed": "Reversed", "failed": "Failed"}
    channel_map = {
        "ach": "ACH",
        "mobile app": "Mobile App",
        "online": "Online",
        "branch": "Branch",
        "atm": "ATM",
        "phone": "Phone",
    }
    for col, mapping in [("status", status_map), ("channel", channel_map)]:
        cur = out[col].astype("string")
        cleaned = cur.str.strip().str.lower().map(mapping).fillna("Unknown")
        changed = int((cur.notna() & (cur != cleaned)).sum())
        out[col] = cleaned
        audit.record(table, f"{col}_whitespace_or_case", "normalized", changed)

    out["transaction_type"] = out["transaction_type"].astype("string").str.strip()
    out["direction"] = out["direction"].astype("string").str.strip().str.upper()
    out["amount"] = out["amount"].round(2)

    out = out.sort_values("transaction_id").reset_index(drop=True)
    quarantine = pd.concat(quarantine_parts, ignore_index=True) if quarantine_parts else pd.DataFrame()
    audit.logger.info(
        f"[{table}] Finished: {len(out):,} clean rows, {len(quarantine):,} quarantined "
        f"(net removed {raw_count - len(out):,})."
    )
    return out, quarantine


def run_cleaning() -> Dict[str, Any]:
    logger = _setup_logger()
    audit = AuditTracker(logger)

    raw_customers = pd.read_csv(config.RAW_DIR / "customers.csv", dtype={"join_date": "string"})
    raw_accounts = pd.read_csv(config.RAW_DIR / "accounts.csv", dtype={"opened_date": "string"})
    raw_transactions = pd.read_csv(
        config.RAW_DIR / "transactions.csv", dtype={"transaction_date": "string"}
    )

    clean_cust, q_cust = clean_customers(raw_customers, audit)
    valid_cids = set(clean_cust["customer_id"].tolist())

    clean_acct, q_acct = clean_accounts(raw_accounts, valid_cids, audit)
    acct_to_cust = dict(zip(clean_acct["account_id"], clean_acct["customer_id"]))

    clean_txn, q_txn = clean_transactions(raw_transactions, acct_to_cust, audit)

    clean_cust.to_csv(config.CLEANED_DIR / "customers_clean.csv", index=False)
    clean_acct.to_csv(config.CLEANED_DIR / "accounts_clean.csv", index=False)
    clean_txn.to_csv(config.CLEANED_DIR / "transactions_clean.csv", index=False)

    q_cust.to_csv(config.CLEANED_DIR / "quarantine_customers.csv", index=False)
    q_acct.to_csv(config.CLEANED_DIR / "quarantine_accounts.csv", index=False)
    q_txn.to_csv(config.CLEANED_DIR / "quarantine_transactions.csv", index=False)

    report = {
        "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "row_summary": {
            "customers": {
                "raw": int(len(raw_customers)),
                "clean": int(len(clean_cust)),
                "quarantined": int(len(q_cust)),
                "dropped_duplicates": int(len(raw_customers) - len(clean_cust) - len(q_cust)),
            },
            "accounts": {
                "raw": int(len(raw_accounts)),
                "clean": int(len(clean_acct)),
                "quarantined": int(len(q_acct)),
                "dropped_duplicates": int(len(raw_accounts) - len(clean_acct) - len(q_acct)),
            },
            "transactions": {
                "raw": int(len(raw_transactions)),
                "clean": int(len(clean_txn)),
                "quarantined": int(len(q_txn)),
                "dropped_duplicates": int(len(raw_transactions) - len(clean_txn) - len(q_txn)),
            },
        },
        "audit_entries": audit.entries,
    }
    config.CLEANING_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info(f"Saved cleaning audit report to {config.CLEANING_REPORT_PATH}")
    return report


def main() -> None:
    run_cleaning()


if __name__ == "__main__":
    main()
