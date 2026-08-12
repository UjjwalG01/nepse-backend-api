"""
Feature engineering for AlphaLens NEPSE prediction engine.

Builds indicator matrices, feature vectors, and aggregate signal summaries.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

import pandas as pd
import numpy as np

from .indicators import (
    calculate_sma,
    calculate_ema,
    calculate_rsi,
    calculate_macd,
    calculate_atr,
    calculate_bollinger,
    calculate_obv,
    calculate_cmf,
)
from .patterns import (
    detect_candlestick_patterns,
    detect_head_and_shoulders,
    detect_triangles,
    detect_double_triple_tops_bottoms,
    detect_divergences,
)

logger = logging.getLogger(__name__)


def build_indicator_matrix(df: pd.DataFrame, config: Optional[Dict] = None) -> pd.DataFrame:
    """
    Build comprehensive indicator matrix from OHLCV data.
    
    Args:
        df: Canonical OHLCV DataFrame with columns: open, high, low, close, volume
        config: Optional dict specifying which indicators to compute
        
    Returns:
        DataFrame with all computed indicators, indexed by timestamp
    """
    if config is None:
        config = {
            "sma_windows": [20, 50, 200],
            "ema_windows": [12, 26, 50],
            "rsi_period": 14,
            "macd_params": {"fast": 12, "slow": 26, "signal": 9},
            "atr_period": 14,
            "bollinger_window": 20,
            "bollinger_k": 2.0,
            "compute_obv": True,
            "compute_cmf": True,
        }
    
    result_df = pd.DataFrame(index=df.index)
    
    # Add symbol and interval if present
    if "symbol" in df.columns:
        result_df["symbol"] = df["symbol"]
    if "interval" in df.columns:
        result_df["interval"] = df["interval"]
    
    # Moving Averages
    for window in config.get("sma_windows", [20, 50, 200]):
        result_df[f"sma_{window}"] = calculate_sma(df, window)
    
    for window in config.get("ema_windows", [12, 26, 50]):
        result_df[f"ema_{window}"] = calculate_ema(df, window)
    
    # RSI
    rsi_period = config.get("rsi_period", 14)
    result_df[f"rsi_{rsi_period}"] = calculate_rsi(df, rsi_period)
    
    # MACD
    macd_params = config.get("macd_params", {})
    macd_df = calculate_macd(df, **macd_params)
    result_df["macd"] = macd_df["macd"]
    result_df["macd_signal"] = macd_df["signal"]
    result_df["macd_histogram"] = macd_df["histogram"]
    
    # ATR
    atr_period = config.get("atr_period", 14)
    result_df[f"atr_{atr_period}"] = calculate_atr(df, atr_period)
    
    # Bollinger Bands
    bollinger_window = config.get("bollinger_window", 20)
    bollinger_k = config.get("bollinger_k", 2.0)
    bollinger_df = calculate_bollinger(df, bollinger_window, bollinger_k)
    result_df["bollinger_upper"] = bollinger_df["upper"]
    result_df["bollinger_middle"] = bollinger_df["middle"]
    result_df["bollinger_lower"] = bollinger_df["lower"]
    result_df["bollinger_width"] = (bollinger_df["upper"] - bollinger_df["lower"]) / bollinger_df["middle"]
    
    # OBV
    if config.get("compute_obv", True):
        result_df["obv"] = calculate_obv(df)
    
    # CMF
    if config.get("compute_cmf", True):
        cmf_period = config.get("cmf_period", 20)
        result_df[f"cmf_{cmf_period}"] = calculate_cmf(df, cmf_period)
    
    # Price-derived features
    result_df["price_change"] = df["close"].pct_change()
    result_df["price_change_5d"] = df["close"].pct_change(periods=5)
    result_df["price_change_20d"] = df["close"].pct_change(periods=20)
    
    # Volume features
    if "volume" in df.columns:
        result_df["volume_ma_20"] = df["volume"].rolling(20, min_periods=1).mean()
        result_df["volume_ratio"] = df["volume"] / result_df["volume_ma_20"]
    
    logger.info(f"Built indicator matrix with {len(result_df.columns)} columns")
    
    return result_df


def build_feature_vector(
    df: pd.DataFrame, 
    timestamp: pd.Timestamp, 
    indicators_df: Optional[pd.DataFrame] = None,
    patterns: Optional[List[Dict]] = None,
) -> Dict[str, Any]:
    """
    Build single feature vector for predictor consumption at given timestamp.
    
    Args:
        df: Canonical OHLCV DataFrame
        timestamp: Target timestamp for feature extraction
        indicators_df: Pre-computed indicators (optional, will compute if not provided)
        patterns: Pre-detected patterns (optional)
        
    Returns:
        Feature dict with normalized features and metadata
    """
    # Get data at or before timestamp
    mask = df.index <= timestamp
    if not mask.any():
        raise ValueError(f"No data available for timestamp {timestamp}")
    
    current_df = df.loc[mask].tail(1)
    recent_df = df.loc[mask].tail(30)  # Last 30 candles for context
    
    # Compute indicators if not provided
    if indicators_df is None:
        indicators_df = build_indicator_matrix(recent_df)
    
    # Get latest indicator values
    if timestamp in indicators_df.index:
        latest_ind = indicators_df.loc[timestamp]
    else:
        # Use most recent available
        latest_ind = indicators_df.iloc[-1]
        timestamp = indicators_df.index[-1]
    
    # Build feature vector
    features = {
        "timestamp": timestamp.isoformat(),
        "symbol": current_df["symbol"].iloc[0] if "symbol" in current_df.columns else None,
    }
    
    # Price features
    features["close"] = float(current_df["close"].iloc[0])
    features["price_change_1d"] = float(current_df["close"].pct_change().iloc[0]) if len(current_df) > 1 else 0.0
    
    # Technical indicators
    numeric_features = {}
    for col in indicators_df.columns:
        if col in ["symbol", "interval"]:
            continue
        val = latest_ind.get(col)
        if val is not None and pd.notna(val):
            numeric_features[col] = float(val)
    
    features.update(numeric_features)
    
    # Pattern flags
    pattern_flags = {}
    if patterns:
        for pattern in patterns:
            pattern_name = pattern.get("pattern_name", "unknown").replace(" ", "_")
            confidence = pattern.get("confidence", 0.5)
            pattern_flags[f"has_{pattern_name}"] = 1.0
            pattern_flags[f"{pattern_name}_confidence"] = confidence
    
    features.update(pattern_flags)
    
    # Normalized features (z-scores over recent window)
    for col in ["rsi_14", "macd", "atr_14", "obv"]:
        if col in indicators_df.columns:
            series = indicators_df[col].dropna()
            if len(series) > 10:
                mean_val = series.mean()
                std_val = series.std()
                if std_val > 0:
                    latest = latest_ind.get(col)
                    if latest is not None and pd.notna(latest):
                        features[f"{col}_zscore"] = float((latest - mean_val) / std_val)
    
    return features


def aggregate_signals(
    indicators_df: pd.DataFrame, 
    patterns: List[Dict],
    snapshot: Optional[Dict] = None,
) -> Dict[str, Any]:
    """
    Aggregate signals into summary for predictor consumption.
    
    Args:
        indicators_df: DataFrame with computed indicators
        patterns: List of detected pattern dicts
        snapshot: Latest price snapshot (optional)
        
    Returns:
        Aggregate signal summary with trend, confidence, targets
    """
    if len(indicators_df) == 0:
        return {
            "trend": "neutral",
            "confidence": 0.0,
            "signals": [],
            "meta": {"error": "No data"},
        }
    
    latest = indicators_df.iloc[-1]
    timestamp = indicators_df.index[-1]
    
    signals = []
    trend_score = 0.0
    momentum_score = 0.0
    volume_score = 0.0
    
    # Trend signals from moving averages
    if "sma_20" in latest and "sma_50" in latest and "sma_200" in latest:
        if latest["sma_20"] > latest["sma_50"] > latest["sma_200"]:
            signals.append({"type": "trend", "signal": "bullish", "evidence": "SMA20>SMA50>SMA200"})
            trend_score += 0.3
        elif latest["sma_20"] < latest["sma_50"] < latest["sma_200"]:
            signals.append({"type": "trend", "signal": "bearish", "evidence": "SMA20<SMA50<SMA200"})
            trend_score -= 0.3
    
    # Momentum signals from RSI
    if "rsi_14" in latest and pd.notna(latest["rsi_14"]):
        rsi = latest["rsi_14"]
        if rsi > 70:
            signals.append({"type": "momentum", "signal": "overbought", "evidence": f"RSI={rsi:.1f}"})
            momentum_score -= 0.2
        elif rsi < 30:
            signals.append({"type": "momentum", "signal": "oversold", "evidence": f"RSI={rsi:.1f}"})
            momentum_score += 0.2
        elif 50 < rsi < 70:
            momentum_score += 0.1
        elif 30 < rsi < 50:
            momentum_score -= 0.1
    
    # MACD signals
    if "macd" in latest and "macd_signal" in latest:
        if pd.notna(latest["macd"]) and pd.notna(latest["macd_signal"]):
            if latest["macd"] > latest["macd_signal"]:
                signals.append({"type": "momentum", "signal": "bullish", "evidence": "MACD>Signal"})
                momentum_score += 0.15
            else:
                signals.append({"type": "momentum", "signal": "bearish", "evidence": "MACD<Signal"})
                momentum_score -= 0.15
    
    # Volume signals from OBV/CMF
    if "obv" in latest:
        obv_series = indicators_df["obv"].dropna()
        if len(obv_series) > 5:
            obv_trend = obv_series.diff().iloc[-5:].sum()
            if obv_trend > 0:
                signals.append({"type": "volume", "signal": "confirming", "evidence": "OBV rising"})
                volume_score += 0.15
            else:
                signals.append({"type": "volume", "signal": "diverging", "evidence": "OBV falling"})
                volume_score -= 0.15
    
    # Pattern signals
    pattern_signals = []
    for pattern in patterns:
        confidence = pattern.get("confidence", 0.5)
        pattern_name = pattern.get("pattern_name", "unknown")
        
        # Bullish patterns
        bullish_patterns = ["BullishEngulfing", "MorningStar", "Hammer", "DoubleBottom", "InverseHeadAndShoulders"]
        bearish_patterns = ["BearishEngulfing", "EveningStar", "ShootingStar", "DoubleTop", "HeadAndShoulders"]
        
        if pattern_name in bullish_patterns:
            pattern_signals.append({"type": "pattern", "signal": "bullish", "pattern": pattern_name, "confidence": confidence})
            momentum_score += confidence * 0.2
        elif pattern_name in bearish_patterns:
            pattern_signals.append({"type": "pattern", "signal": "bearish", "pattern": pattern_name, "confidence": confidence})
            momentum_score -= confidence * 0.2
    
    signals.extend(pattern_signals)
    
    # Calculate overall direction and confidence
    total_score = trend_score + momentum_score + volume_score
    max_possible = 1.0
    
    if total_score > 0.15:
        direction = "bullish"
    elif total_score < -0.15:
        direction = "bearish"
    else:
        direction = "neutral"
    
    confidence = min(1.0, abs(total_score) / max_possible)
    
    # Targets based on ATR and Bollinger Bands
    targets = {}
    if "close" in latest and "atr_14" in latest:
        close = latest["close"]
        atr = latest["atr_14"]
        
        if pd.notna(close) and pd.notna(atr):
            targets["near"] = round(close + atr, 2)
            targets["mid"] = round(close + 2 * atr, 2)
            targets["far"] = round(close + 3 * atr, 2)
            targets["stop_loss"] = round(close - 2 * atr, 2)
    
    # Build summary
    summary = {
        "timestamp": timestamp.isoformat(),
        "direction": direction,
        "confidence": round(confidence, 2),
        "trend_score": round(trend_score, 2),
        "momentum_score": round(momentum_score, 2),
        "volume_score": round(volume_score, 2),
        "signals": signals,
        "targets": targets,
        "pattern_count": len(patterns),
    }
    
    return summary
