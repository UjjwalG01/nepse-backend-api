"""
AlphaLens Predictor - Scoring Module

Computes normalized confidence scores combining signal agreement, historical performance,
and volatility adjustment.
"""

import math
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


def sigmoid(x: float) -> float:
    """Compute logistic sigmoid function."""
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    else:
        exp_x = math.exp(x)
        return exp_x / (1 + exp_x)


def compute_confidence(
    signal_scores: Dict[str, float],
    historical_perf: Dict[str, float],
    volatility: float,
    weights: Dict[str, float],
    calibration: Optional[Dict[str, float]] = None,
) -> float:
    """
    Compute confidence score in [0,1] combining current signal strengths,
    historical hit rates, and volatility penalty.
    
    Formula: C = sigmoid(a * R - b * V)
    where R = sum(w_g * S_g * h_g) is raw score weighted by historical reliability
    and V is volatility factor.
    
    Args:
        signal_scores: Dict of signal group -> score (0-1)
        historical_perf: Dict of signal group -> historical hit rate (0-1)
        volatility: Volatility factor (0-1, higher = more volatile)
        weights: Dict of signal group -> weight (should sum to 1.0)
        calibration: Optional dict with 'a' and 'b' calibration constants
        
    Returns:
        Confidence score in range [0, 1]
    """
    from .config import CONFIDENCE_CALIBRATION
    
    if calibration is None:
        calibration = CONFIDENCE_CALIBRATION
    
    a = calibration.get("a", 5.0)
    b = calibration.get("b", 2.0)
    
    # Compute raw score R = sum(w_g * S_g * h_g)
    raw_score = 0.0
    for group, score in signal_scores.items():
        weight = weights.get(group, 0.0)
        hit_rate = historical_perf.get(group, 0.5)  # Default to 0.5 if no history
        
        # Ensure values are in valid range
        score = max(0.0, min(1.0, score))
        hit_rate = max(0.0, min(1.0, hit_rate))
        
        raw_score += weight * score * hit_rate
    
    # Normalize raw score by total weight
    total_weight = sum(weights.values())
    if total_weight > 0:
        raw_score /= total_weight
    
    # Apply volatility penalty: V in [0, 1], higher V reduces confidence
    volatility_penalty = b * volatility
    
    # Compute calibrated confidence using logistic function
    # C = sigmoid(a * R - b * V)
    calibrated_input = a * raw_score - volatility_penalty
    confidence = sigmoid(calibrated_input)
    
    logger.debug(
        f"Confidence calculation: raw_score={raw_score:.3f}, volatility={volatility:.3f}, "
        f"calibrated={calibrated_input:.3f}, confidence={confidence:.3f}"
    )
    
    return confidence


def compute_trend_score(indicators_df, config: Optional[Dict] = None) -> tuple[float, List[str]]:
    """
    Compute trend score from moving averages and ADX.
    
    Returns:
        Tuple of (score in [0,1], list of evidence strings)
    """
    import pandas as pd
    
    evidence = []
    score_components = []
    
    if indicators_df.empty:
        return 0.5, ["no_data"]
    
    latest = indicators_df.iloc[-1] if len(indicators_df) > 0 else None
    if latest is None:
        return 0.5, ["no_latest_data"]
    
    # Check SMA crossover (SMA20 vs SMA50)
    if "sma_20" in latest and "sma_50" in latest:
        if latest["sma_20"] > latest["sma_50"]:
            score_components.append(1.0)
            evidence.append("sma20>sma50")
        else:
            score_components.append(0.0)
            evidence.append("sma20<sma50")
    
    # Check EMA crossover (EMA50 vs EMA200) - Golden/Death cross
    if "ema_50" in latest and "ema_200" in latest:
        if latest["ema_50"] > latest["ema_200"]:
            score_components.append(1.0)
            evidence.append("ema50>ema200")
        else:
            score_components.append(0.0)
            evidence.append("ema50<ema200")
    
    # Check price relative to SMA20
    if "close" in latest and "sma_20" in latest:
        if latest["close"] > latest["sma_20"]:
            score_components.append(1.0)
            evidence.append("close>sma20")
        else:
            score_components.append(0.0)
            evidence.append("close<sma20")
    
    # Check ADX for trend strength
    if "adx_14" in latest:
        adx = latest["adx_14"]
        if adx > 25:
            # Strong trend - boost score if aligned
            score_components.append(min(1.0, adx / 50.0))
            evidence.append(f"adx_strong={adx:.1f}")
        else:
            score_components.append(0.3)  # Weak trend
            evidence.append(f"adx_weak={adx:.1f}")
    
    if not score_components:
        return 0.5, ["no_trend_indicators"]
    
    score = sum(score_components) / len(score_components)
    return score, evidence


