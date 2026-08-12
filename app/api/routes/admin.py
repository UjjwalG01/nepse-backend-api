"""
Phase 4 & 5: Admin and Operations API Routes
Endpoints: reset, sync, health, ingestion status, parameter registry, backtest, orchestrator
"""
from fastapi import APIRouter, HTTPException, Query, Body
from typing import List, Optional
from datetime import datetime
import uuid

router = APIRouter()

# --- Admin Wrappers (Phase 1 integration) ---
@router.post("/market/prices/reset", response_model=dict, tags=["Admin"])
async def api_reset_market_prices():
    """Wrapper to Phase 1 reset_market_prices endpoint"""
    # In production: Call Phase 1 ingestion.reset_market_prices()
    # Then invalidate all price caches
    return {"status": "success", "message": "Market prices reset initiated", "timestamp": datetime.utcnow().isoformat()}

@router.post("/stocks/sync", response_model=dict, tags=["Admin"])
async def api_sync_stock_metadata():
    """Wrapper to Phase 1 sync_stock_metadata endpoint"""
    # In production: Call Phase 1 ingestion.sync_stock_metadata()
    # Then invalidate instrument list cache
    return {"status": "success", "message": "Stock metadata sync initiated", "timestamp": datetime.utcnow().isoformat()}

@router.get("/health", response_model=dict, tags=["Admin"])
async def api_health_check():
    """Service health and dependency checks"""
    # In production: Check DB connection, Redis connection, external API status
    return {
        "status": "healthy",
        "service": "alphalens-api",
        "version": "1.0.0",
        "dependencies": {
            "database": "connected",
            "redis": "connected",
            "ingestion_service": "healthy"
        },
        "timestamp": datetime.utcnow().isoformat()
    }

@router.get("/ingestion/status", response_model=dict, tags=["Admin"])
async def api_ingestion_status():
    """Proxy to ingestion service status"""
    # In production: Call Phase 1 monitoring endpoint
    return {
        "last_run": datetime.utcnow().isoformat(),
        "status": "running",
        "symbols_tracked": 100,
        "rows_ingested_last_hour": 5000,
        "errors_last_hour": 0
    }

@router.get("/ingestion/runs", response_model=List[dict], tags=["Admin"])
async def api_ingestion_runs(limit: int = Query(20, le=100)):
    """Get recent ingestion job runs"""
    now = datetime.utcnow()
    return [
        {
            "run_id": f"run-{i}",
            "start_time": (now.replace(minute=i % 60)).isoformat(),
            "end_time": (now.replace(minute=(i+5) % 60)).isoformat(),
            "status": "completed" if i % 3 != 0 else "failed",
            "rows_ingested": 1000 + i * 10
        }
        for i in range(limit)
    ]

# --- Parameter Registry (Phase 5) ---
PARAM_STORE = {}  # In production: Use PostgreSQL

@router.get("/parameters", response_model=List[dict], tags=["Parameters"])
async def api_list_parameters():
    """List all parameter definitions with categories and weights"""
    # In production: Query parameter_registry table
    return [
        {"id": "eps", "name": "Earnings Per Share", "type": "float", "category": "fundamentals", "default_weight": 0.1},
        {"id": "pe_ratio", "name": "P/E Ratio", "type": "float", "category": "fundamentals", "default_weight": 0.08},
        {"id": "rsi_14", "name": "RSI 14-period", "type": "float", "category": "momentum", "default_weight": 0.15}
    ]

@router.post("/parameters", response_model=dict, tags=["Parameters"])
async def api_create_parameter(payload: dict):
    """Create a new parameter definition"""
    param_id = payload.get("id")
    if not param_id:
        raise HTTPException(status_code=400, detail="id is required")
    
    # In production: Insert into parameter_registry with version=1
    PARAM_STORE[param_id] = {**payload, "version": 1, "created_at": datetime.utcnow().isoformat()}
    
    return {"status": "created", "param_id": param_id, "version": 1}

@router.put("/parameters/{param_id}", response_model=dict, tags=["Parameters"])
async def api_update_parameter(param_id: str, payload: dict):
    """Update parameter definition or weight (creates new version)"""
    if param_id not in PARAM_STORE:
        # Simulate update of existing record
        PARAM_STORE[param_id] = {"id": param_id, "version": 1}
    
    old_version = PARAM_STORE[param_id].get("version", 1)
    PARAM_STORE[param_id]["version"] = old_version + 1
    PARAM_STORE[param_id]["updated_at"] = datetime.utcnow().isoformat()
    
    return {"status": "updated", "param_id": param_id, "version": old_version + 1}

