"""
AlphaLens Predictor - Main Prediction Engine

Aggregates indicators and pattern signals into actionable predictions.
Supports rule-based logic, configurable weighting, ensemble modes, and deterministic confidence scoring.
"""

import pandas as pd
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


def aggregate_signals_for_timestamp(
    symbol: str,
    timestamp: pd.Timestamp,
    indicators_df: pd.DataFrame,
    patterns: List[Dict],
    snapshot: Dict,
    params: Dict,
    config: Optional[Dict] = None,
) -> Dict:
    """
    Aggregate signals and generate canonical prediction JSON for a given timestamp.
    
    Args:
        symbol: Stock symbol
        timestamp: Timestamp for prediction
        indicators_df: DataFrame with indicators from Phase 2
        patterns: List of pattern dicts from Phase 2
        snapshot: Latest price snapshot from Phase 1
        params: Fundamental parameters from Phase 1
        config: Optional configuration overrides
        
    Returns:
        Canonical prediction JSON dict
    """
    from .config import SIGNAL_WEIGHTS, RISK_DEFAULTS
    from .scoring import (
        compute_confidence, compute_trend_score, compute_momentum_score,
        compute_volume_score, compute_pattern_score, compute_volatility_factor,
        determine_direction, compute_feature_weights
    )
    from .risk import compute_risk_targets, compute_bearish_risk_targets
    from .ensembler import apply_scenario_simulation
    
    start_time = datetime.utcnow()
    
    if config is None:
        config = {}
    
    # Get latest indicators
    if indicators_df.empty:
        logger.warning(f"No indicators available for {symbol}")
        return _create_empty_prediction(symbol, "no_data")
    
    # Filter to timestamp or use latest
    try:
        if timestamp in indicators_df.index:
            latest_indicators = indicators_df.loc[[timestamp]]
        else:
            # Use latest available
            latest_indicators = indicators_df.tail(1)
    except Exception:
        latest_indicators = indicators_df.tail(1)
    
    if latest_indicators.empty:
        return _create_empty_prediction(symbol, "no_indicators_at_timestamp")
    
    latest = latest_indicators.iloc[-1]
    close = latest.get("close", snapshot.get("last_price", 0))
    
    # Compute group scores
    trend_score, trend_evidence = compute_trend_score(latest_indicators, config)
    momentum_score, momentum_evidence = compute_momentum_score(latest_indicators, config)
    volume_score, volume_evidence = compute_volume_score(latest_indicators, config)
    pattern_score, pattern_evidence = compute_pattern_score(patterns, config)
    
    # Fundamentals score (simplified - based on params availability)
    fundamentals_score = 0.5
    fundamentals_evidence = []
    if params and "parameters" in params:
        param_dict = params["parameters"]
        if param_dict.get("eps", 0) > 0:
            fundamentals_score += 0.1
            fundamentals_evidence.append("positive_eps")
        if param_dict.get("pe_ratio", 999) < 20:
            fundamentals_score += 0.1
            fundamentals_evidence.append("reasonable_pe")
        fundamentals_score = min(1.0, fundamentals_score)
    
    # Build signal scores dict
    signal_scores = {
        "trend": trend_score,
        "momentum": momentum_score,
        "volume": volume_score,
        "patterns": pattern_score,
        "fundamentals": fundamentals_score,
    }
    
    # Get historical performance (would come from DB in production)
    historical_perf = _get_historical_performance(symbol, config)
    
    # Compute volatility factor
    volatility = compute_volatility_factor(latest_indicators, config)
    
    # Get weights from config or defaults
    weights = config.get("signal_weights", SIGNAL_WEIGHTS)
    
    # Compute confidence
    confidence = compute_confidence(
        signal_scores=signal_scores,
        historical_perf=historical_perf,
        volatility=volatility,
        weights=weights,
    )
    
    # Determine direction
    raw_trend_score = trend_score  # Use trend as proxy for raw directional score
    direction = determine_direction(confidence, raw_trend_score)
    
    # Compute score (0-100)
    score = round(confidence * 100)
    
    # Build signals dict
    signals = {
        "trend": {
            "value": "up" if trend_score > 0.5 else "down",
            "weight": weights.get("trend", 0.3),
            "evidence": trend_evidence,
        },
        "momentum": {
            "value": "bullish" if momentum_score > 0.5 else "bearish",
            "weight": weights.get("momentum", 0.25),
            "evidence": momentum_evidence,
        },
        "patterns": [{"name": p.get("pattern_name"), "confidence": p.get("confidence")} 
                     for p in pattern_evidence[:5]],  # Top 5 patterns
        "volume": {
            "value": "confirming" if volume_score > 0.5 else "weak",
            "weight": weights.get("volume", 0.15),
            "evidence": volume_evidence,
        },
        "volatility": {
            "atr": float(latest.get("atr_14", 0)),
            "bollinger_width": float(_compute_bollinger_width(latest)),
        },
    }
    
    # Add fundamentals if available
    if fundamentals_evidence:
        signals["fundamentals"] = {
            "value": "positive" if fundamentals_score > 0.5 else "neutral",
            "weight": weights.get("fundamentals", 0.1),
            "evidence": fundamentals_evidence,
        }
    
    # Compute risk targets
    atr = latest.get("atr_14", close * 0.02)
    if atr <= 0:
        atr = close * 0.02
    
    if direction == "bearish":
        risk_info = compute_bearish_risk_targets(close, atr, config.get("risk_params"))
    else:
        risk_info = compute_risk_targets(close, atr, config.get("risk_params"))
    
    # Compute feature weights for explainability
    feature_weights = compute_feature_weights(signal_scores, pattern_evidence, weights)
    
    # Get horizon from config
    horizon_days = config.get("horizon_days", 5)
    
    # Build prediction result
    prediction = {
        "symbol": symbol,
        "timestamp": timestamp.isoformat() if hasattr(timestamp, 'isoformat') else str(timestamp),
        "prediction_horizon_days": horizon_days,
        "direction": direction,
        "confidence": round(confidence, 3),
        "score": score,
        "signals": signals,
        "targets": risk_info.get("targets", {}),
        "risk": {
            "stop_loss": risk_info.get("stop_loss"),
            "position_size_pct": risk_info.get("position_size_pct"),
        },
        "explainability": {
            "feature_weights": feature_weights,
            "signal_contributions": {k: round(v, 3) for k, v in signal_scores.items()},
        },
        "meta": {
            "model_version": config.get("model_version", "v0.3-rule-hybrid"),
            "engine_mode": config.get("engine_mode", "rule"),
            "data_version": f"ingest-{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
            "computation_time_ms": 0,  # Will be updated below
        },
    }
    
    # Update computation time
    elapsed = (datetime.utcnow() - start_time).total_seconds() * 1000
    prediction["meta"]["computation_time_ms"] = round(elapsed, 2)
    
    # Apply scenario simulation if provided
    if "scenario" in config:
        prediction = apply_scenario_simulation(prediction, config["scenario"])
    
    logger.info(f"Prediction generated for {symbol}: {direction} with confidence {confidence:.2f}")
    
    return prediction


