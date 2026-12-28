# Bank Manager One-Page Summary: Customer Retention Findings

> **Synthetic Data Notice:** All figures below come from **100% synthetic data** (2,000 customers, 5,185 clean accounts, 202,294 clean transactions over Jul 2025 – Jun 2026, seed `42`). Behavioral patterns are intentionally built in to test this analytics pipeline. Treat dollar amounts as illustrative proof-of-concept outputs, not real bank balances.

## What We Found (Snapshot: June 30, 2026)

Out of **2,000 customers** holding **\$136.4M** in total balances (\$46.0M deposits, \$90.4M loans/cards), the scoring pipeline flags **950 customers (47.5%)** as **Critical or High risk** representing **\$56.1M** in estimated balance at risk and **\$63,988** in fees charged over the last 90 days. *(Note: this share is intentionally elevated by synthetic test archetypes; a real retail bank typically sees 2–10% quarterly attrition risk.)*

- **Low Risk:** 968 customers (48.4%) — avg score 2.9, \$0 flagged balance at risk
- **Medium Risk:** 82 customers (4.1%) — avg score 40.3, \$100K est. balance at risk
- **High Risk:** 145 customers (7.3%) — avg score 61.4, \$17.9M est. balance at risk
- **Critical Risk:** 805 customers (40.3%) — avg score 80.1, \$38.2M est. balance at risk

## Why Customers Are Flagged & What to Do

| Primary Reason | Critical + High Customers | Est. Balance at Risk | Clear Signal | Recommended Bank Action |
|---|---:|---:|---|---|
| **Rate / Refinance Risk** | 276 | \$42.0M (74.8%) | Prime/Super-Prime borrowers holding loans above market benchmark APR | Proactive retention refinance or rate-match offer before payoff runoff |
| **Fee Friction** | 272 | \$5.8M (10.4%) | Avg \$173–\$201 in 90-day fees (overdraft/maintenance) & dispute refunds | One-time goodwill fee credit + move to low-fee tier & low-balance alerts |
| **Quiet Disengagement** | 320 | \$5.4M (9.7%) | Activity dropped **84–86%** Q2 vs. Q1 with near-zero fees | Win-back check-in + direct-deposit or card-spend cashback incentive |
| **Payment Stress** | 82 | \$2.9M (5.1%) | Avg 0.5–1.9 failed loan payments & \$100–\$147 fees in 90 days | Immediate outreach: due-date shift, payment plan, autopay & fee pause |

**Highest-priority insight:** Almost **three-quarters (\$42.0M) of balance at risk sits with 276 Rate / Refinance Risk borrowers**, even though they are fewer than one-third of flagged accounts. Meanwhile, **320 quietly disengaging customers** show no fee complaints—so call-center teams would miss them without transaction trend monitoring.

## How to Measure Whether Retention Actions Worked

Never launch retention offers to 100% of flagged customers at once—without a comparison group, you cannot tell whether saves came from your outreach or would have stayed anyway.

1. **Randomized Holdout Test (80 / 20 Split):** Within each `(primary_risk_driver, risk_segment)` bucket, randomly assign **80%** to receive the outreach offer (**Treatment**) and hold back **20%** to receive standard service only (**Control**). Keep *Payment Stress* hardship requests exempt from holdout where customer protection applies.
2. **Primary Success Metrics (measured at 90 days post-outreach):**
   - **Retention / Non-Attrition Rate:** % of customers keeping their primary account/loan open vs. Control.
   - **Net Retained Balance:** Difference in ending deposit + loan balance (Treatment minus Control).
   - **Refinance Save Rate** (for Rate Risk): % of contacted borrowers who stay via internal refi instead of external payoff.
3. **Secondary & Operational Metrics:** Failed loan payment rate (Payment Stress), repeat overdraft/fee count and dispute calls (Fee Friction), active transaction reactivation (Quiet Disengagement), and offer uptake rate.
4. **Financial Guardrails & ROI:** Track total concession cost (rate discounts, fee waivers, cashback) plus staff outreach cost. Measure:
   `Incremental ROI = (Incremental Retained Revenue Margin - Total Offer & Outreach Cost) / Total Offer & Outreach Cost`.
   Monitor **fee-revenue cannibalization**, **credit loss / delinquency rate**, and **false-positive complaints**.
5. **Readout Cadence:** Check contact & opt-out rates at Day 14, early behavior shift at Day 30, and formal lift significance (difference-in-means / confidence intervals) at Day 90 before scaling any play bank-wide.