def compute_momentum_score(indicators_df, config: Optional[Dict] = None) -> tuple[float, List[str]]:
    """
    Compute momentum score from RSI, MACD, Stochastic.
    
    Returns:
        Tuple of (score in [0,1], list of evidence strings)
    """
    evidence = []
    score_components = []
    
    if indicators_df.empty:
        return 0.5, ["no_data"]
    
    latest = indicators_df.iloc[-1] if len(indicators_df) > 0 else None
    if latest is None:
        return 0.5, ["no_latest_data"]
    
    # RSI score (50 is neutral, >70 overbought, <30 oversold)
    if "rsi_14" in latest:
        rsi = latest["rsi_14"]
        if 45 <= rsi <= 55:
            rsi_score = 0.5
            evidence.append(f"rsi_neutral={rsi:.1f}")
        elif 55 < rsi < 70:
            rsi_score = 0.7  # Bullish momentum
            evidence.append(f"rsi_bullish={rsi:.1f}")
        elif 30 < rsi < 45:
            rsi_score = 0.3  # Bearish momentum
            evidence.append(f"rsi_bearish={rsi:.1f}")
        elif rsi >= 70:
            rsi_score = 0.4  # Overbought - potential reversal
            evidence.append(f"rsi_overbought={rsi:.1f}")
        else:  # rsi <= 30
            rsi_score = 0.6  # Oversold - potential bounce
            evidence.append(f"rsi_oversold={rsi:.1f}")
        score_components.append(rsi_score)
    
    # MACD score
    if "macd" in latest and "macd_signal" in latest:
        macd = latest["macd"]
        signal = latest["macd_signal"]
        if macd > signal:
            score_components.append(1.0)
            evidence.append("macd>signal")
        else:
            score_components.append(0.0)
            evidence.append("macd<signal")
        
        # Bonus for MACD histogram
        if "macd_histogram" in latest:
            hist = latest["macd_histogram"]
            if hist > 0:
                evidence.append(f"macd_hist_positive={hist:.2f}")
            else:
                evidence.append(f"macd_hist_negative={hist:.2f}")
    
    # Stochastic score
    if "stoch_k" in latest and "stoch_d" in latest:
        stoch_k = latest["stoch_k"]
        stoch_d = latest["stoch_d"]
        if stoch_k > stoch_d and stoch_k < 80:
            score_components.append(1.0)
            evidence.append("stoch_bullish")
        elif stoch_k < stoch_d and stoch_k > 20:
            score_components.append(0.0)
            evidence.append("stoch_bearish")
        elif stoch_k <= 20:
            score_components.append(0.6)  # Oversold
            evidence.append("stoch_oversold")
        else:
            score_components.append(0.4)  # Overbought
            evidence.append("stoch_overbought")
    
    if not score_components:
        return 0.5, ["no_momentum_indicators"]
    
    score = sum(score_components) / len(score_components)
    return score, evidence


