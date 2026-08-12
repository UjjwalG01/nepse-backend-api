"""
AlphaLens Predictor - Risk Management Module

Computes stop loss, position sizing, and target levels using ATR and risk profile.
"""

from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


def compute_risk_targets(
    close: float,
    atr: float,
    risk_params: Optional[Dict] = None,
) -> Dict:
    """
    Compute stop loss, position size percentage, and target levels.
    
    Args:
        close: Current closing price
        atr: Average True Range value
        risk_params: Optional dict with risk configuration overrides
        
    Returns:
        Dict with stop_loss, position_size_pct, and target levels (near, mid, far)
    """
    from .config import RISK_DEFAULTS, TARGET_CONFIG
    
    if risk_params is None:
        risk_params = {}
    
    # Merge defaults with overrides
    params = {**RISK_DEFAULTS, **risk_params}
    target_cfg = {**TARGET_CONFIG}
    
    # Validate inputs
    if close <= 0 or atr <= 0:
        logger.warning(f"Invalid inputs: close={close}, atr={atr}")
        return {
            "stop_loss": close * 0.95,  # Default 5% stop
            "position_size_pct": params["position_size_base_pct"],
            "targets": {"near": close * 1.02, "mid": close * 1.05, "far": close * 1.10},
        }
    
    # Calculate stop loss using ATR multiplier
    atr_stop_distance = atr * params["atr_stop_multiplier"]
    stop_loss = close - atr_stop_distance
    
    # Ensure stop loss is reasonable (not more than 15% below close)
    max_stop_distance = close * 0.15
    if close - stop_loss > max_stop_distance:
        stop_loss = close - max_stop_distance
    
    # Calculate position size based on risk per trade
    risk_amount = close * (params["risk_per_trade_pct"] / 100.0)
    risk_per_share = close - stop_loss
    
    if risk_per_share > 0:
        shares_count = risk_amount / risk_per_share
        position_value = shares_count * close
        position_size_pct = (position_value / close) * 100  # Simplified: % of single share value
        
        # Cap position size
        position_size_pct = min(position_size_pct, params["max_position_size_pct"])
        position_size_pct = max(position_size_pct, 0.1)  # Minimum 0.1%
    else:
        position_size_pct = params["position_size_base_pct"]
    
    # Calculate target levels using ATR multiples
    near_target = close + (atr * target_cfg["near_multiplier"])
    mid_target = close + (atr * target_cfg["mid_multiplier"])
    far_target = close + (atr * target_cfg["far_multiplier"])
    
    result = {
        "stop_loss": round(stop_loss, 2),
        "position_size_pct": round(position_size_pct, 2),
        "targets": {
            "near": round(near_target, 2),
            "mid": round(mid_target, 2),
            "far": round(far_target, 2),
        },
        "risk_reward_ratios": {
            "near": round((near_target - close) / (close - stop_loss), 2) if close > stop_loss else 0,
            "mid": round((mid_target - close) / (close - stop_loss), 2) if close > stop_loss else 0,
            "far": round((far_target - close) / (close - stop_loss), 2) if close > stop_loss else 0,
        },
    }
    
    logger.debug(f"Risk targets computed: stop={result['stop_loss']}, pos_size={result['position_size_pct']}%")
    
    return result


