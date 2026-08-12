# Runbook: Model Rollback and Emergency Redeploy

## Symptoms
- Alert: `ModelDriftDetected`
- Sudden drop in prediction win_rate (>15% vs baseline)
- Increased prediction latency or errors
- User complaints about prediction quality

## Impact
- Incorrect trading signals
- Financial losses for users following predictions
- Reputational damage

## Immediate Actions

### 1. Assess Severity
Check current model performance:
```bash
curl -s http://api-server/api/v1/market-summary | jq '.avg_confidence, .win_rate'
```

Compare with baseline (30-day average).

### 2. If Critical (Win Rate < 30% or Error Rate > 5%)
**IMMEDIATELY ROLLBACK TO PREVIOUS MODEL VERSION**

#### Option A: Kubernetes Rollback (Blue/Green)
```bash
# Switch traffic back to blue (previous stable version)
kubectl patch service alphalens-primary \
  -p '{"spec":{"selector":{"track":"blue"}}}'

# Verify rollback
curl -s http://api-server/api/v1/predict/NABIL | jq '.meta.model_version'
```

#### Option B: Model Registry Rollback
```bash
# List available model versions
curl -s http://api-server/api/v1/models | jq '.[] | {version, metrics}'

# Promote previous stable version
curl -X POST http://api-server/api/v1/models/promote \
  -H "Content-Type: application/json" \
  -d '{"version": "v0.2.1", "environment": "production"}'
```

### 3. Notify Stakeholders
- Alert product team via Slack #alerts-prediction-quality
- Update status page if user-facing impact
- Notify on-call ML engineer

## Root Cause Analysis

### Check Data Quality
```sql
-- Check for anomalous input data
SELECT symbol, timestamp, close, volume
FROM ohlcv
WHERE timestamp > NOW() - INTERVAL '7 days'
ORDER BY timestamp DESC
LIMIT 100;
```

### Check Feature Drift
```python
from app.governance.drift import check_feature_drift
report = check_feature_drift(reference_period='30d', comparison_period='7d')
print(report.summary())
```

### Review Recent Changes
1. Check recent deployments: `kubectl rollout history deployment/alphalens-blue`
2. Review model registry for recent promotions
3. Check parameter registry for weight changes

## Resolution Paths

### Scenario A: Bad Model Deployment
If recent model deployment caused issue:
1. Keep rolled-back version running
2. Investigate model training data and features
3. Retrain model with corrected data
4. Run validation tests before redeploying

### Scenario B: Data Distribution Shift
If market regime change caused drift:
1. Document regime change characteristics
2. Retrain model with recent data emphasizing new regime
3. Consider ensemble approach with multiple models
4. Adjust feature engineering for new regime

### Scenario C: Parameter Misconfiguration
If incorrect parameter weights:
1. Review parameter audit log:
   ```bash
   curl -s http://api-server/api/v1/parameters/audit | jq
   ```
2. Restore previous parameter values
3. Document who made change and why

## Validation After Fix

### 1. Run Canary Tests
```bash
# Deploy to canary environment
kubectl apply -f k8s/deployment-canary.yaml

# Run validation suite
pytest tests/canary/test_predictions.py -v
```

### 2. Monitor Metrics
- Prediction latency P95 < 200ms
- Win rate stabilizing
- Confidence distribution normal
- No increase in error rate

### 3. Gradual Traffic Shift
If using canary:
```bash
# Shift 10% traffic
kubectl set traffic-split alphalens-primary --canary=10

# Monitor for 1 hour
# If stable, increase to 50%, then 100%
```

## Post-Incident

1. **Document Incident**
   - Timeline of events
   - Root cause
   - Actions taken
   - Impact assessment

2. **Update Processes**
   - Improve model validation gates
   - Add automated rollback triggers
   - Enhance monitoring/detection

3. **Preventive Measures**
   - Implement shadow mode for new models
   - Add A/B testing framework
   - Schedule regular model performance reviews

---

# Escalation Path
- L1: On-call ML engineer
- L2: Head of Data Science
- L3: CTO (for significant financial impact)

# Related Documents
- [Model Governance Policy](../governance/model-policy.md)
- [Retraining Pipeline](retraining.md)
- [Incident Response](incident-response.md)
