"""
AlphaLens Predictor - Backtesting Module

Evaluates historical predictions and computes performance metrics.
"""

import pandas as pd
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


def backtest_signals(
    symbol: str,
    predictions: List[Dict],
    price_df: pd.DataFrame,
    horizon_days: int = 5,
) -> Dict:
    """
    Backtest predictions against actual price movements.
    
    Args:
        symbol: Stock symbol
        predictions: List of prediction dicts with timestamp, direction, confidence
        price_df: DataFrame with OHLCV data indexed by timestamp
        horizon_days: Prediction horizon in days
        
    Returns:
        Dict with backtest metrics: signal_count, win_rate, avg_return, median_return,
        max_drawdown_after_signal, time_to_target
    """
    from .risk import calculate_max_drawdown, calculate_sharpe_ratio
    
    if not predictions or price_df.empty:
        return _empty_backtest_result()
    
    # Convert predictions to DataFrame for easier processing
    pred_df = pd.DataFrame(predictions)
    if pred_df.empty:
        return _empty_backtest_result()
    
    # Parse timestamps
    pred_df["timestamp"] = pd.to_datetime(pred_df["timestamp"])
    pred_df = pred_df.sort_values("timestamp")
    
    # Calculate returns for each prediction
    results = []
    equity_curve = [100000.0]  # Start with $100k
    
    for idx, pred in pred_df.iterrows():
        pred_time = pred["timestamp"]
        direction = pred.get("direction", "neutral")
        confidence = pred.get("confidence", 0.5)
        
        # Find entry price (close at prediction time)
        try:
            # Get closest price before or at prediction time
            available_prices = price_df[price_df.index <= pred_time]
            if available_prices.empty:
                continue
            entry_idx = available_prices.index[-1]
            entry_price = price_df.loc[entry_idx, "close"]
            
            # Get exit price after horizon_days
            exit_time = pred_time + timedelta(days=horizon_days)
            future_prices = price_df[(price_df.index > pred_time) & (price_df.index <= exit_time)]
            
            if future_prices.empty:
                # Use last available price
                exit_idx = price_df.index[-1]
                exit_price = price_df.loc[exit_idx, "close"]
            else:
                exit_idx = future_prices.index[-1]
                exit_price = future_prices.iloc[-1]["close"]
            
            # Calculate return based on direction
            if direction == "bullish":
                raw_return = (exit_price - entry_price) / entry_price
            elif direction == "bearish":
                raw_return = (entry_price - exit_price) / entry_price
            else:  # neutral
                raw_return = 0.0
            
            # Apply confidence weighting
            weighted_return = raw_return * confidence
            
            # Determine if win (positive return)
            is_win = weighted_return > 0
            
            # Track high/low for drawdown calculation
            period_prices = price_df[(price_df.index >= entry_idx) & (price_df.index <= exit_idx)]
            if not period_prices.empty:
                period_high = period_prices["high"].max()
                period_low = period_prices["low"].min()
                
                if direction == "bullish":
                    max_favorable = (period_high - entry_price) / entry_price
                    max_adverse = (entry_price - period_low) / entry_price
                else:
                    max_favorable = (entry_price - period_low) / entry_price
                    max_adverse = (period_high - entry_price) / entry_price
            else:
                max_favorable = abs(raw_return)
                max_adverse = abs(raw_return)
            
            results.append({
                "timestamp": pred_time,
                "direction": direction,
                "confidence": confidence,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "raw_return": raw_return,
                "weighted_return": weighted_return,
                "is_win": is_win,
                "max_favorable_excursion": max_favorable,
                "max_adverse_excursion": max_adverse,
            })
            
            # Update equity curve
            new_equity = equity_curve[-1] * (1 + weighted_return)
            equity_curve.append(new_equity)
            
        except Exception as e:
            logger.error(f"Error processing prediction at {pred_time}: {e}")
            continue
    
    if not results:
        return _empty_backtest_result()
    
    results_df = pd.DataFrame(results)
    
    # Calculate metrics
    signal_count = len(results)
    wins = results_df[results_df["is_win"] == True]
    win_count = len(wins)
    win_rate = win_count / signal_count if signal_count > 0 else 0.0
    
    all_returns = results_df["weighted_return"]
    avg_return = all_returns.mean()
    median_return = all_returns.median()
    
    # Annualize returns (assuming daily predictions)
    total_return = (equity_curve[-1] / equity_curve[0]) - 1
    days_span = (results_df["timestamp"].max() - results_df["timestamp"].min()).days
    if days_span > 0:
        annualized_return = ((1 + total_return) ** (365 / days_span)) - 1
    else:
        annualized_return = total_return
    
    # Maximum drawdown
    max_dd = calculate_max_drawdown(equity_curve)
    
    # Sharpe ratio (using weighted returns)
    sharpe = calculate_sharpe_ratio(all_returns.tolist())
    
    # Average time to target (simplified - use horizon_days as proxy)
    avg_time_to_target = horizon_days  # Would need actual target hit times for precision
    
    # Return distribution percentiles
    return_distribution = {
        "p10": round(all_returns.quantile(0.10), 4),
        "p25": round(all_returns.quantile(0.25), 4),
        "p50": round(median_return, 4),
        "p75": round(all_returns.quantile(0.75), 4),
        "p90": round(all_returns.quantile(0.90), 4),
    }
    
    # Win rate by confidence buckets
    confidence_buckets = {}
    for bucket in ["0.3-0.5", "0.5-0.7", "0.7-1.0"]:
        low, high = map(float, bucket.split("-"))
        bucket_results = results_df[(results_df["confidence"] >= low) & (results_df["confidence"] < high)]
        if len(bucket_results) > 0:
            bucket_win_rate = bucket_results["is_win"].mean()
            confidence_buckets[bucket] = {
                "count": len(bucket_results),
                "win_rate": round(bucket_win_rate, 3),
            }
    
    # Win rate by direction
    direction_stats = {}
    for direction in ["bullish", "bearish"]:
        dir_results = results_df[results_df["direction"] == direction]
        if len(dir_results) > 0:
            direction_stats[direction] = {
                "count": len(dir_results),
                "win_rate": round(dir_results["is_win"].mean(), 3),
                "avg_return": round(dir_results["weighted_return"].mean(), 4),
            }
    
    return {
        "symbol": symbol,
        "backtest_period": {
            "start": results_df["timestamp"].min().isoformat(),
            "end": results_df["timestamp"].max().isoformat(),
            "days": days_span,
        },
        "signal_count": signal_count,
        "win_count": win_count,
        "loss_count": signal_count - win_count,
        "win_rate": round(win_rate, 3),
        "avg_return": round(avg_return, 4),
        "median_return": round(median_return, 4),
        "total_return": round(total_return, 4),
        "annualized_return": round(annualized_return, 4),
        "max_drawdown": round(max_dd, 4),
        "sharpe_ratio": round(sharpe, 2),
        "avg_time_to_target_days": avg_time_to_target,
        "return_distribution": return_distribution,
        "by_confidence": confidence_buckets,
        "by_direction": direction_stats,
        "final_equity": round(equity_curve[-1], 2),
        "initial_equity": equity_curve[0],
    }