def generate_prediction_series(
    symbol: str,
    start: str,
    end: str,
    horizon_days: int,
    mode: str = "hybrid",
    config: Optional[Dict] = None,
) -> List[Dict]:
    """
    Generate prediction series across time for backtesting or timeline view.
    
    Args:
        symbol: Stock symbol
        start: Start date string (ISO format)
        end: End date string (ISO format)
        horizon_days: Prediction horizon in days
        mode: Ensemble mode
        config: Optional configuration
        
    Returns:
        List of prediction JSON dicts for each timestamp
    """
    # This would typically fetch historical indicators from DB
    # For now, we'll create a placeholder implementation
    
    logger.info(f"Generating prediction series for {symbol} from {start} to {end}")
    
    # In production, this would:
    # 1. Fetch historical OHLCV from Phase 1
    # 2. Compute indicators using Phase 2
    # 3. Detect patterns using Phase 2
    # 4. Call aggregate_signals_for_timestamp for each date
    # 5. Return list of predictions
    
    # Placeholder - would be implemented with actual data fetching
    return []


def get_market_summary(
    symbols: List[str],
    horizon_days: int = 5,
    mode: str = "hybrid",
    config: Optional[Dict] = None,
) -> Dict:
    """
    Generate market-wide summary across multiple symbols.
    
    Returns aggregated counts, average confidence, and top predictions.
    """
    from datetime import datetime
    
    predictions = []
    
    for symbol in symbols:
        try:
            # Would fetch actual data in production
            # For now, placeholder
            pass
        except Exception as e:
            logger.error(f"Error processing {symbol}: {e}")
            continue
    
    # Aggregate statistics
    bullish_count = sum(1 for p in predictions if p.get("direction") == "bullish")
    bearish_count = sum(1 for p in predictions if p.get("direction") == "bearish")
    neutral_count = len(predictions) - bullish_count - bearish_count
    
    avg_confidence = 0.0
    if predictions:
        avg_confidence = sum(p.get("confidence", 0) for p in predictions) / len(predictions)
    
    # Top predictions by confidence
    sorted_preds = sorted(predictions, key=lambda x: x.get("confidence", 0), reverse=True)
    top_predictions = [
        {"symbol": p["symbol"], "direction": p["direction"], "confidence": p["confidence"]}
        for p in sorted_preds[:10]
    ]
    
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "total_symbols": len(symbols),
        "predictions_generated": len(predictions),
        "advancing": bullish_count,
        "declining": bearish_count,
        "unchanged": neutral_count,
        "avg_confidence": round(avg_confidence, 3),
        "top_predictions": top_predictions,
        "market_sentiment": _determine_market_sentiment(bullish_count, bearish_count, avg_confidence),
    }


