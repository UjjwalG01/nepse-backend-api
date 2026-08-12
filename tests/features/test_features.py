"""
Unit tests for Phase 2: Feature Engineering and Pattern Detection.

Tests indicators, patterns, feature engineering, and persistence modules.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

# Import modules to test
from app.features.indicators import (
    calculate_sma,
    calculate_ema,
    calculate_rsi,
    calculate_macd,
    calculate_atr,
    calculate_bollinger,
    calculate_obv,
    heikin_ashi,
)
from app.features.patterns import (
    detect_candlestick_patterns,
    detect_head_and_shoulders,
    detect_divergences,
)
from app.features.feature_engineering import (
    build_indicator_matrix,
    aggregate_signals,
)


@pytest.fixture
def sample_ohlcv_df():
    """Create sample OHLCV DataFrame for testing."""
    dates = pd.date_range("2024-01-01", periods=50, freq="D", tz="UTC")
    
    np.random.seed(42)
    close_prices = 100 + np.cumsum(np.random.randn(50) * 2)
    
    df = pd.DataFrame({
        "open": close_prices + np.random.randn(50),
        "high": close_prices + np.abs(np.random.randn(50)) + 1,
        "low": close_prices - np.abs(np.random.randn(50)) - 1,
        "close": close_prices,
        "volume": np.random.randint(1000, 10000, 50),
        "symbol": "TEST",
        "interval": "1d",
    }, index=dates)
    
    return df


class TestIndicators:
    """Test technical indicator calculations."""
    
    def test_calculate_sma(self, sample_ohlcv_df):
        """Test SMA calculation."""
        sma = calculate_sma(sample_ohlcv_df, window=10)
        
        assert len(sma) == len(sample_ohlcv_df)
        assert isinstance(sma, pd.Series)
        assert sma.name is None or sma.name == "close"
        
        # First value should be mean of first 10 closes
        expected_first = sample_ohlcv_df["close"].iloc[:10].mean()
        assert abs(sma.iloc[9] - expected_first) < 0.01
    
    def test_calculate_ema(self, sample_ohlcv_df):
        """Test EMA calculation."""
        ema = calculate_ema(sample_ohlcv_df, window=10)
        
        assert len(ema) == len(sample_ohlcv_df)
        assert isinstance(ema, pd.Series)
        
        # EMA should be smoother than raw prices
        assert ema.std() < sample_ohlcv_df["close"].std()
    
    def test_calculate_rsi(self, sample_ohlcv_df):
        """Test RSI calculation."""
        rsi = calculate_rsi(sample_ohlcv_df, period=14)
        
        assert len(rsi) == len(sample_ohlcv_df)
        assert rsi.min() >= 0
        assert rsi.max() <= 100
    
    def test_calculate_rsi_constant_price(self):
        """Test RSI with constant price (edge case)."""
        dates = pd.date_range("2024-01-01", periods=20, freq="D", tz="UTC")
        df = pd.DataFrame({
            "open": [100] * 20,
            "high": [101] * 20,
            "low": [99] * 20,
            "close": [100] * 20,
            "volume": [1000] * 20,
        }, index=dates)
        
        rsi = calculate_rsi(df, period=14)
        
        # Should return 50 for constant price
        assert all(rsi == 50.0)
    
    def test_calculate_macd(self, sample_ohlcv_df):
        """Test MACD calculation."""
        macd_df = calculate_macd(sample_ohlcv_df)
        
        assert isinstance(macd_df, pd.DataFrame)
        assert "macd" in macd_df.columns
        assert "signal" in macd_df.columns
        assert "histogram" in macd_df.columns
        
        assert len(macd_df) == len(sample_ohlcv_df)
    
    def test_calculate_atr(self, sample_ohlcv_df):
        """Test ATR calculation."""
        atr = calculate_atr(sample_ohlcv_df, period=14)
        
        assert len(atr) == len(sample_ohlcv_df)
        assert atr.min() > 0  # ATR should always be positive
    
    def test_calculate_bollinger(self, sample_ohlcv_df):
        """Test Bollinger Bands calculation."""
        bb = calculate_bollinger(sample_ohlcv_df, window=20, k=2.0)
        
        assert isinstance(bb, pd.DataFrame)
        assert "upper" in bb.columns
        assert "middle" in bb.columns
        assert "lower" in bb.columns
        
        # Upper >= Middle >= Lower (skip NaN values at start)
        valid_data = bb.dropna()
        if len(valid_data) > 0:
            assert (valid_data["upper"] >= valid_data["middle"]).all()
            assert (valid_data["middle"] >= valid_data["lower"]).all()
    
    def test_calculate_obv(self, sample_ohlcv_df):
        """Test OBV calculation."""
        obv = calculate_obv(sample_ohlcv_df)
        
        assert len(obv) == len(sample_ohlcv_df)
        assert isinstance(obv, pd.Series)
    
    def test_heikin_ashi(self, sample_ohlcv_df):
        """Test Heikin-Ashi calculation."""
        ha = heikin_ashi(sample_ohlcv_df)
        
        assert isinstance(ha, pd.DataFrame)
        assert "ha_open" in ha.columns
        assert "ha_high" in ha.columns
        assert "ha_low" in ha.columns
        assert "ha_close" in ha.columns


class TestPatterns:
    """Test pattern detection functions."""
    
    def test_detect_candlestick_patterns(self, sample_ohlcv_df):
        """Test candlestick pattern detection."""
        patterns = detect_candlestick_patterns(sample_ohlcv_df, lookback=30)
        
        assert isinstance(patterns, list)
        
        # Each pattern should have required fields
        for pattern in patterns:
            assert "pattern_name" in pattern
            assert "confidence" in pattern
            assert 0 <= pattern["confidence"] <= 1
    
    def test_detect_head_and_shoulders(self, sample_ohlcv_df):
        """Test Head & Shoulders detection."""
        result = detect_head_and_shoulders(sample_ohlcv_df, params={"window": 5})
        
        # May return None if pattern not found
        if result is not None:
            assert "pattern_name" in result
            assert "confidence" in result
    
    def test_detect_divergences(self, sample_ohlcv_df):
        """Test divergence detection."""
        divergences = detect_divergences(sample_ohlcv_df, indicator="rsi", lookback=30)
        
        assert isinstance(divergences, list)
        
        for div in divergences:
            assert "pattern_name" in div
            assert div["pattern_name"] in ["BullishDivergence", "BearishDivergence"]


class TestFeatureEngineering:
    """Test feature engineering functions."""
    
    def test_build_indicator_matrix(self, sample_ohlcv_df):
        """Test indicator matrix construction."""
        indicators_df = build_indicator_matrix(sample_ohlcv_df)
        
        assert isinstance(indicators_df, pd.DataFrame)
        assert len(indicators_df) == len(sample_ohlcv_df)
        
        # Check for expected indicator columns
        expected_cols = ["sma_20", "sma_50", "rsi_14", "macd", "atr_14"]
        for col in expected_cols:
            assert col in indicators_df.columns
    
    def test_aggregate_signals(self, sample_ohlcv_df):
        """Test signal aggregation."""
        indicators_df = build_indicator_matrix(sample_ohlcv_df)
        patterns = detect_candlestick_patterns(sample_ohlcv_df)
        
        summary = aggregate_signals(indicators_df, patterns)
        
        assert isinstance(summary, dict)
        assert "direction" in summary
        assert "confidence" in summary
        assert "signals" in summary
        
        assert summary["direction"] in ["bullish", "bearish", "neutral"]
        assert 0 <= summary["confidence"] <= 1


class TestEdgeCases:
    """Test edge cases and error handling."""
    
    def test_empty_dataframe(self):
        """Test behavior with empty DataFrame."""
        empty_df = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        
        # Should handle gracefully, may return NaN or raise depending on implementation
        try:
            sma = calculate_sma(empty_df, window=10)
            assert len(sma) == 0
        except ValueError:
            pass  # Expected behavior
    
    def test_missing_columns(self):
        """Test behavior with missing required columns."""
        df = pd.DataFrame({"close": [100, 101, 102]})
        
        # Should handle gracefully, may return NaN or raise depending on implementation
        try:
            sma = calculate_sma(df, window=10)
            # If it doesn't raise, check that output is valid
            assert len(sma) == 3
        except (ValueError, KeyError):
            pass  # Expected behavior
    
    def test_insufficient_data(self):
        """Test behavior with insufficient data points."""
        dates = pd.date_range("2024-01-01", periods=5, freq="D", tz="UTC")
        df = pd.DataFrame({
            "open": [100] * 5,
            "high": [101] * 5,
            "low": [99] * 5,
            "close": [100] * 5,
            "volume": [1000] * 5,
        }, index=dates)
        
        # Should handle gracefully, may return NaN for early values
        sma = calculate_sma(df, window=10)
        assert len(sma) == 5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
