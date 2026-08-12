# Runbook: Ingestion Failure Recovery

## Symptoms
- Alerts: `IngestionDegraded`, `NoDataIngested`
- Dashboard shows ingestion error rate > threshold
- No new data for symbols in last N hours

## Impact
- Predictions may be stale
- Features not updated
- Model performance degradation

## Diagnosis

### 1. Check ingestion service logs
```bash
kubectl logs -l app=ingestion --tail=200 | grep ERROR
```

### 2. Check database connectivity
```bash
kubectl exec -it <pod-name> -- psql $DATABASE_URL -c "SELECT 1"
```

### 3. Check Redis connectivity
```bash
kubectl exec -it <pod-name> -- redis-cli ping
```

### 4. Check API endpoint health
```bash
curl -s http://api-server/api/v1/ingestion/status | jq
```

## Resolution

### Scenario A: Network/API Issue
If the NEPSE API is down or rate-limited:
1. Wait for API recovery
2. Manually trigger backfill once API is available:
   ```bash
   curl -X POST http://api-server/api/v1/orchestrator/backfill \
     -H "Content-Type: application/json" \
     -d '{"symbols":["NABIL","NICA"],"start":"2024-01-01","end":"2024-01-15"}'
   ```

### Scenario B: Database Issue
If DB connection failed:
1. Check DB pod status: `kubectl get pods -l app=postgres`
2. Restart DB if needed: `kubectl rollout restart statefulset/postgres`
3. Verify migrations: `alembic current`
4. Retry failed jobs from orchestrator dashboard

### Scenario C: Memory/CPU Exhaustion
If resource limits hit:
1. Scale up ingestion workers:
   ```bash
   kubectl scale deployment/ingestion --replicas=5
   ```
2. Increase resource limits in deployment.yaml
3. Monitor until backlog cleared

### Scenario D: Code Bug
If recent deployment caused issue:
1. Rollback to previous version:
   ```bash
   kubectl rollout undo deployment/ingestion
   ```
2. Investigate logs for stack traces
3. File bug report with reproduction steps

## Verification
1. Monitor ingestion metrics dashboard
2. Confirm `last_ingestion_timestamp` updating
3. Check prediction freshness
4. Verify no duplicate rows: 
   ```sql
   SELECT symbol, timestamp, COUNT(*) 
   FROM ohlcv 
   GROUP BY symbol, timestamp 
   HAVING COUNT(*) > 1;
   ```

## Post-Incident
1. Document root cause in incident report
2. Update runbook if new scenario discovered
3. Consider adding additional monitoring/alerting
4. Schedule postmortem meeting if P0/P1 incident

---

# Escalation Path
- L1: On-call engineer (PagerDuty)
- L2: Platform team lead
- L3: CTO/VP Engineering (for prolonged outages)

# Related Documents
- [Backfill Procedure](backfill.md)
- [Database Outage Runbook](db-outage.md)
- [Incident Response Policy](incident-response.md)