def _get_historical_performance(symbol: str, config: Dict) -> Dict[str, float]:
    """
    Get historical hit rates for signal groups.
    In production, this queries the database for past performance.
    """
    from .config import HISTORICAL_PERF_CONFIG
    
    # Placeholder - would query DB in production
    # Return default hit rates
    return {
        "trend": HISTORICAL_PERF_CONFIG["default_hit_rate"],
        "momentum": HISTORICAL_PERF_CONFIG["default_hit_rate"],
        "volume": HISTORICAL_PERF_CONFIG["default_hit_rate"],
        "patterns": HISTORICAL_PERF_CONFIG["default_hit_rate"],
        "fundamentals": HISTORICAL_PERF_CONFIG["default_hit_rate"],
    }


def _compute_bollinger_width(latest_row: pd.Series) -> float:
    """Compute Bollinger Band width as (upper - lower) / middle."""
    if "bollinger_upper" in latest_row and "bollinger_lower" in latest_row:
        upper = latest_row["bollinger_upper"]
        lower = latest_row["bollinger_lower"]
        if lower > 0:
            return (upper - lower) / ((upper + lower) / 2)
    return 0.0


def _determine_market_sentiment(bullish: int, bearish: int, avg_conf: float) -> str:
    """Determine overall market sentiment from prediction distribution."""
    total = bullish + bearish
    if total == 0:
        return "neutral"
    
    bullish_pct = bullish / total
    
    if bullish_pct > 0.6 and avg_conf > 0.6:
        return "strongly_bullish"
    elif bullish_pct > 0.55:
        return "bullish"
    elif bullish_pct < 0.4 and avg_conf > 0.6:
        return "strongly_bearish"
    elif bullish_pct < 0.45:
        return "bearish"
    else:
        return "neutral"


def _create_empty_prediction(symbol: str, reason: str) -> Dict:
    """Create empty prediction when data unavailable."""
    from datetime import datetime
    
    return {
        "symbol": symbol,
        "timestamp": datetime.utcnow().isoformat(),
        "prediction_horizon_days": 5,
        "direction": "neutral",
        "confidence": 0.0,
        "score": 0,
        "signals": {},
        "targets": {},
        "risk": {},
        "explainability": {"feature_weights": {}},
        "meta": {
            "model_version": "v0.3-rule",
            "engine_mode": "rule",
            "data_version": "unavailable",
            "error": reason,
        },
    }
