"""The 'Real data' tab. Reads small files written by real_data/train.py."""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

FOLDER = Path(__file__).resolve().parent.parent / "real_data" / "dashboard_data"


def render_real_data() -> None:
    st.subheader("Balance-decline prediction on real bank data")
    st.warning(
        "This predicts **balance decline** (average balance falling 30% or more in the next "
        "6 months), **not confirmed churn**. Data: anonymised Czech bank records from the 1990s "
        "(PKDD'99). Sidebar filters do not apply here."
    )
    if not (FOLDER / "comparison.csv").exists():
        st.info("Run `python train.py` inside `real_data/` to create the results.")
        return
    model = (FOLDER / "model.txt").read_text()

    st.markdown("**Rules vs. models** (tested on the June 1998 cut-off)")
    res = pd.read_csv(FOLDER / "comparison.csv")
    for col in ["churners_in_top10", "precision_in_top10"]:
        res[col] = (res[col] * 100).round(1).astype(str) + "%"
    res.columns = ["Method", "Declines caught in top 10%", "Precision in top 10%",
                   "Average precision", "ROC AUC"]
    st.dataframe(res, hide_index=True, use_container_width=True)
    st.caption("The random forest ranks accounts better overall, but its lead over the rules "
               "in the top 10% is not clearly significant.")

    st.markdown("**Features that mattered most**")
    names = {
        "balance_trend": "Balance trend (3-month vs 6-month average)",
        "last_vs_avg": "Latest balance vs 6-month average",
        "last_balance": "Latest balance",
        "avg_balance_3m": "Average balance, 3 months",
        "avg_balance_6m": "Average balance, 6 months",
        "min_balance_6m": "Lowest balance, 6 months",
    }
    imp = pd.read_csv(FOLDER / "importance.csv")
    imp["feature"] = imp.feature.map(lambda f: names.get(f, f.replace("_", " ")))
    fig = px.bar(imp.sort_values("importance"), x="importance", y="feature", orientation="h",
                 labels={"importance": "Drop in average precision when shuffled", "feature": ""})
    st.plotly_chart(fig, use_container_width=True)

    st.markdown(f"**Top 20 accounts by risk** ({model}, as of 30 June 1998)")
    top = pd.read_csv(FOLDER / "top_accounts.csv")
    table = pd.DataFrame({
        "Account": top.account_id,
        "Model score": top.score.round(2),
        "Latest balance (CZK)": top.last_balance.round(0),
        "6-month average (CZK)": top.avg_balance_6m.round(0),
        "Recent vs 6-month average": (top.balance_trend * 100).round(0).astype(int).astype(str) + "%",
        "Declined afterwards?": top.churned.map({1: "Yes", 0: "No"}),
    })
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.caption(f"{int(top.churned.sum())} of these 20 went on to decline. The last column was "
               "not known to the model; it is shown to check the predictions.")

    account = st.selectbox("Balance trend for account", top.account_id)
    trend = pd.read_csv(FOLDER / "balance_trend.csv")
    fig = px.line(trend[trend.account_id == account], x="month", y="avg_balance", markers=True,
                  labels={"month": "Month (1998)", "avg_balance": "Average balance (CZK)"})
    fig.update_xaxes(type="category")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Monthly average of balances recorded after each transaction.")
