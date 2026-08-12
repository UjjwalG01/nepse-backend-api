"""
Utility functions for AlphaLens feature engineering.
"""

import logging
from typing import List, Dict, Any, Optional, Union
from datetime import datetime, timezone

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def validate_ohlcv_dataframe(df: pd.DataFrame) -> bool:
    """
    Validate that DataFrame has required OHLCV columns and structure.
    
    Args:
        df: DataFrame to validate
        
    Returns:
        True if valid, raises ValueError otherwise
    """
    required_cols = ["open", "high", "low", "close", "volume"]
    
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")
    
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("DataFrame index must be DatetimeIndex")
    
    if not df.index.is_monotonic_increasing:
        logger.warning("DataFrame index is not monotonically increasing")
    
    return True


def resample_ohlcv(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    """
    Resample OHLCV data to different interval.
    
    Args:
        df: Canonical OHLCV DataFrame
        interval: Target interval ('1w', '1M', etc.)
        
    Returns:
        Resampled DataFrame
    """
    ohlcv_dict = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }
    
    if "turnover" in df.columns:
        ohlcv_dict["turnover"] = "sum"
    
    if "symbol" in df.columns:
        ohlcv_dict["symbol"] = "first"
    
    resampled = df.resample(interval).agg(ohlcv_dict)
    
    # Drop rows with all NaN
    resampled = resampled.dropna(how="all")
    
    return resampled


def compute_price_momentum(close: pd.Series, windows: List[int] = [5, 10, 20]) -> pd.DataFrame:
    """
    Compute momentum metrics for price series.
    
    Args:
        close: Close price Series
        windows: List of lookback windows
        
    Returns:
        DataFrame with momentum columns
    """
    result = pd.DataFrame(index=close.index)
    
    for window in windows:
        result[f"momentum_{window}"] = close.pct_change(periods=window)
        result[f"roc_{window}"] = ((close - close.shift(window)) / close.shift(window)) * 100
    
    return result


def detect_volume_spikes(volume: pd.Series, threshold: float = 2.0, window: int = 20) -> pd.Series:
    """
    Detect volume spikes relative to moving average.
    
    Args:
        volume: Volume Series
        threshold: Spike threshold (multiplier of MA)
        window: Moving average window
        
    Returns:
        Boolean Series indicating spikes
    """
    ma = volume.rolling(window=window, min_periods=1).mean()
    spikes = volume > (ma * threshold)
    
    return spikes


def normalize_features(features: Dict[str, Any], method: str = "zscore") -> Dict[str, Any]:
    """
    Normalize numeric features.
    
    Args:
        features: Feature dict
        method: Normalization method ('zscore', 'minmax')
        
    Returns:
        Normalized feature dict
    """
    normalized = features.copy()
    
    numeric_vals = {k: v for k, v in features.items() 
                    if isinstance(v, (int, float)) and k not in ["timestamp", "symbol"]}
    
    if not numeric_vals:
        return normalized
    
    values = np.array(list(numeric_vals.values()))
    
    if method == "zscore":
        mean = np.mean(values)
        std = np.std(values)
        if std > 0:
            for key in numeric_vals.keys():
                normalized[key] = (features[key] - mean) / std
    
    elif method == "minmax":
        min_val = np.min(values)
        max_val = np.max(values)
        range_val = max_val - min_val
        if range_val > 0:
            for key in numeric_vals.keys():
                normalized[key] = (features[key] - min_val) / range_val
    
    return normalized


def format_timestamp(ts: Union[str, datetime, pd.Timestamp]) -> pd.Timestamp:
    """
    Convert various timestamp formats to pandas Timestamp in UTC.
    
    Args:
        ts: Timestamp in various formats
        
    Returns:
        pd.Timestamp in UTC
    """
    if isinstance(ts, pd.Timestamp):
        return ts.tz_localize("UTC") if ts.tzinfo is None else ts
    
    if isinstance(ts, datetime):
        return pd.Timestamp(ts).tz_localize("UTC") if ts.tzinfo is None else pd.Timestamp(ts)
    
    if isinstance(ts, str):
        parsed = pd.to_datetime(ts)
        return parsed.tz_localize("UTC") if parsed.tzinfo is None else parsed
    
    raise ValueError(f"Cannot convert {ts} to timestamp")


def merge_timeframes(df: pd.DataFrame, target_interval: str) -> pd.DataFrame:
    """
    Merge OHLCV data to target timeframe.
    
    Args:
        df: OHLCV DataFrame
        target_interval: Target interval
        
    Returns:
        Merged DataFrame
    """
    if target_interval == "1d":
        return df
    
    agg_dict = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }
    
    if "turnover" in df.columns:
        agg_dict["turnover"] = "sum"
    
    merged = df.resample(target_interval).agg(agg_dict)
    merged = merged.dropna(how="all")
    
    return merged


def calculate_returns(df: pd.DataFrame, periods: List[int] = [1, 5, 20]) -> pd.DataFrame:
    """
    Calculate returns for multiple periods.
    
    Args:
        df: DataFrame with 'close' column
        periods: List of return periods
        
    Returns:
        DataFrame with return columns
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    result = pd.DataFrame(index=df.index)
    
    for period in periods:
        result[f"return_{period}d"] = df["close"].pct_change(periods=period)
    
    return result


def find_extrema(series: pd.Series, window: int = 5) -> pd.DataFrame:
    """
    Find local extrema in a series.
    
    Args:
        series: Input series
        window: Window size for extremum detection
        
    Returns:
        DataFrame with peaks and troughs boolean columns
    """
    rolling_max = series.rolling(window=window, center=True).max()
    rolling_min = series.rolling(window=window, center=True).min()
    
    peaks = (series == rolling_max) & (series.shift(1) != series)
    troughs = (series == rolling_min) & (series.shift(1) != series)
    
    return pd.DataFrame({
        "peak": peaks,
        "trough": troughs,
    }, index=series.index)
