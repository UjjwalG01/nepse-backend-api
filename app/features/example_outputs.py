#!/usr/bin/env python3
"""
Generate example outputs for Phase 2 feature engineering.

This script demonstrates the output formats and can be used to generate
sample JSON files for documentation and testing.
"""

import json
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

# Import feature modules
from app.features.indicators import (
    calculate_sma, calculate_ema, calculate_rsi, 
    calculate_macd, calculate_atr, calculate_bollinger, calculate_obv
)
from app.features.patterns import detect_candlestick_patterns
from app.features.feature_engineering import build_indicator_matrix, aggregate_signals


def generate_sample_data():
    """Generate sample OHLCV data for demonstration."""
    np.random.seed(42)
    
    dates = pd.date_range("2024-01-01", periods=60, freq="D", tz="UTC")
    
    # Generate realistic price movement
    close_prices = 500 + np.cumsum(np.random.randn(60) * 5)
    
    df = pd.DataFrame({
        "open": close_prices + np.random.randn(60) * 2,
        "high": close_prices + np.abs(np.random.randn(60)) * 3 + 2,
        "low": close_prices - np.abs(np.random.randn(60)) * 3 - 2,
        "close": close_prices,
        "volume": np.random.randint(50000, 200000, 60),
        "symbol": "NABIL",
        "interval": "1d",
    }, index=dates)
    
    return df


def main():
    print("=" * 70)
    print("AlphaLens Phase 2: Example Outputs")
    print("=" * 70)
    
    # Generate sample data
    df = generate_sample_data()
    print(f"\nGenerated {len(df)} days of sample OHLCV data for NABIL\n")
    
    # Build indicator matrix
    indicators_df = build_indicator_matrix(df)
    
    # Detect patterns
    patterns = detect_candlestick_patterns(df, lookback=30)
    
    # Aggregate signals
    summary = aggregate_signals(indicators_df, patterns)
    
    # ===== Example 1: Indicators DataFrame (last 5 rows) =====
    print("\n" + "=" * 70)
    print("EXAMPLE 1: Indicators DataFrame (last 5 rows)")
    print("=" * 70)
    
    sample_indicators = indicators_df.tail(5).to_dict(orient="index")
    
    # Convert timestamps to strings for JSON serialization
    sample_indicators_json = {}
    for ts, row in sample_indicators.items():
        sample_indicators_json[ts.isoformat()] = {
            k: round(v, 4) if isinstance(v, float) else v 
            for k, v in row.items() if pd.notna(v)
        }
    
    print(json.dumps(sample_indicators_json, indent=2)[:1500] + "...")
    
    # ===== Example 2: Pattern Detections =====
    print("\n" + "=" * 70)
    print("EXAMPLE 2: Detected Patterns")
    print("=" * 70)
    
    print(f"\nTotal patterns detected: {len(patterns)}\n")
    
    if patterns:
        for i, pattern in enumerate(patterns[:5]):  # Show first 5
            print(f"Pattern {i+1}:")
            print(json.dumps(pattern, indent=2))
            print()
    else:
        print("No patterns detected in this sample period.")
    
    # ===== Example 3: Aggregate Signal Summary =====
    print("\n" + "=" * 70)
    print("EXAMPLE 3: Aggregate Signal Summary")
    print("=" * 70)
    
    print(json.dumps(summary, indent=2))
    
    # ===== Example 4: Feature Vector (for ML) =====
    print("\n" + "=" * 70)
    print("EXAMPLE 4: Sample Feature Vector")
    print("=" * 70)
    
    latest_ts = indicators_df.index[-1]
    latest_row = indicators_df.loc[latest_ts]
    
    feature_vector = {
        "timestamp": latest_ts.isoformat(),
        "symbol": "NABIL",
        "close": round(float(latest_row.get("close", 0)), 2),
        "sma_20": round(float(latest_row.get("sma_20", 0)), 2),
        "rsi_14": round(float(latest_row.get("rsi_14", 0)), 2),
        "macd": round(float(latest_row.get("macd", 0)), 4),
        "atr_14": round(float(latest_row.get("atr_14", 0)), 2),
        "obv": int(latest_row.get("obv", 0)),
        "bollinger_width": round(float(latest_row.get("bollinger_width", 0)), 4),
        "price_change_5d": round(float(latest_row.get("price_change_5d", 0)), 4),
        "volume_ratio": round(float(latest_row.get("volume_ratio", 0)), 2),
    }
    
    print(json.dumps(feature_vector, indent=2))
    
    print("\n" + "=" * 70)
    print("End of Example Outputs")
    print("=" * 70)


if __name__ == "__main__":
    main()
