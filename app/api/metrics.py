"""
Phase 4: Prometheus Metrics Instrumentation
"""
from fastapi import FastAPI, Request
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import time
import functools

# Metrics definitions
HTTP_REQUESTS_TOTAL = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['endpoint', 'method', 'status']
)

PREDICTION_REQUESTS_TOTAL = Counter(
    'prediction_requests_total',
    'Total prediction API requests',
    ['horizon', 'mode']
)

PREDICTION_LATENCY = Histogram(
    'prediction_latency_seconds',
    'Prediction API latency in seconds',
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
)

CACHE_HITS_TOTAL = Counter(
    'cache_hits_total',
    'Total cache hits',
    ['cache_type']
)

CACHE_MISSES_TOTAL = Counter(
    'cache_misses_total',
    'Total cache misses',
    ['cache_type']
)

WS_CONNECTIONS_TOTAL = Counter(
    'ws_connections_total',
    'Total WebSocket connections'
)

WS_MESSAGES_SENT_TOTAL = Counter(
    'ws_messages_sent_total',
    'Total WebSocket messages sent'
)

SIMULATIONS_RUN_TOTAL = Counter(
    'simulations_run_total',
    'Total scenario simulations run',
    ['scenario']
)

SIMULATOR_LATENCY = Histogram(
    'simulator_latency_seconds',
    'Scenario simulator latency in seconds',
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0)
)

BACKTEST_RUNS_TOTAL = Counter(
    'backtest_runs_total',
    'Total backtest runs'
)

ORCHESTRATOR_JOBS_RUNNING = Gauge(
    'orchestrator_jobs_running',
    'Number of currently running orchestrator jobs',
    ['task_type']
)

def setup_metrics(app: FastAPI):
    """Setup Prometheus metrics endpoint and middleware"""
    
    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        duration = time.time() - start_time
        
        # Record HTTP request metrics
        endpoint = request.url.path.split('/')[1] if len(request.url.path) > 1 else "root"
        HTTP_REQUESTS_TOTAL.labels(
            endpoint=endpoint,
            method=request.method,
            status=response.status_code
        ).inc()
        
        return response
    
    @app.get("/metrics")
    async def metrics_endpoint():
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
    
    # Helper functions for instrumentation
    app.state.metrics = {
        "prediction_requests": PREDICTION_REQUESTS_TOTAL,
        "prediction_latency": PREDICTION_LATENCY,
        "cache_hits": CACHE_HITS_TOTAL,
        "cache_misses": CACHE_MISSES_TOTAL,
        "ws_connections": WS_CONNECTIONS_TOTAL,
        "ws_messages": WS_MESSAGES_SENT_TOTAL,
        "simulations": SIMULATIONS_RUN_TOTAL,
        "simulator_latency": SIMULATOR_LATENCY,
        "backtests": BACKTEST_RUNS_TOTAL,
        "orchestrator_jobs": ORCHESTRATOR_JOBS_RUNNING
    }

def instrument_prediction_request(horizon: str, mode: str):
    """Decorator to instrument prediction API calls"""
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            PREDICTION_REQUESTS_TOTAL.labels(horizon=horizon, mode=mode).inc()
            with PREDICTION_LATENCY.time():
                return await func(*args, **kwargs)
        return wrapper
    return decorator

def record_cache_hit(cache_type: str):
    """Record a cache hit"""
    CACHE_HITS_TOTAL.labels(cache_type=cache_type).inc()

def record_cache_miss(cache_type: str):
    """Record a cache miss"""
    CACHE_MISSES_TOTAL.labels(cache_type=cache_type).inc()

def record_simulation(scenario: str, duration: float):
    """Record simulation metrics"""
    SIMULATIONS_RUN_TOTAL.labels(scenario=scenario).inc()
    SIMULATOR_LATENCY.observe(duration)
