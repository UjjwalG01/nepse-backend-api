"""
AlphaLens Predictor Configuration

Configuration for signal aggregation, ensemble modes, confidence scoring, and risk management.
"""

# Signal group weights - must sum to 1.0
SIGNAL_WEIGHTS = {
    "trend": 0.30,
    "momentum": 0.25,
    "volume": 0.15,
    "patterns": 0.20,
    "fundamentals": 0.10,
}

# Ensemble mode configurations
ENSEMBLE_MODES = ["rule", "statistical", "ml", "hybrid", "ensemble"]

DEFAULT_ENSEMBLE_WEIGHTS = {
    "rule": 0.6,
    "ml": 0.4,
    "statistical": 0.0,
}

# Confidence calibration parameters
# C = sigmoid(a * R - b * V) where R is raw score, V is volatility factor
CONFIDENCE_CALIBRATION = {
    "a": 5.0,      # Scaling factor for raw score
    "b": 2.0,      # Volatility penalty coefficient
    "center": 0.5, # Center point for logistic function
}

# Volatility thresholds
VOLATILITY_THRESHOLDS = {
    "atr_multiplier_threshold": 2.0,  # ATR > multiplier * avg_atr triggers penalty
    "bollinger_width_threshold": 0.08, # Bollinger width > 8% triggers penalty
    "max_volatility_penalty": 0.3,     # Maximum penalty from volatility
}

# Risk management defaults
RISK_DEFAULTS = {
    "atr_stop_multiplier": 2.0,       # Stop loss = close ± (ATR * multiplier)
    "position_size_base_pct": 2.0,    # Base position size as % of portfolio
    "max_position_size_pct": 5.0,     # Maximum position size
    "min_confidence_for_trade": 0.55, # Minimum confidence to enter trade
    "risk_per_trade_pct": 1.0,        # Risk per trade as % of portfolio
}

# Target levels configuration
TARGET_CONFIG = {
    "near_multiplier": 1.0,    # Near target = ATR * 1.0
    "mid_multiplier": 2.0,     # Mid target = ATR * 2.0
    "far_multiplier": 3.5,     # Far target = ATR * 3.5
}

# Historical performance lookback
HISTORICAL_PERF_CONFIG = {
    "lookback_days": 90,       # Days to look back for historical hit rates
    "min_signals_required": 10, # Minimum signals required for reliable stats
    "default_hit_rate": 0.50,   # Default hit rate when insufficient data
}

# ML model configuration
ML_CONFIG = {
    "model_path": None,         # Path to trained ML model (None disables ML)
    "model_type": "lightgbm",   # Model type: lightgbm, xgboost, sklearn
    "features_required": [      # Required features for ML model
        "rsi_14", "macd", "sma_20", "ema_50", "atr_14", 
        "obv", "cmf_20", "bollinger_width"
    ],
    "retrain_frequency_days": 7, # How often to retrain model
}

# Caching configuration
CACHE_CONFIG = {
    "prediction_ttl_seconds": 5,      # TTL for live predictions
    "prediction_eod_ttl_seconds": 60, # TTL for EOD predictions
    "market_summary_ttl_seconds": 30, # TTL for market summary
}

# Signal direction thresholds
SIGNAL_THRESHOLDS = {
    "strong_buy_confidence": 0.75,
    "buy_confidence": 0.55,
    "hold_confidence_low": 0.45,
    "hold_confidence_high": 0.55,
    "sell_confidence": 0.55,
}

# Backtesting configuration
BACKTEST_CONFIG = {
    "default_horizon_days": 5,
    "min_history_days": 30,
    "transaction_cost_pct": 0.1,
}

# Logging configuration
LOGGING_CONFIG = {
    "format": "json",
    "include_fields": ["module", "symbol", "operation", "duration_ms", "status", "error"],
}

# Prometheus metrics configuration
METRICS_CONFIG = {
    "predictions_generated_total": True,
    "prediction_confidence_histogram": True,
    "prediction_latency_seconds": True,
    "backtest_runs_total": True,
    "histogram_buckets": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
}