def compute_volume_score(indicators_df, config: Optional[Dict] = None) -> tuple[float, List[str]]:
    """
    Compute volume score from OBV, CMF, volume spikes.
    
    Returns:
        Tuple of (score in [0,1], list of evidence strings)
    """
    evidence = []
    score_components = []
    
    if indicators_df.empty:
        return 0.5, ["no_data"]
    
    latest = indicators_df.iloc[-1] if len(indicators_df) > 0 else None
    prev = indicators_df.iloc[-2] if len(indicators_df) > 1 else None
    if latest is None:
        return 0.5, ["no_latest_data"]
    
    # OBV trend
    if "obv" in latest:
        if prev is not None and "obv" in prev:
            if latest["obv"] > prev["obv"]:
                score_components.append(1.0)
                evidence.append("obv_rising")
            else:
                score_components.append(0.0)
                evidence.append("obv_falling")
        else:
            score_components.append(0.5)
            evidence.append("obv_no_trend")
    
    # Chaikin Money Flow
    if "cmf_20" in latest:
        cmf = latest["cmf_20"]
        if cmf > 0.1:
            score_components.append(1.0)
            evidence.append(f"cmf_positive={cmf:.2f}")
        elif cmf < -0.1:
            score_components.append(0.0)
            evidence.append(f"cmf_negative={cmf:.2f}")
        else:
            score_components.append(0.5)
            evidence.append(f"cmf_neutral={cmf:.2f}")
    
    # Volume spike detection
    if "volume" in latest and prev is not None and "volume" in prev:
        avg_volume = indicators_df["volume"].rolling(20).mean().iloc[-2] if len(indicators_df) > 20 else prev["volume"]
        if avg_volume > 0:
            volume_ratio = latest["volume"] / avg_volume
            if volume_ratio > 1.5:
                evidence.append(f"volume_spike={volume_ratio:.1f}x")
                # Volume spike confirms direction
                if "close" in latest and "open" in latest:
                    if latest["close"] > latest["open"]:
                        score_components.append(1.0)
                        evidence.append("volume_confirms_up")
                    else:
                        score_components.append(0.0)
                        evidence.append("volume_confirms_down")
    
    if not score_components:
        return 0.5, ["no_volume_indicators"]
    
    score = sum(score_components) / len(score_components)
    return score, evidence


def compute_pattern_score(patterns: List[Dict], config: Optional[Dict] = None) -> tuple[float, List[Dict]]:
    """
    Compute pattern score aggregated from Phase 2 pattern confidences.
    
    Returns:
        Tuple of (score in [0,1], list of pattern info dicts)
    """
    if not patterns:
        return 0.5, []
    
    # Filter recent patterns (last 10 days)
    import pandas as pd
    from datetime import datetime, timedelta
    
    now = pd.Timestamp.utcnow()
    cutoff = now - timedelta(days=10)
    
    recent_patterns = []
    for p in patterns:
        try:
            end_date = pd.to_datetime(p.get("end", p.get("timestamp", "")))
            if end_date >= cutoff:
                recent_patterns.append(p)
        except Exception:
            continue
    
    if not recent_patterns:
        return 0.5, []
    
    # Weight patterns by recency and confidence
    pattern_evidence = []
    weighted_scores = []
    
    for p in recent_patterns:
        confidence = p.get("confidence", 0.5)
        pattern_name = p.get("pattern_name", "unknown")
        
        # Determine if pattern is bullish or bearish
        bullish_patterns = [
            "bullish_engulfing", "hammer", "morning_star", "three_white_soldiers",
            "bullish_harami", "piercing_line", "doji", "rounding_bottom",
            "inverse_head_and_shoulders", "double_bottom", "ascending_triangle"
        ]
        bearish_patterns = [
            "bearish_engulfing", "hanging_man", "evening_star", "three_black_crows",
            "bearish_harami", "shooting_star", "head_and_shoulders", "double_top",
            "descending_triangle"
        ]
        
        is_bullish = any(bp in pattern_name.lower() for bp in bullish_patterns)
        is_bearish = any(bp in pattern_name.lower() for bp in bearish_patterns)
        
        if is_bullish:
            weighted_scores.append(confidence)
            pattern_evidence.append({"name": pattern_name, "confidence": confidence, "direction": "bullish"})
        elif is_bearish:
            weighted_scores.append(1.0 - confidence)  # Invert for bearish
            pattern_evidence.append({"name": pattern_name, "confidence": confidence, "direction": "bearish"})
        else:
            # Neutral pattern
            weighted_scores.append(0.5)
            pattern_evidence.append({"name": pattern_name, "confidence": confidence, "direction": "neutral"})
    
    if not weighted_scores:
        return 0.5, []
    
    # Average the scores
    score = sum(weighted_scores) / len(weighted_scores)
    return score, pattern_evidence


