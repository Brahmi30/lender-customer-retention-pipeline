-- Singular dbt test: fail if any risk score is out of [0, 100]
-- or if risk_segment thresholds disagree with churn_risk_score.

select
    customer_id,
    churn_risk_score,
    risk_segment,
    primary_risk_driver
from {{ ref('mart_customer_churn_risk') }}
where churn_risk_score < 0
   or churn_risk_score > 100
   or (risk_segment = 'Critical' and churn_risk_score < 70)
   or (risk_segment = 'High' and (churn_risk_score < 50 or churn_risk_score >= 70))
   or (risk_segment = 'Medium' and (churn_risk_score < 28 or churn_risk_score >= 50))
   or (risk_segment = 'Low' and churn_risk_score >= 28)
   or (risk_segment = 'Low' and primary_risk_driver != 'Low Risk / Healthy')
   or (risk_segment != 'Low' and primary_risk_driver = 'Low Risk / Healthy')
