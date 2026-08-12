"""
Phase 4: API Routes for Predictions
Endpoints: predict, prediction-history, market-summary, top-predictions
"""
from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from datetime import datetime

router = APIRouter()

@router.get("/predict/{symbol}", response_model=dict, tags=["Predictions"])
async def api_get_prediction(
    symbol: str,
    horizon: int = Query(5, ge=1, le=30),
    mode: str = Query("hybrid", pattern="^(rule|ml|statistical|hybrid|ensemble)$"),
    refresh: bool = Query(False)
):
    """Get canonical prediction JSON for a symbol"""
    # In production: Call Phase 3 predictor.aggregate_signals_for_timestamp()
    # Check cache first: Redis key prediction:{symbol}:{horizon}:{mode}
    
    return {
        "symbol": symbol,
        "timestamp": datetime.utcnow().isoformat(),
        "prediction_horizon_days": horizon,
        "direction": "bullish",
        "confidence": 0.82,
        "score": 72,
        "signals": {
            "trend": {"value": "up", "weight": 0.3, "evidence": ["ema50>ema200", "sma20>close"]},
            "momentum": {"value": "bullish", "weight": 0.25, "evidence": ["rsi14=64", "macd>signal"]},
            "patterns": [{"name": "BullishEngulfing", "confidence": 0.7}],
            "volume": {"value": "confirming", "weight": 0.15, "evidence": ["obv rising", "cmf>0"]},
            "volatility": {"atr": 12.5, "bollinger_width": 0.042}
        },
        "targets": {"near": 560.0, "mid": 575.0, "far": 600.0},
        "risk": {"stop_loss": 540.0, "position_size_pct": 1.2},
        "explainability": {"feature_weights": {"rsi_14": 0.18, "macd": 0.15, "pattern_HnS": 0.12}},
        "meta": {
            "model_version": "v0.3-rule-hybrid",
            "engine_mode": mode,
            "data_version": f"ingest-{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}"
        }
    }

@router.get("/prediction-history/{symbol}", response_model=List[dict], tags=["Predictions"])
async def api_get_prediction_history(
    symbol: str,
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    horizon: int = Query(5, ge=1, le=30)
):
    """Get time series of predictions for charting/backtesting"""
    # In production: Query DB table 'predictions'
    now = datetime.utcnow()
    return [
        {
            "symbol": symbol,
            "timestamp": (now.replace(hour=h, minute=0)).isoformat(),
            "prediction_horizon_days": horizon,
            "direction": "bullish" if h % 3 == 0 else "neutral",
            "confidence": 0.7 + (h % 10) * 0.02,
            "score": 70 + h,
            "targets": {"near": 560.0 + h, "mid": 575.0 + h, "far": 600.0 + h}
        }
        for h in range(24)
    ]

@router.get("/market-summary", response_model=dict, tags=["Predictions"])
async def api_get_market_summary(horizon: int = Query(5, ge=1, le=30)):
    """Get aggregated market-wide prediction summary"""
    # In production: Aggregate Phase 3 predictions across all symbols
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "tracked_instruments": 100,
        "advancing": 60,
        "declining": 30,
        "unchanged": 10,
        "avg_confidence": 0.55,
        "top_predictions": [
            {"symbol": "YMHL", "confidence": 0.90, "direction": "bullish"},
            {"symbol": "WNLB", "confidence": 0.88, "direction": "bullish"},
            {"symbol": "NABIL", "confidence": 0.82, "direction": "bullish"}
        ],
        "sector_distribution": {
            "Banking": {"advancing": 15, "declining": 5},
            "Manufacturing": {"advancing": 10, "declining": 8}
        }
    }

@router.get("/top-predictions", response_model=List[dict], tags=["Predictions"])
async def api_get_top_predictions(
    limit: int = Query(10, ge=1, le=50),
    horizon: int = Query(5, ge=1, le=30)
):
    """Get top N predictions by confidence"""
    # In production: Query DB ordered by confidence DESC
    return [
        {"symbol": f"SYM{i}", "confidence": 0.95 - i*0.05, "direction": "bullish", "score": 95-i*5}
        for i in range(limit)
    ]