def backtest_report(
    symbol: str,
    start: str,
    end: str,
    horizon: int = 5,
    mode: str = "hybrid",
) -> Dict:
    """
    Generate comprehensive backtest report for a symbol over a date range.
    
    This would typically:
    1. Fetch historical OHLCV from Phase 1
    2. Generate indicators using Phase 2
    3. Detect patterns using Phase 2
    4. Generate predictions for each date
    5. Run backtest_signals
    
    For now, returns placeholder structure.
    """
    logger.info(f"Running backtest report for {symbol} from {start} to {end}")
    
    # Placeholder - would fetch actual data and run full pipeline
    return {
        "symbol": symbol,
        "backtest_config": {
            "start_date": start,
            "end_date": end,
            "horizon_days": horizon,
            "mode": mode,
        },
        "status": "placeholder",
        "message": "Full backtest requires Phase 1 and Phase 2 integration",
    }


def _empty_backtest_result() -> Dict:
    """Return empty backtest result when no data available."""
    return {
        "symbol": "UNKNOWN",
        "backtest_period": {"start": None, "end": None, "days": 0},
        "signal_count": 0,
        "win_count": 0,
        "loss_count": 0,
        "win_rate": 0.0,
        "avg_return": 0.0,
        "median_return": 0.0,
        "total_return": 0.0,
        "annualized_return": 0.0,
        "max_drawdown": 0.0,
        "sharpe_ratio": 0.0,
        "avg_time_to_target_days": 0,
        "return_distribution": {},
        "by_confidence": {},
        "by_direction": {},
        "final_equity": 0.0,
        "initial_equity": 0.0,
    }


def calculate_hit_rate_by_pattern(
    predictions: List[Dict],
    price_df: pd.DataFrame,
    horizon_days: int = 5,
) -> Dict[str, Dict]:
    """
    Calculate hit rates grouped by pattern types present in predictions.
    
    Returns dict of pattern_name -> {count, win_rate, avg_return}
    """
    if not predictions:
        return {}
    
    pattern_results = {}
    
    for pred in predictions:
        patterns = pred.get("signals", {}).get("patterns", [])
        direction = pred.get("direction", "neutral")
        
        # Would need to match with actual returns here
        # Simplified placeholder
        
        for p in patterns:
            pattern_name = p.get("name", "unknown")
            if pattern_name not in pattern_results:
                pattern_results[pattern_name] = {"count": 0, "wins": 0, "total_return": 0.0}
            
            pattern_results[pattern_name]["count"] += 1
            # Would add actual return calculation
    
    # Convert to final format
    result = {}
    for pattern_name, stats in pattern_results.items():
        count = stats["count"]
        result[pattern_name] = {
            "count": count,
            "win_rate": round(stats["wins"] / count, 3) if count > 0 else 0.0,
            "avg_return": round(stats["total_return"] / count, 4) if count > 0 else 0.0,
        }
    
    return result
