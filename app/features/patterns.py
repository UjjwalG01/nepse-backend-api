"""
Chart pattern detection for AlphaLens NEPSE prediction engine.

Implements deterministic pattern detectors for candlestick patterns and chart formations.
All functions return structured pattern dictionaries with confidence scores.
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class PatternType(Enum):
    """Supported pattern types."""
    DOJI = "Doji"
    HAMMER = "Hammer"
    HANGING_MAN = "HangingMan"
    SHOOTING_STAR = "ShootingStar"
    ENGULFING_BULLISH = "BullishEngulfing"
    ENGULFING_BEARISH = "BearishEngulfing"
    HARAMI_BULLISH = "BullishHarami"
    HARAMI_BEARISH = "BearishHarami"
    MORNING_STAR = "MorningStar"
    EVENING_STAR = "EveningStar"
    THREE_WHITE_SOLDIERS = "ThreeWhiteSoldiers"
    THREE_BLACK_CROWS = "ThreeBlackCrows"
    SPINNING_TOP = "SpinningTop"
    HEAD_AND_SHOULDERS = "HeadAndShoulders"
    INVERSE_HEAD_AND_SHOULDERS = "InverseHeadAndShoulders"
    DOUBLE_TOP = "DoubleTop"
    DOUBLE_BOTTOM = "DoubleBottom"
    TRIPLE_TOP = "TripleTop"
    TRIPLE_BOTTOM = "TripleBottom"
    ASCENDING_TRIANGLE = "AscendingTriangle"
    DESCENDING_TRIANGLE = "DescendingTriangle"
    SYMMETRICAL_TRIANGLE = "SymmetricalTriangle"
    FLAG_BULLISH = "BullishFlag"
    FLAG_BEARISH = "BearishFlag"
    PENNANT = "Pennant"
    ROUNDING_BOTTOM = "RoundingBottom"
    BROADENING_TOP = "BroadeningTop"
    BROADENING_BOTTOM = "BroadeningBottom"


def _get_candle_body(open_price: float, close: float) -> float:
    """Calculate absolute body size."""
    return abs(close - open_price)


def _get_candle_range(high: float, low: float) -> float:
    """Calculate total candle range."""
    return high - low


def _get_upper_wick(high: float, open_price: float, close: float) -> float:
    """Calculate upper wick size."""
    return high - max(open_price, close)


def _get_lower_wick(low: float, open_price: float, close: float) -> float:
    """Calculate lower wick size."""
    return min(open_price, close) - low


def detect_candlestick_patterns(df: pd.DataFrame, lookback: int = 50) -> List[Dict[str, Any]]:
    """
    Scan recent candles and detect candlestick patterns.
    
    Args:
        df: Canonical OHLCV DataFrame with 'open', 'high', 'low', 'close' columns
        lookback: Number of recent candles to scan (default 50)
        
    Returns:
        List of pattern dicts with keys: pattern_name, timestamp, confidence, meta
    """
    required_cols = ["open", "high", "low", "close"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")
    
    patterns = []
    recent_df = df.tail(lookback).copy()
    
    for i in range(len(recent_df)):
        row = recent_df.iloc[i]
        ts = recent_df.index[i]
        
        open_price = row["open"]
        high = row["high"]
        low = row["low"]
        close = row["close"]
        
        body = _get_candle_body(open_price, close)
        candle_range = _get_candle_range(high, low)
        upper_wick = _get_upper_wick(high, open_price, close)
        lower_wick = _get_lower_wick(low, open_price, close)
        
        # Avoid division by zero
        if candle_range == 0:
            continue
        
        body_ratio = body / candle_range
        upper_wick_ratio = upper_wick / candle_range
        lower_wick_ratio = lower_wick / candle_range
        
        # Doji: very small body relative to range
        if body_ratio < 0.1:
            patterns.append({
                "pattern_name": PatternType.DOJI.value,
                "timestamp": ts.isoformat(),
                "start": ts.isoformat(),
                "end": ts.isoformat(),
                "confidence": 0.9 if body_ratio < 0.05 else 0.7,
                "meta": {
                    "body_ratio": round(body_ratio, 3),
                    "upper_wick_ratio": round(upper_wick_ratio, 3),
                    "lower_wick_ratio": round(lower_wick_ratio, 3),
                },
            })
        
        # Hammer: small body at top, long lower wick
        if body_ratio < 0.3 and lower_wick_ratio > 0.5 and upper_wick_ratio < 0.1:
            is_bullish = close > open_price
            patterns.append({
                "pattern_name": PatternType.HAMMER.value if is_bullish else PatternType.HANGING_MAN.value,
                "timestamp": ts.isoformat(),
                "start": ts.isoformat(),
                "end": ts.isoformat(),
                "confidence": 0.75,
                "meta": {
                    "body_ratio": round(body_ratio, 3),
                    "lower_wick_ratio": round(lower_wick_ratio, 3),
                    "is_bullish": is_bullish,
                },
            })
        
        # Shooting Star: small body at bottom, long upper wick
        if body_ratio < 0.3 and upper_wick_ratio > 0.5 and lower_wick_ratio < 0.1:
            is_bearish = close < open_price
            patterns.append({
                "pattern_name": PatternType.SHOOTING_STAR.value if is_bearish else PatternType.SPINNING_TOP.value,
                "timestamp": ts.isoformat(),
                "start": ts.isoformat(),
                "end": ts.isoformat(),
                "confidence": 0.7,
                "meta": {
                    "body_ratio": round(body_ratio, 3),
                    "upper_wick_ratio": round(upper_wick_ratio, 3),
                    "is_bearish": is_bearish,
                },
            })
        
        # Engulfing patterns (need previous candle)
        if i > 0:
            prev_row = recent_df.iloc[i - 1]
            prev_open = prev_row["open"]
            prev_close = prev_row["close"]
            prev_body = _get_candle_body(prev_open, prev_close)
            
            # Bullish Engulfing: current bullish candle engulfs previous bearish candle
            if close > open_price and prev_close < prev_open:
                if open_price < prev_close and close > prev_open:
                    engulf_ratio = body / prev_body if prev_body > 0 else 2.0
                    patterns.append({
                        "pattern_name": PatternType.ENGULFING_BULLISH.value,
                        "timestamp": ts.isoformat(),
                        "start": recent_df.index[i - 1].isoformat(),
                        "end": ts.isoformat(),
                        "confidence": min(0.85, 0.6 + engulf_ratio * 0.1),
                        "meta": {
                            "engulf_ratio": round(engulf_ratio, 2),
                            "prev_body": round(prev_body, 2),
                            "current_body": round(body, 2),
                        },
                    })
            
            # Bearish Engulfing: current bearish candle engulfs previous bullish candle
            if close < open_price and prev_close > prev_open:
                if open_price > prev_close and close < prev_open:
                    engulf_ratio = body / prev_body if prev_body > 0 else 2.0
                    patterns.append({
                        "pattern_name": PatternType.ENGULFING_BEARISH.value,
                        "timestamp": ts.isoformat(),
                        "start": recent_df.index[i - 1].isoformat(),
                        "end": ts.isoformat(),
                        "confidence": min(0.85, 0.6 + engulf_ratio * 0.1),
                        "meta": {
                            "engulf_ratio": round(engulf_ratio, 2),
                            "prev_body": round(prev_body, 2),
                            "current_body": round(body, 2),
                        },
                    })
        
        # Spinning Top: small body with significant wicks on both sides
        if body_ratio < 0.25 and upper_wick_ratio > 0.2 and lower_wick_ratio > 0.2:
            patterns.append({
                "pattern_name": PatternType.SPINNING_TOP.value,
                "timestamp": ts.isoformat(),
                "start": ts.isoformat(),
                "end": ts.isoformat(),
                "confidence": 0.6,
                "meta": {
                    "body_ratio": round(body_ratio, 3),
                    "upper_wick_ratio": round(upper_wick_ratio, 3),
                    "lower_wick_ratio": round(lower_wick_ratio, 3),
                },
            })
    
    # Multi-candle patterns (Morning/Evening Star, Three Soldiers/Crows)
    patterns.extend(_detect_multi_candle_patterns(recent_df))
    
    return patterns


def _detect_multi_candle_patterns(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Detect multi-candle patterns like Morning Star, Evening Star, etc."""
    patterns = []
    
    if len(df) < 3:
        return patterns
    
    # Morning Star: bearish, small-bodied, bullish (3 candles)
    # Evening Star: bullish, small-bodied, bearish (3 candles)
    for i in range(len(df) - 2):
        candle1 = df.iloc[i]
        candle2 = df.iloc[i + 1]
        candle3 = df.iloc[i + 2]
        
        body1 = _get_candle_body(candle1["open"], candle1["close"])
        body2 = _get_candle_body(candle2["open"], candle2["close"])
        body3 = _get_candle_body(candle3["open"], candle3["close"])
        
        range2 = _get_candle_range(candle2["high"], candle2["low"])
        
        # Morning Star
        if (candle1["close"] < candle1["open"] and  # First bearish
            body2 <= body1 * 0.5 and  # Second small-bodied
            candle3["close"] > candle3["open"] and  # Third bullish
            candle3["close"] > (candle1["open"] + candle1["close"]) / 2):  # Third closes into first
            patterns.append({
                "pattern_name": PatternType.MORNING_STAR.value,
                "timestamp": df.index[i + 2].isoformat(),
                "start": df.index[i].isoformat(),
                "end": df.index[i + 2].isoformat(),
                "confidence": 0.75,
                "meta": {
                    "first_body": round(body1, 2),
                    "second_body": round(body2, 2),
                    "third_body": round(body3, 2),
                },
            })
        
        # Evening Star
        if (candle1["close"] > candle1["open"] and  # First bullish
            body2 <= body1 * 0.5 and  # Second small-bodied
            candle3["close"] < candle3["open"] and  # Third bearish
            candle3["close"] < (candle1["open"] + candle1["close"]) / 2):  # Third closes into first
            patterns.append({
                "pattern_name": PatternType.EVENING_STAR.value,
                "timestamp": df.index[i + 2].isoformat(),
                "start": df.index[i].isoformat(),
                "end": df.index[i + 2].isoformat(),
                "confidence": 0.75,
                "meta": {
                    "first_body": round(body1, 2),
                    "second_body": round(body2, 2),
                    "third_body": round(body3, 2),
                },
            })
    
    # Three White Soldiers / Three Black Crows
    if len(df) >= 3:
        for i in range(len(df) - 2):
            bodies = []
            directions = []
            
            for j in range(3):
                candle = df.iloc[i + j]
                body = _get_candle_body(candle["open"], candle["close"])
                bodies.append(body)
                directions.append(1 if candle["close"] > candle["open"] else -1)
            
            # Three White Soldiers: three consecutive bullish candles with increasing closes
            if all(d == 1 for d in directions):
                closes = [df.iloc[i + j]["close"] for j in range(3)]
                if closes[0] < closes[1] < closes[2]:
                    patterns.append({
                        "pattern_name": PatternType.THREE_WHITE_SOLDIERS.value,
                        "timestamp": df.index[i + 2].isoformat(),
                        "start": df.index[i].isoformat(),
                        "end": df.index[i + 2].isoformat(),
                        "confidence": 0.8,
                        "meta": {"bodies": [round(b, 2) for b in bodies]},
                    })
            
            # Three Black Crows: three consecutive bearish candles with decreasing closes
            if all(d == -1 for d in directions):
                closes = [df.iloc[i + j]["close"] for j in range(3)]
                if closes[0] > closes[1] > closes[2]:
                    patterns.append({
                        "pattern_name": PatternType.THREE_BLACK_CROWS.value,
                        "timestamp": df.index[i + 2].isoformat(),
                        "start": df.index[i].isoformat(),
                        "end": df.index[i + 2].isoformat(),
                        "confidence": 0.8,
                        "meta": {"bodies": [round(b, 2) for b in bodies]},
                    })
    
    return patterns


