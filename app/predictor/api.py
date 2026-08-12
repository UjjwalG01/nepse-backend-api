"""
AlphaLens Predictor - API Module

FastAPI endpoints for prediction engine.
Provides /predict/{symbol}, /market-summary, /prediction-history, and /scenario-simulation.
"""

from fastapi import APIRouter, HTTPException, Query, Body
from typing import Dict, List, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["predictions"])


@router.get("/predict/{symbol}")
async def get_prediction(
    symbol: str,
    horizon: int = Query(default=5, ge=1, le=30, description="Prediction horizon in days"),
    mode: str = Query(default="hybrid", description="Ensemble mode: rule, ml, hybrid, ensemble"),
):
    """
    Get prediction for a specific symbol.
    
    Returns canonical prediction JSON with direction, confidence, targets, risk metrics,
    and explainability information.
    """
    from .predictor import aggregate_signals_for_timestamp
    from .config import CACHE_CONFIG
    
    try:
        # In production: fetch data from Phase 1 and Phase 2
        # For now, return placeholder structure
        
        # Would fetch:
        # - indicators_df from Phase 2
        # - patterns from Phase 2
        # - snapshot from Phase 1
        # - params from Phase 1
        
        config = {
            "horizon_days": horizon,
            "engine_mode": mode,
        }
        
        # Placeholder prediction
        prediction = {
            "symbol": symbol,
            "timestamp": datetime.utcnow().isoformat(),
            "prediction_horizon_days": horizon,
            "direction": "bullish",
            "confidence": 0.72,
            "score": 72,
            "signals": {
                "trend": {"value": "up", "weight": 0.3, "evidence": ["sma20>sma50"]},
                "momentum": {"value": "bullish", "weight": 0.25, "evidence": ["rsi14=62"]},
                "patterns": [],
                "volume": {"value": "confirming", "weight": 0.15, "evidence": ["obv_rising"]},
                "volatility": {"atr": 12.5, "bollinger_width": 0.042},
            },
            "targets": {"near": 560.0, "mid": 575.0, "far": 600.0},
            "risk": {"stop_loss": 540.0, "position_size_pct": 2.1},
            "explainability": {
                "feature_weights": {"trend_score": 0.35, "momentum_score": 0.28},
                "signal_contributions": {"trend": 0.65, "momentum": 0.58},
            },
            "meta": {
                "model_version": "v0.3-rule-hybrid",
                "engine_mode": mode,
                "data_version": f"ingest-{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
                "computation_time_ms": 15.2,
            },
        }
        
        return prediction
        
    except Exception as e:
        logger.error(f"Error generating prediction for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=f"Prediction generation failed: {str(e)}")


@router.get("/market-summary")
async def get_market_summary(
    horizon: int = Query(default=5, ge=1, le=30),
    symbols: Optional[str] = Query(default=None, description="Comma-separated list of symbols"),
):
    """
    Get market-wide summary across multiple symbols.
    
    Returns aggregated counts (advancing/declining), average confidence,
    and top predictions by confidence.
    """
    from .predictor import get_market_summary as market_summary_fn
    
    try:
        # Parse symbols or use default universe
        if symbols:
            symbol_list = [s.strip() for s in symbols.split(",")]
        else:
            # Default NEPSE symbols
            symbol_list = ["NABIL", "NICA", "NIFRA", "NHPC", "NTC", "ODBL", "PRVU", "SBI", "SCB", "UPPER"]
        
        summary = market_summary_fn(
            symbols=symbol_list,
            horizon_days=horizon,
        )
        
        return summary
        
    except Exception as e:
        logger.error(f"Error generating market summary: {e}")
        raise HTTPException(status_code=500, detail=f"Market summary generation failed: {str(e)}")


@router.get("/prediction-history/{symbol}")
async def get_prediction_history(
    symbol: str,
    start: str = Query(..., description="Start date ISO format"),
    end: str = Query(..., description="End date ISO format"),
    horizon: int = Query(default=5, ge=1, le=30),
):
    """
    Get historical predictions for charting and backtesting.
    
    Returns time series of predictions generated for the symbol.
    """
    from .predictor import generate_prediction_series
    
    try:
        predictions = generate_prediction_series(
            symbol=symbol,
            start=start,
            end=end,
            horizon_days=horizon,
        )
        
        return {
            "symbol": symbol,
            "start": start,
            "end": end,
            "count": len(predictions),
            "predictions": predictions,
        }
        
    except Exception as e:
        logger.error(f"Error fetching prediction history for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=f"Prediction history fetch failed: {str(e)}")


@router.post("/scenario-simulation")
async def scenario_simulation(
    symbol: str = Body(..., embed=True),
    horizon: int = Body(default=5),
    scenario_overrides: Dict = Body(...),
):
    """
    Run scenario simulation with weight overrides and macro factors.
    
    Scenario overrides can include:
    - weight_adjustments: Dict of signal group -> weight adjustment
    - volatility_shock: Multiplier for volatility (e.g., 2.0 = 2x volatility)
    - macro_factors: Dict of macro factor impacts (-1.0 to +1.0)
    
    Returns simulated prediction with stressed values.
    """
    from .predictor import aggregate_signals_for_timestamp
    from .ensembler import apply_scenario_simulation
    
    try:
        # Generate base prediction
        base_prediction = {
            "symbol": symbol,
            "timestamp": datetime.utcnow().isoformat(),
            "prediction_horizon_days": horizon,
            "direction": "bullish",
            "confidence": 0.65,
            "score": 65,
            "signals": {
                "trend": {"value": "up", "weight": 0.3, "evidence": []},
                "momentum": {"value": "bullish", "weight": 0.25, "evidence": []},
                "volatility": {"atr": 12.5, "bollinger_width": 0.042},
            },
            "targets": {"near": 560.0, "mid": 575.0, "far": 600.0},
            "risk": {"stop_loss": 540.0, "position_size_pct": 2.0},
        }
        
        # Apply scenario
        simulated = apply_scenario_simulation(base_prediction, scenario_overrides)
        
        return {
            "base_prediction": base_prediction,
            "simulated_prediction": simulated,
            "scenario_applied": scenario_overrides,
        }
        
    except Exception as e:
        logger.error(f"Error running scenario simulation: {e}")
        raise HTTPException(status_code=500, detail=f"Scenario simulation failed: {str(e)}")


@router.get("/backtest/{symbol}")
async def get_backtest_report(
    symbol: str,
    start: str = Query(..., description="Start date ISO format"),
    end: str = Query(..., description="End date ISO format"),
    horizon: int = Query(default=5, ge=1, le=30),
):
    """
    Get backtest report for a symbol over a date range.
    
    Returns performance metrics: win_rate, avg_return, max_drawdown, Sharpe ratio.
    """
    from .backtest import backtest_report
    
    try:
        report = backtest_report(
            symbol=symbol,
            start=start,
            end=end,
            horizon=horizon,
        )
        
        return report
        
    except Exception as e:
        logger.error(f"Error generating backtest report for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=f"Backtest report generation failed: {str(e)}")
