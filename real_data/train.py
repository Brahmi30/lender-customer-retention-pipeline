"""Compare hand-written rules, logistic regression and a random forest, split by time."""
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).parent
FEATURES = ["tenure_months", "txn_6m", "txn_3m", "avg_balance_6m", "avg_balance_3m",
            "min_balance_6m", "last_balance", "inflow_6m", "inflow_3m", "outflow_6m",
            "penalties_6m", "days_since_txn", "has_loan", "balance_trend", "txn_trend",
            "inflow_trend", "last_vs_avg"]


def add_trends(d):
    d = d.copy()
    d["balance_trend"] = d.avg_balance_3m.fillna(0) / d.avg_balance_6m
    d["txn_trend"] = d.txn_3m / d.txn_6m
    d["inflow_trend"] = d.inflow_3m / d.inflow_6m.replace(0, np.nan)
    d["last_vs_avg"] = d.last_balance / d.avg_balance_6m
    return d.fillna(0)


def rule_score(d):
    """Hand-written warning signs, fixed before looking at any results."""
    return (35 * (d.balance_trend < 0.85) + 25 * (d.last_vs_avg < 0.6)
            + 20 * (d.txn_trend < 0.4) + 20 * (d.inflow_trend < 0.35)
            + 10 * (d.penalties_6m > 0) + 10 * (d.days_since_txn >= 30)).astype(float)


def top10(y, score, seed=0):
    """Share of churners found in the highest-scored 10% (ties broken at random)."""
    tie = np.random.default_rng(seed).random(len(y))
    k = int(np.ceil(0.1 * len(y)))
    top = np.lexsort((tie, -np.asarray(score)))[:k]
    return np.asarray(y)[top].sum() / np.sum(y), np.asarray(y)[top].mean()


def models():
    return {
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)),
        "Random forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=20,
                                                random_state=42, n_jobs=-1),
    }


def main():
    con = duckdb.connect(str(ROOT / "berka.duckdb"), read_only=True)
    d = add_trends(con.execute("select * from account_snapshots order by snapshot_id").df())
    d["cutoff"] = pd.to_datetime(d.cutoff)

    # Choose the model on an earlier period, so the test period stays untouched
    fit = d[d.cutoff <= "1997-06-30"]
    val = d[d.cutoff == "1997-12-31"]
    val_ap = {n: average_precision_score(val.churned, m.fit(fit[FEATURES], fit.churned)
              .predict_proba(val[FEATURES])[:, 1]) for n, m in models().items()}
    best = max(val_ap, key=val_ap.get)

    train = d[d.cutoff <= "1997-12-31"]
    test = d[d.cutoff == "1998-06-30"]
    y = test.churned.to_numpy()
    scores, fitted = {"Hand-written rules": rule_score(test).to_numpy()}, {}
    for name, m in models().items():
        fitted[name] = m.fit(train[FEATURES], train.churned)
        scores[name] = m.predict_proba(test[FEATURES])[:, 1]

    rows = [{"method": "Random pick (expected)", "churners_in_top10": 0.10,
             "precision_in_top10": y.mean(), "avg_precision": y.mean(), "roc_auc": 0.5}]
    for name, s in scores.items():
        recall, precision = top10(y, s)
        rows.append({"method": name, "churners_in_top10": recall, "precision_in_top10": precision,
                     "avg_precision": average_precision_score(y, s), "roc_auc": roc_auc_score(y, s)})
    res = pd.DataFrame(rows).round(3)

    # Uncertainty of (chosen model - rules), by resampling test accounts
    rng = np.random.default_rng(42)
    diffs = []
    for i in range(1000):
        idx = rng.integers(0, len(y), len(y))
        diffs.append(top10(y[idx], scores[best][idx], i)[0]
                     - top10(y[idx], scores["Hand-written rules"][idx], i)[0])
    low, high = np.percentile(diffs, [2.5, 97.5])

    imp = permutation_importance(fitted[best], test[FEATURES], test.churned,
                                 scoring="average_precision", n_repeats=10, random_state=42)
    top = pd.Series(imp.importances_mean, index=FEATURES).sort_values(ascending=False).head(5)

    report = "\n".join([
        f"Train rows: {len(train)} (churn {train.churned.mean():.1%})",
        f"Test rows (cut-off 1998-06-30): {len(test)}, churners: {y.sum()} ({y.mean():.1%})",
        "Validation average precision: " + ", ".join(f"{k} {v:.3f}" for k, v in val_ap.items()),
        f"Chosen on validation: {best}", "", res.to_string(index=False), "",
        f"Top-10% capture, chosen model minus rules: 95% interval {low:+.1%} to {high:+.1%}",
        "", "Most important features:", top.round(3).to_string()])
    (ROOT / "models" / "results.txt").write_text(report + "\n")
    print(report)

    # Small files for the dashboard, so it runs without the full dataset
    out = ROOT / "dashboard_data"
    out.mkdir(exist_ok=True)
    res.to_csv(out / "comparison.csv", index=False)
    imp_all = pd.Series(imp.importances_mean, index=FEATURES).sort_values(ascending=False)
    imp_all.head(8).rename_axis("feature").reset_index(name="importance").to_csv(
        out / "importance.csv", index=False)
    ranked = test.assign(score=scores[best]).sort_values(
        ["score", "account_id"], ascending=[False, True]).head(20)
    ranked[["account_id", "score", "last_balance", "avg_balance_6m", "balance_trend",
            "churned"]].to_csv(out / "top_accounts.csv", index=False)
    ids = ", ".join(str(int(i)) for i in ranked.account_id)
    con.execute(f"""
        select account_id, strftime(date_trunc('month', trans_date), '%Y-%m') as month,
               round(avg(balance), 2) as avg_balance
        from stg_trans
        where account_id in ({ids})
          and trans_date > date '1998-06-30' - interval 6 month
          and trans_date <= date '1998-06-30'
        group by all order by all""").df().to_csv(out / "balance_trend.csv", index=False)
    (out / "model.txt").write_text(best)


if __name__ == "__main__":
    main()