@router.post("/parameters/{param_id}/compute", response_model=dict, tags=["Parameters"])
async def api_compute_parameter(param_id: str, symbols: List[str] = Body(...)):
    """Trigger recompute of parameter for specified symbols"""
    # In production: Queue job in orchestrator
    job_id = str(uuid.uuid4())
    return {
        "status": "queued",
        "job_id": job_id,
        "param_id": param_id,
        "symbols_count": len(symbols)
    }

# --- Backtest API (Phase 5) ---
BACKTEST_STORE = {}  # In production: Use PostgreSQL

@router.post("/backtest/run", response_model=dict, tags=["Backtest"])
async def api_run_backtest(payload: dict):
    """Run historical backtest and generate report"""
    symbol = payload.get("symbol")
    strategy = payload.get("strategy")
    
    if not symbol or not strategy:
        raise HTTPException(status_code=400, detail="symbol and strategy are required")
    
    report_id = f"rpt-{uuid.uuid4().hex[:8]}"
    
    # In production: Call Phase 5 backtest.run_backtest() asynchronously
    BACKTEST_STORE[report_id] = {
        "report_id": report_id,
        "symbol": symbol,
        "strategy": strategy,
        "status": "completed",
        "signal_count": 120,
        "win_rate": 0.42,
        "avg_return": 0.015,
        "median_return": 0.01,
        "max_drawdown": 0.25,
        "sharpe_ratio": 1.2
    }
    
    return BACKTEST_STORE[report_id]

@router.get("/backtest/{report_id}", response_model=dict, tags=["Backtest"])
async def api_get_backtest_report(report_id: str):
    """Get backtest report by ID"""
    if report_id not in BACKTEST_STORE:
        raise HTTPException(status_code=404, detail="Report not found")
    return BACKTEST_STORE[report_id]

# --- Orchestrator API (Phase 5) ---
JOB_STORE = {}  # In production: Use PostgreSQL + Redis queue

@router.post("/orchestrator/backfill", response_model=dict, tags=["Orchestrator"])
async def api_schedule_backfill(symbols: List[str] = Body(...), start: str = Body(...), end: str = Body(...)):
    """Schedule a backfill job"""
    job_id = f"job-{uuid.uuid4().hex[:8]}"
    JOB_STORE[job_id] = {
        "job_id": job_id,
        "task_type": "backfill",
        "status": "pending",
        "symbols": symbols,
        "start": start,
        "end": end,
        "created_at": datetime.utcnow().isoformat()
    }
    return {"status": "scheduled", "job_id": job_id}

@router.post("/orchestrator/recompute", response_model=dict, tags=["Orchestrator"])
async def api_schedule_recompute(symbols: List[str] = Body(...), tasks: List[str] = Body(...)):
    """Schedule a recompute job for indicators/patterns"""
    job_id = f"job-{uuid.uuid4().hex[:8]}"
    JOB_STORE[job_id] = {
        "job_id": job_id,
        "task_type": "recompute",
        "status": "pending",
        "symbols": symbols,
        "tasks": tasks,
        "created_at": datetime.utcnow().isoformat()
    }
    return {"status": "scheduled", "job_id": job_id}

@router.get("/orchestrator/jobs", response_model=List[dict], tags=["Orchestrator"])
async def api_list_jobs(status_filter: Optional[str] = Query(None)):
    """List scheduled and running jobs"""
    jobs = list(JOB_STORE.values())
    if status_filter:
        jobs = [j for j in jobs if j["status"] == status_filter]
    return jobs

@router.get("/orchestrator/jobs/{job_id}", response_model=dict, tags=["Orchestrator"])
async def api_get_job_status(job_id: str):
    """Get job status by ID"""
    if job_id not in JOB_STORE:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOB_STORE[job_id]

@router.delete("/orchestrator/jobs/{job_id}", response_model=dict, tags=["Orchestrator"])
async def api_cancel_job(job_id: str):
    """Cancel a pending or running job"""
    if job_id not in JOB_STORE:
        raise HTTPException(status_code=404, detail="Job not found")
    
    JOB_STORE[job_id]["status"] = "cancelled"
    JOB_STORE[job_id]["updated_at"] = datetime.utcnow().isoformat()
    
    return {"status": "cancelled", "job_id": job_id}