def compute_volatility_factor(indicators_df, config: Optional[Dict] = None) -> float:
    """
    Compute volatility factor in [0, 1] where higher = more volatile.
    
    Uses ATR and Bollinger Band width.
    """
    from .config import VOLATILITY_THRESHOLDS
    
    if indicators_df.empty:
        return 0.5
    
    latest = indicators_df.iloc[-1] if len(indicators_df) > 0 else None
    if latest is None:
        return 0.5
    
    volatility_components = []
    
    # ATR-based volatility
    if "atr_14" in latest and "close" in latest:
        atr = latest["atr_14"]
        close = latest["close"]
        if close > 0:
            atr_pct = atr / close
            # Normalize: typical ATR% is 1-3%, >5% is high
            if atr_pct > 0.05:
                volatility_components.append(min(1.0, atr_pct / 0.10))
            else:
                volatility_components.append(atr_pct / 0.05)
    
    # Bollinger Band width
    if "bollinger_upper" in latest and "bollinger_lower" in latest and "close" in latest:
        upper = latest["bollinger_upper"]
        lower = latest["bollinger_lower"]
        if lower > 0 and upper > lower:
            bb_width = (upper - lower) / close
            if bb_width > VOLATILITY_THRESHOLDS["bollinger_width_threshold"]:
                volatility_components.append(min(1.0, bb_width / 0.15))
            else:
                volatility_components.append(bb_width / VOLATILITY_THRESHOLDS["bollinger_width_threshold"])
    
    if not volatility_components:
        return 0.5
    
    return sum(volatility_components) / len(volatility_components)


def determine_direction(confidence: float, raw_trend_score: float) -> str:
    """
    Determine prediction direction based on confidence and trend.
    
    Returns: 'bullish', 'bearish', or 'neutral'
    """
    from .config import SIGNAL_THRESHOLDS
    
    if confidence >= SIGNAL_THRESHOLDS["strong_buy_confidence"]:
        return "bullish" if raw_trend_score > 0.5 else "bearish"
    elif confidence >= SIGNAL_THRESHOLDS["buy_confidence"]:
        return "bullish" if raw_trend_score > 0.5 else "bearish"
    elif confidence >= SIGNAL_THRESHOLDS["hold_confidence_low"]:
        return "neutral"
    else:
        return "neutral"


def compute_feature_weights(
    signal_scores: Dict[str, float],
    pattern_evidence: List[Dict],
    weights: Dict[str, float],
) -> Dict[str, float]:
    """
    Compute feature weights for explainability.
    
    Returns dict of feature_name -> contribution_weight
    """
    feature_weights = {}
    
    # Add signal group weights scaled by their scores
    for group, score in signal_scores.items():
        base_weight = weights.get(group, 0.0)
        contribution = base_weight * score
        if contribution > 0.01:  # Only include meaningful contributions
            feature_weights[f"{group}_score"] = round(contribution, 3)
    
    # Add pattern contributions
    for p in pattern_evidence:
        pattern_name = p.get("name", "unknown")
        confidence = p.get("confidence", 0.5)
        key = f"pattern_{pattern_name.replace(' ', '_')}"
        feature_weights[key] = round(confidence * 0.2, 3)  # Patterns have 0.2 base weight
    
    # Normalize to sum to ~1.0
    total = sum(feature_weights.values())
    if total > 0:
        feature_weights = {k: round(v / total, 3) for k, v in feature_weights.items()}
    
    return feature_weights