def _find_local_extrema(prices: pd.Series, window: int = 5) -> Tuple[pd.Series, pd.Series]:
    """
    Find local peaks and troughs using sliding window.
    
    Returns:
        Tuple of (peaks boolean series, troughs boolean series)
    """
    rolling_max = prices.rolling(window=window, center=True).max()
    rolling_min = prices.rolling(window=window, center=True).min()
    
    peaks = (prices == rolling_max) & (prices.shift(1) != prices)
    troughs = (prices == rolling_min) & (prices.shift(1) != prices)
    
    return peaks, troughs


def detect_head_and_shoulders(df: pd.DataFrame, params: Optional[Dict] = None) -> Optional[Dict[str, Any]]:
    """
    Detect Head and Shoulders or Inverse Head and Shoulders pattern.
    
    Algorithm:
    1. Identify local peaks and troughs
    2. Find triplet peaks where middle peak > side peaks
    3. Validate symmetry and neckline formation
    4. Compute confidence from shape fit and volume
    
    Args:
        df: Canonical OHLCV DataFrame
        params: Optional dict with window sizes and tolerances
        
    Returns:
        Pattern dict or None if not detected
    """
    params = params or {}
    window = params.get("window", 10)
    tolerance = params.get("tolerance", 0.05)  # 5% tolerance for shoulder symmetry
    
    if len(df) < window * 3:
        return None
    
    highs = df["high"]
    lows = df["low"]
    volumes = df.get("volume", pd.Series([1] * len(df), index=df.index))
    
    peaks, troughs = _find_local_extrema(highs, window)
    _, low_troughs = _find_local_extrema(lows, window)
    
    peak_indices = peaks[peaks].index.tolist()
    
    if len(peak_indices) < 3:
        return None
    
    # Search for head and shoulders pattern
    for i in range(len(peak_indices) - 2):
        left_idx = peak_indices[i]
        middle_idx = peak_indices[i + 1]
        right_idx = peak_indices[i + 2]
        
        left_peak = highs[left_idx]
        middle_peak = highs[middle_idx]
        right_peak = highs[right_idx]
        
        # Middle peak must be highest (head)
        if middle_peak <= left_peak or middle_peak <= right_peak:
            continue
        
        # Shoulders should be roughly symmetric (within tolerance)
        shoulder_avg = (left_peak + right_peak) / 2
        if abs(left_peak - right_peak) > tolerance * shoulder_avg:
            continue
        
        # Find troughs between peaks for neckline
        between_left_mid = lows.loc[left_idx:middle_idx]
        between_mid_right = lows.loc[middle_idx:right_idx]
        
        if len(between_left_mid) == 0 or len(between_mid_right) == 0:
            continue
        
        left_trough = between_left_mid.min()
        right_trough = between_mid_right.min()
        
        # Neckline slope check (should be relatively flat or slightly upward for regular H&S)
        neckline_slope = (right_trough - left_trough) / (right_idx - left_idx)
        
        # Calculate confidence
        symmetry_score = 1 - abs(left_peak - right_peak) / shoulder_avg
        volume_decline = 1.0  # Default
        if middle_idx in volumes.index and right_idx in volumes.index:
            vol_ratio = volumes[right_idx] / volumes[middle_idx] if volumes[middle_idx] > 0 else 1
            volume_decline = min(1.0, vol_ratio)
        
        confidence = 0.5 * symmetry_score + 0.3 * volume_decline + 0.2 * (1 - abs(neckline_slope))
        confidence = min(0.95, max(0.3, confidence))
        
        return {
            "pattern_name": PatternType.HEAD_AND_SHOULDERS.value,
            "start": left_idx.isoformat(),
            "end": right_idx.isoformat(),
            "confidence": round(confidence, 2),
            "meta": {
                "left_shoulder": round(left_peak, 2),
                "head": round(middle_peak, 2),
                "right_shoulder": round(right_peak, 2),
                "neckline_left": round(left_trough, 2),
                "neckline_right": round(right_trough, 2),
                "neckline_slope": round(neckline_slope, 4),
                "symmetry_score": round(symmetry_score, 2),
            },
        }
    
    return None


