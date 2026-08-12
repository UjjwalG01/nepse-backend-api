"""
Technical indicators for AlphaLens NEPSE prediction engine.

Implements canonical technical indicators with vectorized pandas/numpy operations.
All functions accept canonical OHLCV DataFrames and return Series or DataFrames.
"""

import logging
from typing import Optional, Dict, Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def calculate_sma(df: pd.DataFrame, window: int) -> pd.Series:
    """
    Calculate Simple Moving Average.
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column
        window: Lookback period
        
    Returns:
        SMA Series aligned with DataFrame index
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    return df["close"].rolling(window=window, min_periods=1).mean()


def calculate_ema(df: pd.DataFrame, window: int) -> pd.Series:
    """
    Calculate Exponential Moving Average using standard smoothing α = 2/(N+1).
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column
        window: Lookback period
        
    Returns:
        EMA Series aligned with DataFrame index
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    span = window
    return df["close"].ewm(span=span, adjust=False, min_periods=1).mean()


def calculate_wma(df: pd.DataFrame, window: int) -> pd.Series:
    """
    Calculate Weighted Moving Average.
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column
        window: Lookback period
        
    Returns:
        WMA Series aligned with DataFrame index
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    weights = np.arange(1, window + 1)
    
    def wma_func(x):
        if len(x) < window:
            return np.nan
        return np.dot(x[-window:], weights) / weights.sum()
    
    return df["close"].rolling(window=window, min_periods=window).apply(wma_func, raw=True)


def calculate_rsi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Calculate Relative Strength Index using Wilder smoothing.
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column
        period: RSI period (default 14)
        
    Returns:
        RSI Series (0-100) aligned with DataFrame index
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    delta = df["close"].diff()
    
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    
    # Handle constant price edge case
    if gain.sum() == 0 and loss.sum() == 0:
        logger.warning("Constant price detected, returning RSI = 50")
        return pd.Series(50.0, index=df.index)
    
    # Use Wilder's smoothing (EMA with alpha = 1/period)
    avg_gain = gain.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    
    return rsi.fillna(50.0)


def calculate_macd(
    df: pd.DataFrame, 
    fast: int = 12, 
    slow: int = 26, 
    signal: int = 9
) -> pd.DataFrame:
    """
    Calculate MACD indicator.
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column
        fast: Fast EMA period (default 12)
        slow: Slow EMA period (default 26)
        signal: Signal line EMA period (default 9)
        
    Returns:
        DataFrame with columns: macd, signal, histogram
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    ema_fast = calculate_ema(df, fast)
    ema_slow = calculate_ema(df, slow)
    
    macd_line = ema_fast - ema_slow
    
    # Signal line is EMA of MACD
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=1).mean()
    
    histogram = macd_line - signal_line
    
    return pd.DataFrame({
        "macd": macd_line,
        "signal": signal_line,
        "histogram": histogram,
    }, index=df.index)


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Calculate Average True Range.
    
    Args:
        df: Canonical OHLCV DataFrame with 'high', 'low', 'close' columns
        period: ATR period (default 14)
        
    Returns:
        ATR Series aligned with DataFrame index
    """
    required_cols = ["high", "low", "close"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")
    
    high = df["high"]
    low = df["low"]
    close = df["close"]
    
    # True Range components
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # ATR is EMA of true range
    atr = true_range.ewm(span=period, adjust=False, min_periods=period).mean()
    
    return atr


def calculate_bollinger(
    df: pd.DataFrame, 
    window: int = 20, 
    k: float = 2.0
) -> pd.DataFrame:
    """
    Calculate Bollinger Bands.
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column
        window: SMA period (default 20)
        k: Standard deviation multiplier (default 2.0)
        
    Returns:
        DataFrame with columns: upper, middle, lower
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    middle = df["close"].rolling(window=window, min_periods=1).mean()
    std = df["close"].rolling(window=window, min_periods=1).std()
    
    upper = middle + k * std
    lower = middle - k * std
    
    return pd.DataFrame({
        "upper": upper,
        "middle": middle,
        "lower": lower,
    }, index=df.index)


