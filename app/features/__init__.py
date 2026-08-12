"""
AlphaLens NEPSE Data Engine - Phase 2: Feature Engineering and Pattern Detection

This module implements technical indicators, chart pattern detection, and feature engineering
for the AlphaLens prediction engine.
"""

from .indicators import (
    calculate_sma,
    calculate_ema,
    calculate_wma,
    calculate_rsi,
    calculate_macd,
    calculate_atr,
    calculate_bollinger,
    calculate_keltner,
    calculate_obv,
    calculate_cmf,
    calculate_ichimoku,
    heikin_ashi,
    renko_from_df,
)
from .patterns import (
    detect_candlestick_patterns,
    detect_head_and_shoulders,
    detect_triangles,
    detect_double_triple_tops_bottoms,
    detect_flags_and_pennants,
    detect_rounding_bottoms,
    detect_broadening_formations,
    detect_divergences,
)
from .feature_engineering import (
    build_indicator_matrix,
    build_feature_vector,
    aggregate_signals,
)
from .persistence import (
    persist_indicators,
    persist_patterns,
    invalidate_feature_cache,
)

__all__ = [
    # Indicators
    "calculate_sma",
    "calculate_ema",
    "calculate_wma",
    "calculate_rsi",
    "calculate_macd",
    "calculate_atr",
    "calculate_bollinger",
    "calculate_keltner",
    "calculate_obv",
    "calculate_cmf",
    "calculate_ichimoku",
    "heikin_ashi",
    "renko_from_df",
    # Patterns
    "detect_candlestick_patterns",
    "detect_head_and_shoulders",
    "detect_triangles",
    "detect_double_triple_tops_bottoms",
    "detect_flags_and_pennants",
    "detect_rounding_bottoms",
    "detect_broadening_formations",
    "detect_divergences",
    # Feature Engineering
    "build_indicator_matrix",
    "build_feature_vector",
    "aggregate_signals",
    # Persistence
    "persist_indicators",
    "persist_patterns",
    "invalidate_feature_cache",
]