def compute_bearish_risk_targets(
    close: float,
    atr: float,
    risk_params: Optional[Dict] = None,
) -> Dict:
    """
    Compute stop loss and targets for bearish/short positions.
    
    Args:
        close: Current closing price
        atr: Average True Range value
        risk_params: Optional dict with risk configuration overrides
        
    Returns:
        Dict with stop_loss (above entry), position_size_pct, and downside targets
    """
    from .config import RISK_DEFAULTS, TARGET_CONFIG
    
    if risk_params is None:
        risk_params = {}
    
    params = {**RISK_DEFAULTS, **risk_params}
    target_cfg = {**TARGET_CONFIG}
    
    if close <= 0 or atr <= 0:
        return {
            "stop_loss": close * 1.05,  # Default 5% stop above
            "position_size_pct": params["position_size_base_pct"],
            "targets": {"near": close * 0.98, "mid": close * 0.95, "far": close * 0.90},
        }
    
    # For short positions, stop loss is above entry
    atr_stop_distance = atr * params["atr_stop_multiplier"]
    stop_loss = close + atr_stop_distance
    
    # Cap at 15% above
    max_stop_distance = close * 0.15
    if stop_loss - close > max_stop_distance:
        stop_loss = close + max_stop_distance
    
    # Position size calculation (same logic)
    risk_amount = close * (params["risk_per_trade_pct"] / 100.0)
    risk_per_share = stop_loss - close
    
    if risk_per_share > 0:
        shares_count = risk_amount / risk_per_share
        position_value = shares_count * close
        position_size_pct = (position_value / close) * 100
        position_size_pct = min(position_size_pct, params["max_position_size_pct"])
        position_size_pct = max(position_size_pct, 0.1)
    else:
        position_size_pct = params["position_size_base_pct"]
    
    # Downside targets
    near_target = close - (atr * target_cfg["near_multiplier"])
    mid_target = close - (atr * target_cfg["mid_multiplier"])
    far_target = close - (atr * target_cfg["far_multiplier"])
    
    result = {
        "stop_loss": round(stop_loss, 2),
        "position_size_pct": round(position_size_pct, 2),
        "targets": {
            "near": round(near_target, 2),
            "mid": round(mid_target, 2),
            "far": round(far_target, 2),
        },
        "risk_reward_ratios": {
            "near": round((close - near_target) / (stop_loss - close), 2) if stop_loss > close else 0,
            "mid": round((close - mid_target) / (stop_loss - close), 2) if stop_loss > close else 0,
            "far": round((close - far_target) / (stop_loss - close), 2) if stop_loss > close else 0,
        },
    }
    
    return result


def adjust_position_by_confidence(
    base_position_pct: float,
    confidence: float,
    min_confidence: float = 0.55,
    max_position_pct: float = 5.0,
) -> float:
    """
    Adjust position size based on prediction confidence.
    
    Higher confidence = larger position (up to max).
    Below minimum confidence = reduced position or no trade.
    
    Args:
        base_position_pct: Base position size percentage
        confidence: Prediction confidence (0-1)
        min_confidence: Minimum confidence for full position
        max_position_pct: Maximum allowed position size
        
    Returns:
        Adjusted position size percentage
    """
    if confidence < 0.3:
        return 0.0  # No trade
    
    if confidence < min_confidence:
        # Scale down linearly from min_confidence to 0.3
        scale = (confidence - 0.3) / (min_confidence - 0.3)
        adjusted = base_position_pct * scale * 0.5  # Half size for low confidence
    elif confidence >= min_confidence:
        # Scale up from base to max as confidence increases
        excess_confidence = confidence - min_confidence
        scale = 1.0 + (excess_confidence / (1.0 - min_confidence))
        adjusted = base_position_pct * scale
    
    return min(adjusted, max_position_pct)


def calculate_sharpe_ratio(
    returns: list[float],
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> float:
    """
    Calculate Sharpe ratio from a series of returns.
    
    Args:
        returns: List of periodic returns (e.g., daily returns)
        risk_free_rate: Annual risk-free rate (default 0)
        periods_per_year: Number of periods per year (252 for daily)
        
    Returns:
        Annualized Sharpe ratio
    """
    import numpy as np
    
    if not returns or len(returns) < 2:
        return 0.0
    
    returns_array = np.array(returns)
    excess_returns = returns_array - (risk_free_rate / periods_per_year)
    
    mean_return = np.mean(excess_returns)
    std_return = np.std(excess_returns, ddof=1)
    
    if std_return == 0:
        return 0.0
    
    # Annualize
    sharpe = (mean_return / std_return) * np.sqrt(periods_per_year)
    
    return sharpe


def calculate_max_drawdown(equity_curve: list[float]) -> float:
    """
    Calculate maximum drawdown from an equity curve.
    
    Args:
        equity_curve: List of cumulative equity values
        
    Returns:
        Maximum drawdown as a positive fraction (e.g., 0.15 for 15% drawdown)
    """
    if not equity_curve or len(equity_curve) < 2:
        return 0.0
    
    peak = equity_curve[0]
    max_dd = 0.0
    
    for value in equity_curve:
        if value > peak:
            peak = value
        
        drawdown = (peak - value) / peak if peak > 0 else 0
        max_dd = max(max_dd, drawdown)
    
    return max_dd
