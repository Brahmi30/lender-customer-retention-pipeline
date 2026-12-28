"""Interactive Streamlit dashboard for the Lender Customer Retention Pipeline.

Run with:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config
from real_data_tab import render_real_data


st.set_page_config(
    page_title="Lender Customer Retention Dashboard",
    page_icon="🏦",
    layout="wide",
)

SEGMENT_ORDER = ["Critical", "High", "Medium", "Low"]
SEGMENT_COLORS = {
    "Critical": "#d62728",
    "High": "#ff7f0e",
    "Medium": "#f0c929",
    "Low": "#2ca02c",
}


@st.cache_data(ttl=60)
def load_data():
    if not config.DUCKDB_PATH.exists():
        return None
    con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    try:
        mart = con.execute("SELECT * FROM main_marts.mart_customer_churn_risk").df()
        monthly = con.execute(
            "SELECT * FROM main_intermediate.int_customer_monthly_activity ORDER BY customer_id, txn_month"
        ).df()
        accounts = con.execute("SELECT * FROM main_marts.fct_account_activity").df()
        audit_log = con.execute("SELECT * FROM raw.cleaning_audit_log").df()
        row_summary = con.execute("SELECT * FROM raw.cleaning_row_summary").df()
        rec_path = config.OUTPUTS_DIR / "reconciliation_report.csv"
        reconciliation = pd.read_csv(rec_path) if rec_path.exists() else pd.DataFrame()
        return {
            "mart": mart,
            "monthly": monthly,
            "accounts": accounts,
            "audit_log": audit_log,
            "row_summary": row_summary,
            "reconciliation": reconciliation,
        }
    finally:
        con.close()


def main() -> None:
    st.title("Lender Customer Retention Dashboard")
    st.info(
        "**Synthetic Data Notice:** Except for the *Real data* tab, all customer, account, "
        "and transaction records are 100% synthetic (fixed seed `42`) with intentionally built-in risk patterns "
        "and data quality defects for portfolio demonstration. Results illustrate pipeline "
        "capabilities rather than real bank performance."
    )

    data = load_data()
    if data is None:
        st.error(
            f"Warehouse not found at `{config.DUCKDB_PATH}`. "
            "Run `python src/run_pipeline.py` first."
        )
        return

    mart = data["mart"].copy()

    # Sidebar filters
    st.sidebar.header("Filter Portfolio")
    selected_segments = st.sidebar.multiselect(
        "Risk Segment",
        options=SEGMENT_ORDER,
        default=SEGMENT_ORDER,
    )
    all_drivers = sorted(mart["primary_risk_driver"].unique().tolist())
    selected_drivers = st.sidebar.multiselect(
        "Primary Risk Driver",
        options=all_drivers,
        default=all_drivers,
    )
    all_regions = sorted(mart["region"].unique().tolist())
    selected_regions = st.sidebar.multiselect(
        "Region",
        options=all_regions,
        default=all_regions,
    )
    all_credit = sorted(mart["credit_score_band"].unique().tolist())
    selected_credit = st.sidebar.multiselect(
        "Credit Score Band",
        options=all_credit,
        default=all_credit,
    )

    filtered = mart[
        mart["risk_segment"].isin(selected_segments)
        & mart["primary_risk_driver"].isin(selected_drivers)
        & mart["region"].isin(selected_regions)
        & mart["credit_score_band"].isin(selected_credit)
    ].copy()

    if filtered.empty:
        st.warning("No customers match the selected filters.")
        return

    # Headline KPIs
    total_cust = len(filtered)
    at_risk_df = filtered[filtered["risk_segment"].isin(["Critical", "High"])]
    at_risk_cnt = len(at_risk_df)
    at_risk_pct = (at_risk_cnt / total_cust * 100) if total_cust else 0.0
    bal_at_risk = filtered["estimated_balance_at_risk"].sum()
    fees_at_risk = at_risk_df["total_fees_90d"].sum()
    avg_score = filtered["churn_risk_score"].mean()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Customers in View", f"{total_cust:,}")
    c2.metric("Critical + High Risk", f"{at_risk_cnt:,}", f"{at_risk_pct:.1f}% of view")
    c3.metric("Est. Balance at Risk", f"${bal_at_risk:,.0f}")
    c4.metric("90d Fees (Crit/High)", f"${fees_at_risk:,.0f}")
    c5.metric("Avg Risk Score", f"{avg_score:.1f} / 100")

    tab_overview, tab_queue, tab_customer, tab_quality, tab_real = st.tabs(
        ["Portfolio Overview", "Action Queue", "Customer Drill-Down", "Data Quality & Reconciliation", "Real data"]
    )

    with tab_overview:
        col_left, col_right = st.columns(2)
        with col_left:
            seg_counts = (
                filtered.groupby("risk_segment", as_index=False)
                .agg(customers=("customer_id", "count"), balance_at_risk=("estimated_balance_at_risk", "sum"))
            )
            seg_counts["risk_segment"] = pd.Categorical(
                seg_counts["risk_segment"], categories=SEGMENT_ORDER, ordered=True
            )
            seg_counts = seg_counts.sort_values("risk_segment")
            fig_seg = px.bar(
                seg_counts,
                x="risk_segment",
                y="customers",
                color="risk_segment",
                color_discrete_map=SEGMENT_COLORS,
                text_auto=True,
                title="Customers by Risk Segment",
                labels={"risk_segment": "Risk Segment", "customers": "Customers"},
            )
            fig_seg.update_layout(showlegend=False)
            st.plotly_chart(fig_seg, use_container_width=True)

        with col_right:
            driver_df = (
                at_risk_df.groupby("primary_risk_driver", as_index=False)
                .agg(
                    customers=("customer_id", "count"),
                    balance_at_risk=("estimated_balance_at_risk", "sum"),
                )
                .sort_values("balance_at_risk", ascending=True)
            )
            if not driver_df.empty:
                fig_drv = px.bar(
                    driver_df,
                    x="balance_at_risk",
                    y="primary_risk_driver",
                    orientation="h",
                    text_auto="$.2s",
                    title="Critical & High Risk: Est. Balance at Risk by Driver",
                    labels={
                        "balance_at_risk": "Est. Balance at Risk ($)",
                        "primary_risk_driver": "Primary Risk Driver",
                    },
                )
                st.plotly_chart(fig_drv, use_container_width=True)
            else:
                st.info("No Critical or High risk customers in the current filter selection.")

        col_l2, col_r2 = st.columns(2)
        with col_l2:
            reg_df = (
                filtered.groupby(["region", "risk_segment"], as_index=False)
                .agg(balance_at_risk=("estimated_balance_at_risk", "sum"))
            )
            fig_reg = px.bar(
                reg_df,
                x="region",
                y="balance_at_risk",
                color="risk_segment",
                color_discrete_map=SEGMENT_COLORS,
                category_orders={"risk_segment": SEGMENT_ORDER},
                title="Balance at Risk by Region & Segment",
                labels={"balance_at_risk": "Est. Balance at Risk ($)", "region": "Region"},
            )
            st.plotly_chart(fig_reg, use_container_width=True)

        with col_r2:
            fig_scat = px.scatter(
                filtered,
                x="activity_change_pct",
                y="total_fees_90d",
                color="risk_segment",
                color_discrete_map=SEGMENT_COLORS,
                category_orders={"risk_segment": SEGMENT_ORDER},
                hover_data=["customer_id", "primary_risk_driver", "churn_risk_score", "estimated_balance_at_risk"],
                title="90d Fee Charges vs. Q2-vs-Q1 Activity Change (%)",
                labels={
                    "activity_change_pct": "Activity Change Q2 vs Q1 (%)",
                    "total_fees_90d": "Total Fees (Last 90d, $)",
                },
                opacity=0.72,
            )
            st.plotly_chart(fig_scat, use_container_width=True)

    with tab_queue:
        st.subheader("Prioritized Retention Outreach Queue")
        st.caption(
            "Sorted by estimated balance at risk and churn risk score. "
            "Export this table to feed CRM outreach or an A/B holdout experiment."
        )
        queue_cols = [
            "customer_id",
            "full_name",
            "region",
            "credit_score_band",
            "risk_segment",
            "churn_risk_score",
            "primary_risk_driver",
            "deposit_balance",
            "total_lending_balance",
            "estimated_balance_at_risk",
            "total_fees_90d",
            "failed_loan_payments_90d",
            "activity_change_pct",
            "recommended_action",
        ]
        queue_df = (
            filtered[filtered["risk_segment"].isin(["Critical", "High", "Medium"])][queue_cols]
            .sort_values(["estimated_balance_at_risk", "churn_risk_score"], ascending=[False, False])
            .reset_index(drop=True)
        )
        st.dataframe(queue_df.head(200), use_container_width=True)
        csv_bytes = queue_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download Outreach Queue (CSV)",
            data=csv_bytes,
            file_name="retention_outreach_queue.csv",
            mime="text/csv",
        )

    with tab_customer:
        st.subheader("Customer Risk Profile & Monthly Activity")
        sorted_ids = (
            filtered.sort_values("churn_risk_score", ascending=False)["customer_id"].tolist()
        )
        chosen_id = st.selectbox("Select Customer ID", options=sorted_ids)
        cust_row = mart[mart["customer_id"] == chosen_id].iloc[0]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Risk Segment", cust_row["risk_segment"], f"Score {cust_row['churn_risk_score']:.1f}")
        m2.metric("Primary Driver", cust_row["primary_risk_driver"])
        m3.metric("Balance at Risk", f"${cust_row['estimated_balance_at_risk']:,.2f}")
        m4.metric("90d Fees / Failed Loan Pmts", f"${cust_row['total_fees_90d']:,.2f} / {int(cust_row['failed_loan_payments_90d'])}")

        st.success(f"**Recommended Action:** {cust_row['recommended_action']}")

        cust_monthly = data["monthly"][data["monthly"]["customer_id"] == chosen_id].copy()
        col_a, col_b = st.columns(2)
        with col_a:
            fig_m1 = px.line(
                cust_monthly,
                x="txn_month",
                y=["txn_count", "rolling_3m_avg_txn_count"],
                markers=True,
                title=f"Monthly Transactions & 3M Rolling Avg ({chosen_id})",
                labels={"value": "Transactions", "txn_month": "Month", "variable": "Metric"},
            )
            st.plotly_chart(fig_m1, use_container_width=True)
        with col_b:
            fig_m2 = px.bar(
                cust_monthly,
                x="txn_month",
                y="fee_amount",
                title=f"Monthly Posted Fees ({chosen_id})",
                labels={"fee_amount": "Fees ($)", "txn_month": "Month"},
            )
            st.plotly_chart(fig_m2, use_container_width=True)

        st.markdown("**Customer Accounts**")
        cust_accts = data["accounts"][data["accounts"]["customer_id"] == chosen_id]
        st.dataframe(
            cust_accts[
                [
                    "account_id",
                    "account_type",
                    "status",
                    "current_balance",
                    "interest_rate_apr",
                    "remaining_term_months",
                    "autopay_enabled",
                    "is_high_apr_refi_candidate",
                    "fee_count_recent_90d",
                    "failed_loan_pmt_recent_90d",
                ]
            ],
            use_container_width=True,
        )

    with tab_quality:
        st.subheader("Pandas Cleaning Audit Log")
        st.dataframe(data["row_summary"], use_container_width=True)
        st.dataframe(
            data["audit_log"].sort_values(["table", "rows_affected"], ascending=[True, False]),
            use_container_width=True,
        )

        st.subheader("Source-to-Mart SQL Reconciliation")
        rec_df = data["reconciliation"]
        if not rec_df.empty:
            pass_cnt = int((rec_df["status"] == "PASS").sum())
            st.caption(f"Reconciliation status: **{pass_cnt} / {len(rec_df)} checks PASS**")
            st.dataframe(rec_df, use_container_width=True)
        else:
            st.info("Run `python src/run_analysis.py` to generate reconciliation results.")

    with tab_real:
        render_real_data()


if __name__ == "__main__":
    main()