def calculate_keltner(
    df: pd.DataFrame, 
    window: int = 20, 
    k: float = 1.5
) -> pd.DataFrame:
    """
    Calculate Keltner Channels.
    
    Args:
        df: Canonical OHLCV DataFrame with 'high', 'low', 'close' columns
        window: EMA period (default 20)
        k: ATR multiplier (default 1.5)
        
    Returns:
        DataFrame with columns: upper, middle, lower
    """
    required_cols = ["high", "low", "close"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")
    
    middle = df["close"].ewm(span=window, adjust=False, min_periods=1).mean()
    atr = calculate_atr(df, period=window)
    
    upper = middle + k * atr
    lower = middle - k * atr
    
    return pd.DataFrame({
        "upper": upper,
        "middle": middle,
        "lower": lower,
    }, index=df.index)


def calculate_obv(df: pd.DataFrame) -> pd.Series:
    """
    Calculate On-Balance Volume.
    
    OBV = cumulative sum of sign(close - prev_close) * volume
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' and 'volume' columns
        
    Returns:
        OBV Series aligned with DataFrame index
    """
    if "close" not in df.columns or "volume" not in df.columns:
        raise ValueError("DataFrame must contain 'close' and 'volume' columns")
    
    price_diff = df["close"].diff()
    
    # Direction: +1 if price up, -1 if down, 0 if unchanged
    direction = np.sign(price_diff)
    
    obv = (direction * df["volume"]).cumsum()
    
    return obv


def calculate_cmf(df: pd.DataFrame, period: int = 20) -> pd.Series:
    """
    Calculate Chaikin Money Flow.
    
    CMF = Sum(MFM * Volume) / Sum(Volume) over period
    where MFM = ((Close - Low) - (High - Close)) / (High - Low)
    
    Args:
        df: Canonical OHLCV DataFrame with 'high', 'low', 'close', 'volume' columns
        period: CMF period (default 20)
        
    Returns:
        CMF Series aligned with DataFrame index
    """
    required_cols = ["high", "low", "close", "volume"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")
    
    high = df["high"]
    low = df["low"]
    close = df["close"]
    volume = df["volume"]
    
    # Money Flow Multiplier
    hl_range = high - low
    mfm = ((close - low) - (high - close)) / hl_range.replace(0, np.nan)
    
    # Money Flow Volume
    mfv = mfm * volume
    
    # CMF = rolling sum of MFV / rolling sum of volume
    cmf = mfv.rolling(window=period, min_periods=1).sum() / volume.rolling(window=period, min_periods=1).sum()
    
    return cmf.fillna(0)


def calculate_ichimoku(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate Ichimoku Cloud indicator.
    
    Standard periods: Tenkan=9, Kijun=26, Senkou B=52
    
    Args:
        df: Canonical OHLCV DataFrame with 'high', 'low', 'close' columns
        
    Returns:
        DataFrame with columns: tenkan, kijun, senkou_a, senkou_b, chikou
    """
    required_cols = ["high", "low", "close"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")
    
    high = df["high"]
    low = df["low"]
    close = df["close"]
    
    # Tenkan-sen (Conversion Line): (Highest High + Lowest Low) / 2 over 9 periods
    tenkan_period = 9
    tenkan = (high.rolling(window=tenkan_period, min_periods=1).max() + 
              low.rolling(window=tenkan_period, min_periods=1).min()) / 2
    
    # Kijun-sen (Base Line): (Highest High + Lowest Low) / 2 over 26 periods
    kijun_period = 26
    kijun = (high.rolling(window=kijun_period, min_periods=1).max() + 
             low.rolling(window=kijun_period, min_periods=1).min()) / 2
    
    # Senkou Span A (Leading Span A): (Tenkan + Kijun) / 2, shifted 26 periods ahead
    senkou_a = ((tenkan + kijun) / 2).shift(kijun_period)
    
    # Senkou Span B (Leading Span B): (Highest High + Lowest Low) / 2 over 52 periods, shifted 26 ahead
    senkou_b_period = 52
    senkou_b = ((high.rolling(window=senkou_b_period, min_periods=1).max() + 
                 low.rolling(window=senkou_b_period, min_periods=1).min()) / 2).shift(kijun_period)
    
    # Chikou Span (Lagging Span): Close shifted 26 periods back
    chikou = close.shift(-kijun_period)
    
    return pd.DataFrame({
        "tenkan": tenkan,
        "kijun": kijun,
        "senkou_a": senkou_a,
        "senkou_b": senkou_b,
        "chikou": chikou,
    }, index=df.index)


def heikin_ashi(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate Heikin-Ashi candles.
    
    HA formulas:
    - HA_Close = (Open + High + Low + Close) / 4
    - HA_Open = (prev_HA_Open + prev_HA_Close) / 2
    - HA_High = max(High, HA_Open, HA_Close)
    - HA_Low = min(Low, HA_Open, HA_Close)
    
    Args:
        df: Canonical OHLCV DataFrame with 'open', 'high', 'low', 'close' columns
        
    Returns:
        DataFrame with columns: ha_open, ha_high, ha_low, ha_close
    """
    required_cols = ["open", "high", "low", "close"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")
    
    open_price = df["open"]
    high = df["high"]
    low = df["low"]
    close = df["close"]
    
    # HA_Close
    ha_close = (open_price + high + low + close) / 4
    
    # HA_Open (iterative calculation)
    ha_open = pd.Series(index=df.index, dtype=float)
    ha_open.iloc[0] = open_price.iloc[0]
    
    for i in range(1, len(df)):
        ha_open.iloc[i] = (ha_open.iloc[i-1] + ha_close.iloc[i-1]) / 2
    
    # HA_High and HA_Low
    ha_high = pd.concat([high, ha_open, ha_close], axis=1).max(axis=1)
    ha_low = pd.concat([low, ha_open, ha_close], axis=1).min(axis=1)
    
    return pd.DataFrame({
        "ha_open": ha_open,
        "ha_high": ha_high,
        "ha_low": ha_low,
        "ha_close": ha_close,
    }, index=df.index)


def renko_from_df(df: pd.DataFrame, brick_size: float) -> pd.DataFrame:
    """
    Convert OHLCV DataFrame to Renko bricks.
    
    Args:
        df: Canonical OHLCV DataFrame with 'close' column (sorted by timestamp)
        brick_size: Price movement threshold for each brick
        
    Returns:
        DataFrame with Renko bricks: timestamp, open, high, low, close, direction
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column")
    
    if brick_size <= 0:
        raise ValueError("brick_size must be positive")
    
    close_prices = df["close"]
    timestamps = df.index
    
    if len(close_prices) == 0:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "direction"])
    
    bricks = []
    current_price = close_prices.iloc[0]
    current_brick_open = current_price
    current_brick_high = current_price
    current_brick_low = current_price
    last_timestamp = timestamps[0]
    
    for i in range(1, len(close_prices)):
        price = close_prices.iloc[i]
        ts = timestamps[i]
        
        # Update high/low for current potential brick
        current_brick_high = max(current_brick_high, price)
        current_brick_low = min(current_brick_low, price)
        
        # Check for upward brick
        while price >= current_brick_open + brick_size:
            new_brick_open = current_brick_open
            new_brick_close = current_brick_open + brick_size
            
            bricks.append({
                "timestamp": ts,
                "open": new_brick_open,
                "high": current_brick_high,
                "low": new_brick_open,
                "close": new_brick_close,
                "direction": 1,  # bullish
            })
            
            current_brick_open = new_brick_close
            current_brick_high = price
            current_brick_low = price
            last_timestamp = ts
        
        # Check for downward brick
        while price <= current_brick_open - brick_size:
            new_brick_open = current_brick_open
            new_brick_close = current_brick_open - brick_size
            
            bricks.append({
                "timestamp": ts,
                "open": new_brick_open,
                "high": new_brick_open,
                "low": current_brick_low,
                "close": new_brick_close,
                "direction": -1,  # bearish
            })
            
            current_brick_open = new_brick_close
            current_brick_high = price
            current_brick_low = price
            last_timestamp = ts
    
    if not bricks:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "direction"])
    
    renko_df = pd.DataFrame(bricks)
    renko_df.set_index("timestamp", inplace=True)
    renko_df.index.name = "timestamp"
    
    return renko_df