def detect_triangles(
    df: pd.DataFrame, 
    min_duration: int = 10, 
    tolerance: float = 0.02
) -> List[Dict[str, Any]]:
    """
    Detect triangle patterns (ascending, descending, symmetrical).
    
    Uses linear regression on highs and lows to detect converging trendlines.
    
    Args:
        df: Canonical OHLCV DataFrame
        min_duration: Minimum number of candles for pattern
        tolerance: Tolerance for trendline convergence
        
    Returns:
        List of detected triangle patterns
    """
    patterns = []
    
    if len(df) < min_duration:
        return patterns
    
    # Use sliding window to search for triangles
    window_size = min(min_duration * 2, len(df))
    
    for start_idx in range(0, len(df) - min_duration, min_duration // 2):
        subset = df.iloc[start_idx:start_idx + window_size]
        
        if len(subset) < min_duration:
            continue
        
        highs = subset["high"]
        lows = subset["low"]
        
        # Fit trendlines using linear regression
        x = np.arange(len(subset))
        
        try:
            # Upper trendline (resistance)
            high_coeffs = np.polyfit(x, highs, 1)
            high_trend = np.polyval(high_coeffs, x)
            
            # Lower trendline (support)
            low_coeffs = np.polyfit(x, lows, 1)
            low_trend = np.polyval(low_coeffs, x)
            
            # Check for convergence
            start_spread = high_trend[0] - low_trend[0]
            end_spread = high_trend[-1] - low_trend[-1]
            
            if start_spread <= 0 or end_spread <= 0:
                continue
            
            convergence_ratio = end_spread / start_spread
            
            # Triangle detected if trendlines converge significantly
            if convergence_ratio < 0.7:  # At least 30% convergence
                slope_high = high_coeffs[0]
                slope_low = low_coeffs[0]
                
                # Classify triangle type
                if slope_high < -tolerance and abs(slope_low) < tolerance:
                    pattern_type = PatternType.DESCENDING_TRIANGLE.value
                elif slope_low > tolerance and abs(slope_high) < tolerance:
                    pattern_type = PatternType.ASCENDING_TRIANGLE.value
                elif slope_high < -tolerance and slope_low > tolerance:
                    pattern_type = PatternType.SYMMETRICAL_TRIANGLE.value
                else:
                    continue
                
                confidence = 0.6 + (1 - convergence_ratio) * 0.3
                
                patterns.append({
                    "pattern_name": pattern_type,
                    "start": subset.index[0].isoformat(),
                    "end": subset.index[-1].isoformat(),
                    "confidence": round(min(0.9, confidence), 2),
                    "meta": {
                        "upper_slope": round(slope_high, 4),
                        "lower_slope": round(slope_low, 4),
                        "convergence_ratio": round(convergence_ratio, 3),
                        "duration": len(subset),
                    },
                })
        except Exception as e:
            logger.debug(f"Triangle detection error: {e}")
            continue
    
    return patterns


def detect_double_triple_tops_bottoms(
    df: pd.DataFrame, 
    tolerance: float = 0.02
) -> List[Dict[str, Any]]:
    """
    Detect Double Top, Double Bottom, Triple Top, Triple Bottom patterns.
    
    Args:
        df: Canonical OHLCV DataFrame
        tolerance: Price tolerance for matching peaks/troughs (percentage)
        
    Returns:
        List of detected patterns
    """
    patterns = []
    
    if len(df) < 20:
        return patterns
    
    highs = df["high"]
    lows = df["low"]
    
    peaks, troughs = _find_local_extrema(highs, 5)
    _, low_troughs = _find_local_extrema(lows, 5)
    
    peak_indices = peaks[peaks].index.tolist()
    trough_indices = troughs[troughs].index.tolist()
    
    # Detect Double/Triple Tops
    for i in range(len(peak_indices) - 1):
        peak1_idx = peak_indices[i]
        peak2_idx = peak_indices[i + 1]
        
        peak1 = highs[peak1_idx]
        peak2 = highs[peak2_idx]
        
        avg_peak = (peak1 + peak2) / 2
        price_diff = abs(peak1 - peak2) / avg_peak
        
        if price_diff <= tolerance:
            # Find trough between peaks
            between_troughs = [idx for idx in trough_indices if peak1_idx < idx < peak2_idx]
            if between_troughs:
                trough_idx = between_troughs[0]
                trough_low = lows[trough_idx]
                
                # Confirm breakout below trough
                after_peak2 = highs.loc[peak2_idx:]
                if len(after_peak2) > 5 and after_peak2.min() < trough_low:
                    patterns.append({
                        "pattern_name": PatternType.DOUBLE_TOP.value,
                        "start": peak1_idx.isoformat(),
                        "end": peak2_idx.isoformat(),
                        "confidence": 0.75 - price_diff * 10,
                        "meta": {
                            "peak1": round(peak1, 2),
                            "peak2": round(peak2, 2),
                            "neckline": round(trough_low, 2),
                            "price_diff_pct": round(price_diff * 100, 2),
                        },
                    })
    
    # Detect Triple Top
    for i in range(len(peak_indices) - 2):
        peak1_idx = peak_indices[i]
        peak2_idx = peak_indices[i + 1]
        peak3_idx = peak_indices[i + 2]
        
        peaks_vals = [highs[peak1_idx], highs[peak2_idx], highs[peak3_idx]]
        avg_peak = sum(peaks_vals) / 3
        max_diff = max(abs(p - avg_peak) / avg_peak for p in peaks_vals)
        
        if max_diff <= tolerance:
            patterns.append({
                "pattern_name": PatternType.TRIPLE_TOP.value,
                "start": peak1_idx.isoformat(),
                "end": peak3_idx.isoformat(),
                "confidence": 0.8 - max_diff * 10,
                "meta": {
                    "peaks": [round(p, 2) for p in peaks_vals],
                    "avg_peak": round(avg_peak, 2),
                },
            })
    
    # Detect Double/Triple Bottoms (similar logic for lows)
    for i in range(len(trough_indices) - 1):
        trough1_idx = trough_indices[i]
        trough2_idx = trough_indices[i + 1]
        
        trough1 = lows[trough1_idx]
        trough2 = lows[trough2_idx]
        
        avg_trough = (trough1 + trough2) / 2
        price_diff = abs(trough1 - trough2) / avg_trough
        
        if price_diff <= tolerance:
            # Find peak between troughs
            between_peaks = [idx for idx in peak_indices if trough1_idx < idx < trough2_idx]
            if between_peaks:
                peak_idx = between_peaks[0]
                peak_high = highs[peak_idx]
                
                # Confirm breakout above peak
                after_trough2 = lows.loc[trough2_idx:]
                if len(after_trough2) > 5 and after_trough2.max() > peak_high:
                    patterns.append({
                        "pattern_name": PatternType.DOUBLE_BOTTOM.value,
                        "start": trough1_idx.isoformat(),
                        "end": trough2_idx.isoformat(),
                        "confidence": 0.75 - price_diff * 10,
                        "meta": {
                            "trough1": round(trough1, 2),
                            "trough2": round(trough2, 2),
                            "neckline": round(peak_high, 2),
                            "price_diff_pct": round(price_diff * 100, 2),
                        },
                    })
    
    return patterns


def detect_flags_and_pennants(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Detect flag and pennant continuation patterns.
    
    Flags: parallel trendlines against main trend
    Pennants: converging trendlines (small triangles)
    
    Args:
        df: Canonical OHLCV DataFrame
        
    Returns:
        List of detected flag/pennant patterns
    """
    patterns = []
    
    if len(df) < 15:
        return patterns
    
    # Look for strong prior move (flagpole)
    close_prices = df["close"]
    
    for i in range(10, len(df) - 5):
        # Check for strong move in past 10 candles
        prior_move = close_prices.iloc[i] - close_prices.iloc[i - 10]
        prior_pct = abs(prior_move) / close_prices.iloc[i - 10]
        
        if prior_pct < 0.05:  # Need at least 5% move
            continue
        
        is_bullish = prior_move > 0
        
        # Analyze consolidation period (next 5-10 candles)
        consolidation = df.iloc[i:i + 10]
        
        if len(consolidation) < 5:
            continue
        
        cons_highs = consolidation["high"]
        cons_lows = consolidation["low"]
        
        # Calculate consolidation range
        cons_range = cons_highs.max() - cons_lows.min()
        prior_range = df.iloc[i - 10:i]["close"].max() - df.iloc[i - 10:i]["close"].min()
        
        # Flag/pennant: consolidation range smaller than prior move
        if cons_range < prior_range * 0.5:
            # Check slope of consolidation
            x = np.arange(len(consolidation))
            
            try:
                high_slope = np.polyfit(x, cons_highs, 1)[0]
                low_slope = np.polyfit(x, cons_lows, 1)[0]
                
                # Flag: parallel slopes
                # Pennant: converging slopes
                if abs(high_slope - low_slope) < 0.01:
                    pattern_type = PatternType.FLAG_BULLISH.value if is_bullish else PatternType.FLAG_BEARISH.value
                else:
                    pattern_type = PatternType.PENNANT.value
                
                patterns.append({
                    "pattern_name": pattern_type,
                    "start": consolidation.index[0].isoformat(),
                    "end": consolidation.index[-1].isoformat(),
                    "confidence": 0.65,
                    "meta": {
                        "prior_move_pct": round(prior_pct * 100, 2),
                        "consolidation_range": round(cons_range, 2),
                        "is_bullish": is_bullish,
                    },
                })
            except Exception:
                continue
    
    return patterns


def detect_rounding_bottoms(df: pd.DataFrame, min_duration: int = 30) -> List[Dict[str, Any]]:
    """
    Detect rounding bottom (saucer) patterns.
    
    Fits quadratic curve to price action and checks curvature.
    
    Args:
        df: Canonical OHLCV DataFrame
        min_duration: Minimum candles for pattern
        
    Returns:
        List of detected rounding bottom patterns
    """
    patterns = []
    
    if len(df) < min_duration:
        return patterns
    
    # Sliding window search
    for start_idx in range(0, len(df) - min_duration, 5):
        subset = df.iloc[start_idx:start_idx + min_duration]
        
        lows = subset["low"].values
        x = np.arange(len(lows))
        
        try:
            # Fit quadratic: y = ax^2 + bx + c
            coeffs = np.polyfit(x, lows, 2)
            a = coeffs[0]  # Curvature
            
            # Positive curvature indicates rounding bottom
            if a > 0.001:
                # Check fit quality
                fitted = np.polyval(coeffs, x)
                residuals = lows - fitted
                rmse = np.sqrt(np.mean(residuals ** 2))
                avg_price = np.mean(lows)
                fit_quality = 1 - rmse / avg_price
                
                if fit_quality > 0.7:
                    patterns.append({
                        "pattern_name": PatternType.ROUNDING_BOTTOM.value,
                        "start": subset.index[0].isoformat(),
                        "end": subset.index[-1].isoformat(),
                        "confidence": round(min(0.85, fit_quality), 2),
                        "meta": {
                            "curvature": round(a, 4),
                            "fit_quality": round(fit_quality, 3),
                            "duration": min_duration,
                        },
                    })
        except Exception:
            continue
    
    return patterns


def detect_broadening_formations(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Detect broadening formations (expanding highs and lows).
    
    Args:
        df: Canonical OHLCV DataFrame
        
    Returns:
        List of detected broadening patterns
    """
    patterns = []
    
    if len(df) < 20:
        return patterns
    
    # Look for expanding range
    window = 10
    
    for start_idx in range(0, len(df) - window * 2, 5):
        first_half = df.iloc[start_idx:start_idx + window]
        second_half = df.iloc[start_idx + window:start_idx + window * 2]
        
        first_range = first_half["high"].max() - first_half["low"].min()
        second_range = second_half["high"].max() - second_half["low"].min()
        
        # Broadening if second half range > first half range
        if second_range > first_range * 1.3:  # 30% expansion
            # Check if highs are making higher highs and lows making lower lows
            higher_highs = second_half["high"].max() > first_half["high"].max()
            lower_lows = second_half["low"].min() < first_half["low"].min()
            
            if higher_highs and lower_lows:
                expansion_ratio = second_range / first_range
                confidence = min(0.85, 0.5 + (expansion_ratio - 1) * 0.2)
                
                patterns.append({
                    "pattern_name": PatternType.BROADENING_TOP.value,
                    "start": first_half.index[0].isoformat(),
                    "end": second_half.index[-1].isoformat(),
                    "confidence": round(confidence, 2),
                    "meta": {
                        "first_range": round(first_range, 2),
                        "second_range": round(second_range, 2),
                        "expansion_ratio": round(expansion_ratio, 2),
                    },
                })
    
    return patterns


def detect_divergences(
    df: pd.DataFrame, 
    indicator: str = "rsi", 
    lookback: int = 30
) -> List[Dict[str, Any]]:
    """
    Detect bullish/bearish divergences between price and indicator.
    
    Bullish divergence: price makes lower low, indicator makes higher low
    Bearish divergence: price makes higher high, indicator makes lower high
    
    Args:
        df: Canonical OHLCV DataFrame
        indicator: Indicator name ('rsi', 'macd', 'obv')
        lookback: Lookback period for divergence detection
        
    Returns:
        List of detected divergence patterns
    """
    from .indicators import calculate_rsi, calculate_macd, calculate_obv
    
    patterns = []
    
    if len(df) < lookback:
        return patterns
    
    # Calculate indicator
    if indicator == "rsi":
        ind_values = calculate_rsi(df)
    elif indicator == "macd":
        macd_df = calculate_macd(df)
        ind_values = macd_df["macd"]
    elif indicator == "obv":
        ind_values = calculate_obv(df)
    else:
        raise ValueError(f"Unknown indicator: {indicator}")
    
    close_prices = df["close"]
    
    # Find swing highs and lows in price
    window = 5
    price_peaks, price_troughs = _find_local_extrema(close_prices, window)
    
    peak_indices = price_peaks[price_peaks].index.tolist()
    trough_indices = price_troughs[price_troughs].index.tolist()
    
    # Detect bullish divergence (higher lows in indicator, lower lows in price)
    for i in range(len(trough_indices) - 1):
        trough1_idx = trough_indices[i]
        trough2_idx = trough_indices[i + 1]
        
        price1 = close_prices[trough1_idx]
        price2 = close_prices[trough2_idx]
        
        ind1 = ind_values[trough1_idx]
        ind2 = ind_values[trough2_idx]
        
        # Bullish divergence: price lower low, indicator higher low
        if price2 < price1 and ind2 > ind1:
            patterns.append({
                "pattern_name": "BullishDivergence",
                "indicator": indicator,
                "start": trough1_idx.isoformat(),
                "end": trough2_idx.isoformat(),
                "confidence": 0.7,
                "meta": {
                    "price_low1": round(price1, 2),
                    "price_low2": round(price2, 2),
                    "ind_low1": round(ind1, 3) if pd.notna(ind1) else None,
                    "ind_low2": round(ind2, 3) if pd.notna(ind2) else None,
                    "type": "bullish",
                },
            })
    
    # Detect bearish divergence (lower highs in indicator, higher highs in price)
    for i in range(len(peak_indices) - 1):
        peak1_idx = peak_indices[i]
        peak2_idx = peak_indices[i + 1]
        
        price1 = close_prices[peak1_idx]
        price2 = close_prices[peak2_idx]
        
        ind1 = ind_values[peak1_idx]
        ind2 = ind_values[peak2_idx]
        
        # Bearish divergence: price higher high, indicator lower high
        if price2 > price1 and ind2 < ind1:
            patterns.append({
                "pattern_name": "BearishDivergence",
                "indicator": indicator,
                "start": peak1_idx.isoformat(),
                "end": peak2_idx.isoformat(),
                "confidence": 0.7,
                "meta": {
                    "price_high1": round(price1, 2),
                    "price_high2": round(price2, 2),
                    "ind_high1": round(ind1, 3) if pd.notna(ind1) else None,
                    "ind_high2": round(ind2, 3) if pd.notna(ind2) else None,
                    "type": "bearish",
                },
            })
    
    return patterns
